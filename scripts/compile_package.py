"""Offline deterministic compiler: fastdh-live-package -> FastDH config-save payload; stdlib only."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import uuid

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import batch_config
import preflight

LANG_NAME_TO_CODE = {
    "English": "en",
    "Chinese": "zh",
    "French": "fr",
    "Spanish": "es",
    "Russian": "ru",
    "German": "de",
    "Korean": "ko",
    "Japanese": "ja",
    "Indonesian": "id",
    "Vietnamese": "vi",
}
EVENT_MAP = {"Comments": "comment"}
TIMING_MAP = {"After current speech": "after_current_speech", "Immediately": "immediate"}
COMPLETION_MAP = {"Resume previous content": "resume", "Stay active": "stay", "Finish": "finish"}
FAILURE_MAP = {"Abort remaining steps": "abort", "Continue optional steps": "continue"}
SCOPE_MAP = {"Per session": "session", "Per viewer": "viewer"}
ACTION_MAP = {
    "Speak text": "say",
    "Generate reply": "reply",
    "Performance deployment": "performance",
    "Internal capability": "internal",
    "External capability": "external",
    "Switch template": "template",
}
TEMPLATE_MODE_MAP = {
    "Keep current template": "none",
    "Fixed category": "fixed",
    "LLM-assisted selection": "assisted",
}
TRIGGER_MAP = {"Before this speech": "before_action", "After this speech": "after_action"}


def _read_text(path):
    return path.read_text(encoding="utf-8-sig").replace("\r\n", "\n")


def _find_md(root, name):
    for p in root.glob("*.md"):
        if p.name.casefold() == name.casefold():
            return p
    return None


def _compute_source_hash(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def _parse_bool(value, default=False):
    v = str(value).strip().lower()
    if v in ("true", "yes", "on", "1"):
        return True
    if v in ("false", "no", "off", "0"):
        return False
    return default


def _parse_csv(value):
    v = str(value).strip()
    if not v or v.upper() in ("EMPTY", "NONE", "N/A"):
        return []
    return [part.strip() for part in re.split(r"[,\n]", v) if part.strip()]


def _clean_text(value):
    v = str(value).strip()
    return "" if v.upper() in ("EMPTY", "N/A") else v


def _build_speech_entries(script_text, emotions_table, baseline_entries=None):
    pools = {}
    for row in baseline_entries or []:
        key = str(row.get("text", "")).strip()
        if key and row.get("id"):
            pools.setdefault(key, []).append(row["id"])

    emo_by_line = {}
    for row in (emotions_table or {}).get("rows", []):
        if str(row.get("Line", "")).isdigit():
            emo_by_line[int(row["Line"])] = row["Emotion"]

    nonempty = [line.strip() for line in script_text.splitlines() if line.strip()]
    entries = []
    for idx, line_text in enumerate(nonempty, 1):
        is_note = bool(preflight.NOTE_RE.match(line_text))
        emotion = "natural" if is_note else emo_by_line.get(idx, "natural")
        existing_ids = pools.get(line_text)
        sid = existing_ids.pop(0) if existing_ids else f"speech_{uuid.uuid4()}"
        entries.append({"id": sid, "text": line_text, "emotion": emotion})
    return entries


def _compile_programme(index_text, script_text, prologue_text, scenario_id, baseline_elements=None):
    tables = preflight.parse_markdown_tables(index_text)
    settings = preflight.parse_kv_section(index_text, ["Scenario Settings", "场景配置", "配置摘要"]) or {}
    prog_tbl = next((t for t in tables if t["header"] == preflight.PROG_HEADER), None)
    sim_tbl = next((t for t in tables if t["header"] == preflight.SIM_HEADER), None)

    if not prog_tbl:
        raise batch_config.Review("LiveScript_Nonempty_Line_Index.md is missing Programme Orchestration table")

    sim_map = {}
    for r in (sim_tbl or {}).get("rows", []):
        if "__malformed_line__" not in r:
            sim_map[r["Unit"]] = r

    existing_by_name = {el.get("name"): el.get("id") for el in (baseline_elements or []) if el.get("name") and el.get("id")}
    script_hash = _compute_source_hash(script_text) if script_text.strip() else ""
    prologue_hash = _compute_source_hash(prologue_text) if prologue_text.strip() else ""

    elements = []
    for r in prog_tbl["rows"]:
        if "__malformed_line__" in r:
            continue
        unit = r["Unit"]
        etype = r["Type"]
        eid = existing_by_name.get(unit) or batch_config.element_id(scenario_id, unit)

        if etype == "simulated_comment":
            sim = sim_map.get(unit)
            if not sim:
                raise batch_config.Review(f"Missing Simulated Comments row for {unit}")
            nick = sim["nickName"]
            elements.append({
                "id": eid,
                "name": unit,
                "type": "simulated_comment",
                "template_category": "",
                "template_switch_mode": "GRACEFUL",
                "source": "none",
                "line_start": 1,
                "line_end": 0,
                "source_hash": "",
                "media_key": "",
                "max_performances": None,
                "background_loop": None,
                "end_condition": "legacy",
                "count_interaction_time": True,
                "duration_seconds": None,
                "text": sim["Text"],
                "userId": sim["userId"],
                "userInfo": json.dumps({"nickname": nick, "imgurl": ""}, ensure_ascii=False),
            })
            continue

        cat = _clean_text(r["Template category"])
        src = r["Script source"]
        end_cond = r["End condition"]
        sw_mode = "HARD" if end_cond == "script_exhausted" else (
            r["Switch mode"] if r["Switch mode"] in preflight.VALID_SWITCH_MODES else "GRACEFUL"
        )
        ls = int(r["Spoken start"]) if r["Spoken start"].isdigit() else 1
        le = int(r["Spoken end"]) if r["Spoken end"].isdigit() else 0
        sh = script_hash if src == "script" else (prologue_hash if src == "prologue" else "")
        bg_loop = _parse_bool(r["Background loop"], False) if etype == "live" else None
        dur = int(r["Duration (s)"]) if end_cond == "duration" and r["Duration (s)"].isdigit() else None
        cnt_inter = _parse_bool(r["Count interaction"], True) if r["Count interaction"] != "N/A" else True

        elements.append({
            "id": eid,
            "name": unit,
            "type": etype,
            "template_category": cat,
            "template_switch_mode": sw_mode,
            "source": src,
            "line_start": ls,
            "line_end": le,
            "source_hash": sh,
            "media_key": "",
            "max_performances": None,
            "background_loop": bg_loop,
            "end_condition": end_cond,
            "count_interaction_time": cnt_inter,
            "duration_seconds": dur,
        })

    loop_raw = settings.get("Programme loop", "EMPTY")
    loop_start, loop_end = None, None
    if loop_raw and not preflight._is_empty_token(loop_raw):
        m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", loop_raw)
        if not m:
            raise batch_config.Review(f"Invalid Programme loop '{loop_raw}'")
        loop_start = int(m.group(1)) - 1
        loop_end = int(m.group(2))

    return {
        "schema_version": "2",
        "enabled": _parse_bool(settings.get("Programme enabled", "true"), True),
        "elements": elements,
        "media": [],
        "loop_start": loop_start,
        "loop_end": loop_end,
    }


def _compile_workflows(media_text, categories, scenario_id="scn_pending_target", baseline_workflows=None, allow_pending=False):
    tables, errors, pending = preflight.validate_tables(media_text, categories)
    if errors:
        raise batch_config.Review("; ".join(errors))
    if pending and not allow_pending:
        raise batch_config.Review("Unresolved PENDING fields in interaction tables")

    rules = tables["rules"]
    steps = tables["steps"]
    existing_by_name = {
        w.get("name"): w.get("id")
        for w in (baseline_workflows or [])
        if isinstance(w, dict) and w.get("name") and w.get("id")
    }
    existing_ids = {
        w.get("id")
        for w in (baseline_workflows or [])
        if isinstance(w, dict) and w.get("id")
    }
    workflows = []
    for r in rules:
        rid = r["Rule ID"]
        trigger = EVENT_MAP.get(r["Event"])
        if not trigger:
            raise batch_config.Review(f"{rid}: unsupported Event {r['Event']}")
        prop_val = _clean_text(r["Property ID"])
        prop_name = f"{trigger}_id" if (trigger != "comment" and prop_val) else ""
        expiry_raw = r["Expiry seconds"]
        expiry = None if expiry_raw == "EMPTY" else int(expiry_raw)

        linked = [s for s in steps if s["Rule ID"] == rid]
        compiled_steps = []
        for s in linked:
            action = ACTION_MAP[s["Action"]]
            tmode = TEMPLATE_MODE_MAP.get(s["Template mode"], "none")
            cat = s["Template category"]
            if cat.upper().startswith("PENDING:"):
                cat = cat.partition(":")[2].strip()
            cat = _clean_text(cat) if tmode == "fixed" else ""
            req = _parse_bool(s["Required switch"], False) if s["Required switch"] != "N/A" else False
            ttrig = TRIGGER_MAP.get(s["Switch trigger"], "before_action")
            wait_sec = int(s["Wait seconds"]) if "Wait seconds" in s and s["Wait seconds"].isdigit() else 0
            cap = _clean_text(s["Capability"])
            params = {}
            if s["Parameters"] not in ("N/A", "EMPTY", ""):
                try:
                    params = json.loads(s["Parameters"])
                except ValueError as exc:
                    raise batch_config.Review(f"{rid} step {s['Step']}: invalid Parameters JSON: {exc}") from exc

            compiled_steps.append({
                "type": action,
                "text": _clean_text(s["Text or prompt"]) if action in ("say", "reply") else "",
                "capability": cap if action in ("internal", "external") else "",
                "arguments": params if action in ("internal", "external") else {},
                "template_mode": tmode if action in ("say", "reply", "template") else "none",
                "category": cat,
                "audience_wait_seconds": wait_sec,
                "template_trigger": ttrig,
                "required": req,
            })

        legacy_id = f"iwf_{uuid.uuid5(uuid.NAMESPACE_URL, rid).hex}"
        scoped_id = f"iwf_{uuid.uuid5(uuid.NAMESPACE_URL, json.dumps([scenario_id, rid], ensure_ascii=False)).hex}"
        wf_id = existing_by_name.get(r["Chinese name"]) or (legacy_id if legacy_id in existing_ids else scoped_id)
        workflows.append({
            "id": wf_id,
            "name": r["Chinese name"],
            "enabled": _parse_bool(r["Enabled"], True),
            "trigger": trigger,
            "conditions": {
                "any_keywords": _parse_csv(r["Keywords"]),
                "property_name": prop_name,
                "property_value": prop_val,
                "semantic": _clean_text(r["LLM condition"]),
            },
            "feedback": _clean_text(r["Acknowledgement"]),
            "steps": compiled_steps,
            "timing": TIMING_MAP[r["Timing"]],
            "return_policy": COMPLETION_MAP[r["Completion"]],
            "failure_policy": FAILURE_MAP[r["Failure"]],
            "cooldown_seconds": int(r["Cooldown seconds"]),
            "cooldown_scope": SCOPE_MAP[r["Cooldown scope"]],
            "expiry_seconds": expiry,
        })
    return workflows


def _compile_audience(media_text):
    kv = preflight.parse_kv_section(media_text, ["Audience Comment Selection", "观众评论筛选"])
    if not kv:
        return {
            "enabled": False,
            "llm_enabled": False,
            "reject_keywords": [],
            "accept_keywords": [],
            "reject_rules": "",
            "accept_rules": "",
            "capacity": 20,
            "expiry_seconds": None,
        }, True
    exp_raw = kv.get("Expiry seconds", "EMPTY")
    return {
        "enabled": _parse_bool(kv.get("Enabled", "false"), False),
        "llm_enabled": _parse_bool(kv.get("LLM enabled", "false"), False),
        "reject_keywords": _parse_csv(kv.get("Rejection keywords", "EMPTY")),
        "accept_keywords": _parse_csv(kv.get("Acceptance keywords", "EMPTY")),
        "reject_rules": _clean_text(kv.get("Rejection rules", "EMPTY")),
        "accept_rules": _clean_text(kv.get("Acceptance rules", "EMPTY")),
        "capacity": int(kv.get("Capacity", "20")),
        "expiry_seconds": None if exp_raw in ("EMPTY", "") else int(exp_raw),
    }, "临时" in kv.get("Basis", "") or "default" in kv.get("Basis", "").lower()


def compile_package(
    package_dir,
    scenario_id="scn_pending_target",
    collection_id="",
    domain="general",
    uploaded_md_count=None,
    baseline_config=None,
    allow_pending=False,
):
    root = Path(package_dir)
    pre = preflight.check(root)
    if pre["errors"]:
        raise batch_config.Review("Preflight errors: " + "; ".join(pre["errors"]))
    if pre["pending"] and not allow_pending:
        raise batch_config.Review("Preflight pending fields require resolution (or --allow-pending)")

    soul_md = _read_text(_find_md(root, "Soul.md"))
    agents_md = _read_text(_find_md(root, "Agents.md"))
    script_md = _read_text(_find_md(root, "LiveScript.md"))
    index_md = _read_text(_find_md(root, "LiveScript_Nonempty_Line_Index.md"))
    media_md = _read_text(_find_md(root, "Media_Resources_and_Pending_Checks.md"))

    prologue_path = _find_md(root, "Prologue.md")
    prologue_md = _read_text(prologue_path) if prologue_path else ""
    livemat_path = _find_md(root, "LiveMat.md")
    livemat_md = _read_text(livemat_path) if livemat_path else ""

    settings = preflight.parse_kv_section(index_md, ["Scenario Settings", "场景配置", "配置摘要"]) or {}
    tables = preflight.parse_markdown_tables(index_md)
    emo_tbl = next((t for t in tables if t["header"] == preflight.EMOTION_HEADER), None)

    base_cfg = baseline_config or {}
    speech_entries = _build_speech_entries(script_md, emo_tbl, base_cfg.get("live_script_entries"))
    live_programme = _compile_programme(
        index_md,
        script_md,
        prologue_md,
        scenario_id,
        base_cfg.get("live_programme", {}).get("elements"),
    )
    workflows = _compile_workflows(
        media_md,
        set(pre["template_categories"]),
        scenario_id=scenario_id,
        baseline_workflows=base_cfg.get("interaction_workflows"),
        allow_pending=allow_pending,
    )
    audience, audience_temp_notice = _compile_audience(media_md)

    actual_md_count = len(pre["knowledge_files"]) if uploaded_md_count is None else uploaded_md_count
    know_mode = settings.get("Knowledge retrieval", "hybrid")
    know_limit_raw = settings.get("Knowledge limit", "dynamic")
    if actual_md_count <= 0:
        know_mode = "disabled"
        know_limit = 6
    elif str(know_limit_raw).lower() == "dynamic":
        know_limit = min(max(int(actual_md_count), 1), 50)
    else:
        know_limit = min(max(int(know_limit_raw), 1), 50)

    script_lang = settings.get("Generated script language", "English")
    sl_mode_raw = settings.get("Speech language mode", "").strip()
    emit_speech_language = bool(sl_mode_raw) and sl_mode_raw.lower() not in ("omit", "disabled", "none", "empty")
    replace_arrays = [
        "/live_audience/reject_keywords",
        "/live_audience/accept_keywords",
        "/live_script_entries",
        "/live_programme/elements",
        "/live_programme/media",
        "/interaction_workflows",
        *[f"/interaction_workflows/{i}/steps" for i in range(len(workflows))],
        *[f"/interaction_workflows/{i}/conditions/any_keywords" for i in range(len(workflows))],
    ]

    config_changes = {
        "speech_emotion_enabled": _parse_bool(settings.get("Speech emotion enabled", "true"), True),
        "live_mode": settings.get("Live mode", "manual"),
        "live_end_mode": settings.get("When content ends", "graceful"),
        "live_line_interval_ms": int(settings.get("Live line interval ms", "1200")),
        "live_interrupt_resume_seconds": int(settings.get("Resume after interruption s", "30")),
        "live_dh_chunk_mode": settings.get("Chunk mode", "medium"),
        "live_script_language": script_lang,
        "context_routing": {
            "memory": settings.get("Memory retrieval", "hybrid"),
            "memory_limit": int(settings.get("Memory limit", "6")),
            "knowledge": know_mode,
            "knowledge_limit": know_limit,
            "collection_id": collection_id,
            "domain": domain if know_mode != "disabled" else "",
        },
        "live_audience": audience,
        "live_audience_only": True,
        "live_prologue_md": prologue_md,
        "live_mat_md": livemat_md,
        "live_script_md": script_md,
        "live_script_entries": speech_entries,
        "live_programme": live_programme,
        "interaction_workflows": workflows,
    }
    if emit_speech_language:
        allowed_langs = _parse_csv(settings.get("Allowed speech languages", LANG_NAME_TO_CODE.get(script_lang, "en")))
        allowed_names = _parse_csv(settings.get("Allowed proper names", "EMPTY"))
        config_changes["speech_language"] = {
            "mode": sl_mode_raw,
            "allowed_languages": allowed_langs if sl_mode_raw == "fixed" else [],
            "allowed_names": allowed_names,
        }
        replace_arrays = ["/speech_language/allowed_languages", "/speech_language/allowed_names", *replace_arrays]

    nonempty = [line.strip() for line in script_md.splitlines() if line.strip()]
    checks = {
        "categories": pre["template_categories"],
        "spoken_lines": [idx for idx, line in enumerate(nonempty, 1) if not preflight.NOTE_RE.match(line)],
        "max_elements": 500,
    }

    issues = batch_config.validate(config_changes, checks)
    if issues:
        raise batch_config.Review("Compiled config validation issues: " + "; ".join(issues))

    return {
        "status": "OK",
        "package_format": pre["package_format"],
        "bot_profile": {
            "agents_md": agents_md,
            "soul_md": soul_md,
        },
        "knowledge_upload_files": pre["knowledge_files"],
        "knowledge_md_count": actual_md_count,
        "config_changes": config_changes,
        "replace_arrays": replace_arrays,
        "checks": checks,
        "audience_regression_reminder": audience_temp_notice,
        "sha256": pre["sha256"],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    parser.add_argument("--scenario-id", default="scn_pending_target")
    parser.add_argument("--collection-id", default="")
    parser.add_argument("--domain", default="general")
    parser.add_argument("--uploaded-md-count", type=int, default=None)
    parser.add_argument("--baseline", type=Path, default=None, help="Optional current scenario JSON for ID preservation")
    parser.add_argument("--allow-pending", action="store_true")
    args = parser.parse_args()
    try:
        baseline_cfg = None
        if args.baseline:
            raw = batch_config.load(args.baseline)
            baseline_cfg = raw.get("config", raw)
        result = compile_package(
            args.package,
            scenario_id=args.scenario_id,
            collection_id=args.collection_id,
            domain=args.domain,
            uploaded_md_count=args.uploaded_md_count,
            baseline_config=baseline_cfg,
            allow_pending=args.allow_pending,
        )
    except (batch_config.Review, OSError, ValueError, KeyError, TypeError) as exc:
        result = {"status": "REVIEW", "issues": [str(exc)]}
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0 if result["status"] == "OK" else 1


if __name__ == "__main__":
    raise SystemExit(main())

