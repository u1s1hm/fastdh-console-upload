"""Offline batch merge/validation (FastDH schema v2). No browser, network, credentials or source writes."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import re
import uuid

DEPRECATED_ELEMENT_KEYS = {"template_required", "block_comments", "lip_sync", "optional", "transition_after"}
ALLOWED_ELEMENT_TYPES = {"live", "template_video", "simulated_comment"}
VALID_EMOTIONS = {"natural", "non", "neutral", "happy", "sad", "angry", "fearful", "disgust", "surprised"}
VALID_SPEECH_LANG_CODES = {"en", "zh", "fr", "es", "ru", "de", "ko", "ja", "id", "vi"}
VALID_END_CONDITIONS = {"video_ended", "script_exhausted", "duration", "performance_limit", "legacy"}
MAX_PROGRAMME_ELEMENTS = 500
MAX_PROGRAMME_UTF8_BYTES = 1_000_000


class Review(ValueError):
    pass


def pointer(path, key):
    return path + "/" + str(key).replace("~", "~0").replace("/", "~1")


def element_id(scenario_id, unit_id):
    """Candidate for NEW schema-v2 elements only; reuse existing bindings first."""
    if not scenario_id or not unit_id:
        raise Review("scenario and stable source unit required")
    return "lpe_" + uuid.uuid5(
        uuid.NAMESPACE_URL, json.dumps([scenario_id, unit_id], ensure_ascii=False)
    ).hex


def identified(items, path):
    result = {}
    for item in items:
        if isinstance(item, dict) and "id" in item:
            ident = item["id"]
            if not isinstance(ident, str) or not ident or ident in result:
                raise Review(path + ": empty/duplicate/invalid ID")
            result[ident] = item
    return result


def _normalize_element_for_write(item):
    """Strip server snake_case readback keys so FastDH POST config-save receives write-valid camelCase."""
    if not isinstance(item, dict):
        return item
    out = deepcopy(item)
    uid = out.pop("user_id", None)
    uinfo = out.pop("user_info", None)
    out.pop("nick_name", None)
    out.pop("nickName", None)
    if out.get("type") == "simulated_comment":
        if "userId" not in out and uid is not None:
            out["userId"] = uid
        if "userInfo" not in out and uinfo is not None:
            out["userInfo"] = uinfo
    else:
        out.pop("userId", None)
        out.pop("userInfo", None)
        if out.get("text") == "":
            out.pop("text", None)
    return out


def merge(base, changes, replace_arrays, delete_ids, path=""):
    is_prog_element = bool(re.fullmatch(r"/live_programme/elements/\d+", path))
    if isinstance(base, dict) and isinstance(changes, dict):
        result = _normalize_element_for_write(base) if is_prog_element else deepcopy(base)
        for key, value in changes.items():
            result[key] = merge(
                result.get(key), value, replace_arrays, delete_ids, pointer(path, key)
            )
        return _normalize_element_for_write(result) if is_prog_element else result
    if isinstance(changes, dict):
        res = merge({}, changes, replace_arrays, delete_ids, path)
        return _normalize_element_for_write(res) if is_prog_element else res
    if isinstance(base, dict):
        raise Review(path + ": object cannot become a scalar")
    if isinstance(changes, list):
        if path not in replace_arrays:
            raise Review(path + ": array replacement must be explicit")
        old = identified(base, path) if isinstance(base, list) else {}
        new = identified(changes, path)
        if set(old) - set(new) - set(delete_ids):
            raise Review(path + ": existing IDs would be removed without explicit scope")
        return [
            merge(old[item["id"]], item, replace_arrays, delete_ids, pointer(path, i))
            if isinstance(item, dict) and item.get("id") in old
            else merge(None, item, replace_arrays, delete_ids, pointer(path, i))
            for i, item in enumerate(changes)
        ]
    if isinstance(base, list):
        raise Review(path + ": use an explicit array replacement, not a scalar/null")
    return deepcopy(changes)


def _normalize_element_for_compare(item):
    if not isinstance(item, dict):
        return item
    out = deepcopy(item)
    if out.get("type") == "simulated_comment":
        if "userId" in out and "user_id" not in out:
            out["user_id"] = out.pop("userId")
        elif "userId" in out:
            out.pop("userId")
        if "userInfo" in out and "user_info" not in out:
            out["user_info"] = out.pop("userInfo")
        elif "userInfo" in out:
            out.pop("userInfo")
        out.pop("nickName", None)
        out.pop("nick_name", None)
    else:
        for k in ("text", "userId", "user_id", "userInfo", "user_info"):
            if k in out and not out[k]:
                out.pop(k, None)
    return out


def _normalize_for_compare(value, path):
    if re.fullmatch(r"/live_programme/elements/\d+", path) and isinstance(value, dict):
        return _normalize_element_for_compare(value)
    if re.fullmatch(r"/interaction_workflows/\d+", path) and isinstance(value, dict):
        out = deepcopy(value)
        out.pop("revision", None)
        out.pop("schema_version", None)
        return out
    return value


def differences(expected, actual, path="", subset=False):
    """Return paths, never values. Subset is used only at config's top level."""
    expected = _normalize_for_compare(expected, path)
    actual = _normalize_for_compare(actual, path)
    if isinstance(expected, dict) and isinstance(actual, dict):
        keys = set(expected) if subset else set(expected) | set(actual)
        if re.fullmatch(r"/interaction_workflows/\d+", path):
            keys = set(expected)
        result = []
        for key in sorted(keys):
            child = pointer(path, key)
            if key not in expected or key not in actual:
                result.append(child)
            else:
                result.extend(differences(expected[key], actual[key], child))
        return result
    if isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            return [path]
        return [
            p
            for i, (a, b) in enumerate(zip(expected, actual))
            for p in differences(a, b, pointer(path, i))
        ]
    if isinstance(expected, str) and isinstance(actual, str):
        if path in ("/live_script_md", "/soul_md", "/agents_md", "/live_prologue_md", "/live_mat_md"):
            expected, actual = expected.replace("\r\n", "\n"), actual.replace("\r\n", "\n")
    return [] if type(expected) is type(actual) and expected == actual else [path or "/"]


def validate(config, checks):
    issues = []
    programme = config.get("live_programme")
    if programme is not None:
        if not isinstance(programme, dict) or programme.get("schema_version") != "2":
            raise Review('live_programme: only observed schema_version "2" is checked')
        prog_bytes = len(json.dumps(programme, ensure_ascii=False).encode("utf-8"))
        if prog_bytes > MAX_PROGRAMME_UTF8_BYTES:
            issues.append(f"live_programme exceeds 1,000,000 UTF-8 bytes ({prog_bytes})")
        elements = programme.get("elements")
        if not isinstance(elements, list):
            raise Review("live_programme.elements must be an array")
        identified(elements, "/live_programme/elements")
        limit = checks.get("max_elements")
        if limit is None:
            limit = MAX_PROGRAMME_ELEMENTS
        elif type(limit) is not int or limit < 1:
            raise Review("max_elements needs current positive integer evidence or null")
        if len(elements) > limit:
            issues.append("programme exceeds supplied current limit")
        ls, le = programme.get("loop_start"), programme.get("loop_end")
        if (ls is None) != (le is None):
            issues.append("live_programme: loop_start and loop_end must both be set or both null")
        elif ls is not None and (type(ls) is not int or type(le) is not int or not (0 <= ls < le <= len(elements))):
            issues.append("live_programme: invalid 0-based half-open [loop_start, loop_end) bounds")
        for i, item in enumerate(elements):
            path = f"/live_programme/elements/{i}"
            if not isinstance(item, dict):
                issues.append(path + ": object required")
                continue
            if not re.fullmatch(r"lpe_[a-f0-9]{32}", str(item.get("id", ""))):
                issues.append(path + ": invalid observed v2 element ID")
            bad_legacy = sorted(DEPRECATED_ELEMENT_KEYS & set(item))
            if bad_legacy:
                issues.append(path + f": deprecated v1 keys present: {','.join(bad_legacy)}")
            etype = item.get("type")
            if etype is not None and etype not in ALLOWED_ELEMENT_TYPES:
                issues.append(path + f": unsupported element type '{etype}'")
            if item.get("max_performances") == 1 and item.get("end_condition") == "performance_limit":
                issues.append(path + ": max_performances=1 with performance_limit triggers known backend bug (§9.3)")
            if etype == "simulated_comment":
                txt = item.get("text", "")
                uid = item.get("userId", item.get("user_id", ""))
                uinfo = item.get("userInfo", item.get("user_info"))
                if not isinstance(txt, str) or not 1 <= len(txt) <= 500 or any(ord(ch) < 32 for ch in txt):
                    issues.append(path + ": simulated_comment text must be 1-500 single-line chars without control chars")
                if not isinstance(uid, str) or not 1 <= len(uid) <= 64 or any(ch.isspace() for ch in uid) or "&" in uid:
                    issues.append(path + ": simulated_comment userId/user_id must be 1-64 chars without whitespace or '&'")
                if not isinstance(uinfo, str) or not 1 <= len(uinfo) <= 2048:
                    issues.append(path + ": simulated_comment userInfo/user_info must be JSON string")
                else:
                    try:
                        parsed_ui = json.loads(uinfo)
                        if not isinstance(parsed_ui, dict) or "nickname" not in parsed_ui or "imgurl" not in parsed_ui:
                            issues.append(path + ": userInfo JSON string must contain nickname and imgurl")
                    except ValueError:
                        issues.append(path + ": userInfo must be valid JSON string")
            category = item.get("template_category")
            if category and category not in checks.get("categories", []):
                issues.append(path + ": category absent from confirmed package mapping")
            start, end = item.get("line_start"), item.get("line_end")
            if start not in (None, 0) or end not in (None, 0):
                if type(start) is not int or type(end) is not int or not 1 <= start <= end:
                    if not (start == 1 and end == 0):
                        issues.append(path + ": invalid nonempty line range")
                else:
                    allowed = set(checks.get("spoken_lines", []))
                    if end - start + 1 > len(allowed) or any(n not in allowed for n in range(start, end + 1)):
                        issues.append(path + ": range contains unapproved/note lines")

    rules = config.get("interaction_workflows", [])
    if not isinstance(rules, list):
        raise Review("interaction_workflows must be an array")
    if len(rules) > 50:
        issues.append("/interaction_workflows: exceeds maximum of 50 rules")
    identified(rules, "/interaction_workflows")
    for i, rule in enumerate(rules):
        if not isinstance(rule, dict) or type(rule.get("enabled")) is not bool:
            issues.append(f"/interaction_workflows/{i}: object and enabled boolean required")
            continue
        steps = rule.get("steps")
        if not isinstance(steps, list) or not 1 <= len(steps) <= 8:
            issues.append(f"/interaction_workflows/{i}: requires 1-8 ordered steps")
            continue
        total_wait = 0
        for j, st in enumerate(steps):
            w = st.get("audience_wait_seconds", 0)
            if type(w) is not int or not 0 <= w <= 300:
                issues.append(f"/interaction_workflows/{i}/steps/{j}: audience_wait_seconds must be int 0-300")
            else:
                total_wait += w
        if total_wait > 1200:
            issues.append(f"/interaction_workflows/{i}: total audience_wait_seconds ({total_wait}) exceeds 1200")

    entries = config.get("live_script_entries")
    if entries is not None:
        if not isinstance(entries, list):
            issues.append("/live_script_entries: must be an array")
        else:
            for k, row in enumerate(entries):
                if not isinstance(row, dict) or row.get("emotion") not in VALID_EMOTIONS:
                    issues.append(f"/live_script_entries/{k}: invalid emotion tag")
            script_md = config.get("live_script_md")
            if isinstance(script_md, str) and script_md.strip():
                nonempty = [ln.strip() for ln in script_md.splitlines() if ln.strip()]
                if [str(row.get("text", "")).strip() for row in entries] != nonempty:
                    issues.append("/live_script_entries: texts out of sync with live_script_md nonempty lines")

    sl = config.get("speech_language")
    if isinstance(sl, dict):
        mode = sl.get("mode", "unconstrained")
        if mode not in {"unconstrained", "auto", "fixed"}:
            issues.append("/speech_language/mode: must be unconstrained, auto, or fixed")
        langs = sl.get("allowed_languages", [])
        if mode == "fixed" and (not isinstance(langs, list) or not langs or not all(x in VALID_SPEECH_LANG_CODES for x in langs)):
            issues.append("/speech_language/allowed_languages: fixed mode requires valid 2-letter codes")
        names = sl.get("allowed_names", [])
        if not isinstance(names, list) or len(names) > 64:
            issues.append("/speech_language/allowed_names: max 64 strings")

    cr = config.get("context_routing")
    if isinstance(cr, dict):
        for lim_key in ("memory_limit", "knowledge_limit"):
            if lim_key in cr and (type(cr[lim_key]) is not int or not 1 <= cr[lim_key] <= 50):
                issues.append(f"/context_routing/{lim_key}: must be int 1-50")

    return issues


def identity(snapshot, target):
    if (
        set(target) != {"agent_id", "scenario_id"}
        or not all(isinstance(v, str) and v for v in target.values())
        or snapshot.get("target") != target
    ):
        raise Review("target identity mismatch or missing actual IDs")
    if not isinstance(snapshot.get("config"), dict):
        raise Review("config object required")


def prepare(data):
    target, base, current = data["target"], data["baseline"], data["current"]
    identity(base, target)
    identity(current, target)
    if not base.get("revision") or not current.get("revision"):
        raise Review("fresh baseline/current revision required")
    if base["revision"] != current["revision"] or base["config"] != current["config"]:
        raise Review("baseline changed: re-read and rebase before submitting")
    if not isinstance(data["changes"], dict):
        raise Review("changes must be an object")
    config = merge(
        base["config"],
        data["changes"],
        data.get("replace_arrays", []),
        data.get("delete_ids", []),
    )
    if isinstance(config.get("live_programme"), dict) and isinstance(
        config["live_programme"].get("elements"), list
    ):
        config["live_programme"]["elements"] = [
            _normalize_element_for_write(item)
            for item in config["live_programme"]["elements"]
        ]
    config["live_audience_only"] = True

    issues = validate(config, data.get("checks", {}))
    if issues:
        return {"status": "REVIEW", "issues": issues}
    paths = differences(base["config"], config)
    return {
        "status": "OK",
        "target": target,
        "revision": current["revision"],
        "changed_paths": paths,
        "save_needed": bool(paths),
        "config": config,
        "scope": "Local merge and selected invariants only; server/schema/readback still required.",
    }


def compare(expected, actual):
    identity(expected, expected["target"])
    identity(actual, expected["target"])
    exp_cfg = deepcopy(expected["config"])
    act_cfg = deepcopy(actual["config"])
    for derived_key in ("capability_grants", "external_capability_grants"):
        exp_cfg.pop(derived_key, None)
        act_cfg.pop(derived_key, None)
    paths = differences(exp_cfg, act_cfg, subset=True)
    return {
        "status": "REVIEW" if paths else "OK",
        "different_paths": paths,
        "scope": "Provided config scope only; not proof of server origin or live behaviour.",
    }


def recovery_action(expected, observed, state):
    """Offline decision aid: unknown/failed observations never authorize blind retry."""
    if state == "processing":
        return "wait_existing_job"
    if state == "saved" and observed is not None:
        return "skip" if expected == observed else "rebase"
    if state == "confirmed_absent":
        return "retry_in_authorized_scope"
    return "readback_required"


def load(path):
    def reject_constant(value):
        raise Review("nonfinite JSON number: " + value)

    return json.loads(Path(path).read_text(encoding="utf-8-sig"), parse_constant=reject_constant)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("prepare").add_argument("input")
    cmp = sub.add_parser("compare")
    cmp.add_argument("expected")
    cmp.add_argument("actual")
    sub.add_parser("recover").add_argument("input")
    args = parser.parse_args()
    try:
        if args.command == "prepare":
            result = prepare(load(args.input))
        elif args.command == "compare":
            result = compare(load(args.expected), load(args.actual))
        else:
            data = load(args.input)
            result = {
                "status": "OK",
                "action": recovery_action(
                    data["expected"], data.get("observed"), data["state"]
                ),
                "scope": "Decision from supplied evidence only; performs no retry or write.",
            }
    except (Review, OSError, ValueError, KeyError, TypeError) as exc:
        result = {"status": "REVIEW", "issues": [str(exc)]}
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return 0 if result["status"] == "OK" else 1


if __name__ == "__main__":
    raise SystemExit(main())
