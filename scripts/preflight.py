"""Read-only fastdh-live-package structure, trigger traceability & constraint preflight check; stdlib only."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import unicodedata

RULE = [
    "Rule ID", "Order", "Chinese name", "Enabled", "Event", "Keywords",
    "Match semantics", "Property ID", "LLM condition", "Acknowledgement",
    "Timing", "Completion", "Failure", "Cooldown seconds", "Cooldown scope",
    "Expiry seconds", "Basis",
]
STEP = [
    "Rule ID", "Step", "Action", "Wait seconds", "Text or prompt", "Spoken language",
    "Capability", "Parameters", "Template mode", "Template category",
    "Required switch", "Switch trigger", "Basis",
]
PROG_HEADER = [
    "Order", "Unit", "Type", "Template category", "Spoken start", "Spoken end",
    "Note line", "Script source", "Switch mode", "Background loop", "Duration (s)",
    "Count interaction", "End condition",
]
SIM_HEADER = ["Unit", "userId", "nickName", "Text", "Trigger keyword", "Expected rule"]
EMOTION_HEADER = ["Line", "Unit", "Spoken text", "Emotion"]
KV_HEADER = ["Field", "Value"]

VALID_EVENTS = {"Comments"}
VALID_ACTIONS = {
    "Speak text", "Generate reply", "Performance deployment",
    "Internal capability", "External capability", "Switch template",
}
VALID_TIMINGS = {"After current speech", "Immediately"}
VALID_COMPLETIONS = {"Resume previous content", "Stay active", "Finish"}
VALID_FAILURES = {"Abort remaining steps", "Continue optional steps"}
VALID_COOLDOWN_SCOPES = {"Per session", "Per viewer"}
VALID_TEMPLATE_MODES = {"Keep current template", "Fixed category", "LLM-assisted selection"}
VALID_TRIGGERS = {"Before this speech", "After this speech"}
VALID_EMOTIONS = {"natural", "non", "neutral", "happy", "sad", "angry", "fearful", "disgust", "surprised"}
VALID_SCRIPT_LANGUAGES = {
    "English", "Chinese", "French", "Spanish", "Russian",
    "German", "Korean", "Japanese", "Indonesian", "Vietnamese",
}
VALID_ELEMENT_TYPES = {"live", "template_video", "simulated_comment"}
VALID_END_CONDITIONS = {"video_ended", "script_exhausted", "duration", "performance_limit", "legacy"}
VALID_SWITCH_MODES = {"GRACEFUL", "HARD"}
ALIAS_RE = re.compile(r"^[a-z][a-z0-9_]{1,30}[a-z0-9]$")
CATEGORY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]{0,63}$")
MEDIA_KEY_RE = re.compile(r"^media_[A-Za-z0-9_-]+$")
NOTE_RE = re.compile(
    r"^(?:\[Configuration(?: note)?\s*\|\s*(U\d+)\s+end\]"
    r"|[【\[]配置说明\s*[｜|]\s*(U\d+)\s*结束[】\]])",
    re.IGNORECASE,
)
INLINE_EMOTION_RE = re.compile(
    r"(?:^\[(?:natural|non|neutral|happy|sad|angry|fearful|disgust|surprised)\](?:\s|$)"
    r"|\s\[(?:natural|non|neutral|happy|sad|angry|fearful|disgust|surprised)\]$"
    r"|\[emotion\s*:)",
    re.IGNORECASE,
)


def _split_row(line):
    stripped = line.strip()
    if not stripped.startswith("|") or not stripped.endswith("|"):
        return [c.strip() for c in stripped.strip("|").split("|")]
    return [c.strip() for c in stripped[1:-1].split("|")]


def parse_markdown_tables(text):
    """Parse all pipe tables in markdown along with preceding section heading context."""
    tables = []
    lines = text.splitlines()
    current_heading = ""
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.lstrip().startswith("#"):
            current_heading = line.lstrip("#").strip()
            i += 1
            continue
        if line.startswith("|") and i + 1 < len(lines) and re.fullmatch(r"[\s|:\-]+", lines[i + 1]):
            header = _split_row(line)
            i += 2
            rows = []
            malformed = False
            while i < len(lines) and lines[i].startswith("|"):
                cells = _split_row(lines[i])
                if len(cells) != len(header) or not all(cells):
                    malformed = True
                    rows.append({"__malformed_line__": i + 1, "__cells__": cells})
                else:
                    rows.append(dict(zip(header, cells)))
                i += 1
            tables.append({
                "heading": current_heading,
                "header": header,
                "rows": rows,
                "malformed": malformed,
            })
            continue
        i += 1
    return tables


def parse_tables(text):
    """Extract 17-column RULE and 13-column STEP tables."""
    found, errors = {}, []
    for tbl in parse_markdown_tables(text):
        header = tbl["header"]
        if not header or header[0] != "Rule ID":
            continue
        kind = "rules" if "Order" in header else "steps"
        expected = RULE if kind == "rules" else STEP
        if header != expected:
            errors.append(f"{kind}: unsupported header")
        if kind in found:
            errors.append(f"{kind}: duplicate table")
        rows = []
        for r in tbl["rows"]:
            if "__malformed_line__" in r:
                errors.append(f"{kind}: empty cell or wrong width at line {r['__malformed_line__']}")
            else:
                rows.append(r)
        found[kind] = rows
    for kind in ("rules", "steps"):
        if kind not in found:
            errors.append(f"{kind}: missing table")
    return found, errors


def parse_kv_section(text, heading_keywords):
    """Find a two-column | Field | Value | table under a matching heading."""
    for tbl in parse_markdown_tables(text):
        if tbl["header"] == KV_HEADER and any(k.lower() in tbl["heading"].lower() for k in heading_keywords):
            return {
                r["Field"]: r["Value"]
                for r in tbl["rows"]
                if "__malformed_line__" not in r
            }
    return None


def _is_empty_token(value):
    return str(value).strip().upper() in ("EMPTY", "NONE", "")


def _norm_fold(value):
    return unicodedata.normalize("NFKC", str(value)).casefold()


def _parse_keywords(raw):
    if _is_empty_token(raw) or str(raw).strip().upper() == "N/A":
        return []
    return [part.strip() for part in re.split(r"[,\n]", str(raw)) if part.strip()]


def _first_keyword_match(text, rules):
    """Mirror FastDH keyword matching: check rules in Order, first matching keyword wins."""
    folded_text = _norm_fold(text)
    for rule in rules or []:
        if "__malformed_line__" in rule:
            continue
        if rule.get("Enabled") != "true" or rule.get("Event") != "Comments":
            continue
        for kw in _parse_keywords(rule.get("Keywords", "")):
            if _norm_fold(kw) in folded_text:
                return rule["Rule ID"], kw
    return None, None


def validate_tables(text, categories):
    tables, errors = parse_tables(text)
    pending = []
    if errors:
        return tables, errors, pending
    rules, steps = tables["rules"], tables["steps"]
    ids = [r["Rule ID"] for r in rules]
    if len(ids) != len(set(ids)):
        errors.append("duplicate Rule ID")
    if [r["Order"] for r in rules] != [str(i + 1) for i in range(len(rules))]:
        errors.append("rule order must follow table order, starting at 1")
    if len(rules) > 50:
        errors.append("rules exceed maximum of 50")
    for row in rules + steps:
        for field, value in row.items():
            if value.upper().startswith("PENDING"):
                pending.append({
                    "rule_id": row["Rule ID"],
                    "step": row.get("Step"),
                    "field": field,
                    "value": value,
                })
    for rule in rules:
        rid = rule["Rule ID"]
        if rule["Event"] not in VALID_EVENTS and not rule["Event"].upper().startswith("PENDING"):
            errors.append(f"{rid}: only Comments rules are currently supported (got {rule['Event']})")
        if rule["Event"] == "Comments" and rule["Enabled"] != "true":
            errors.append(f"{rid}: configured comment rule must be enabled")
        if rule["Event"] == "Comments" and rule["Property ID"] != "N/A":
            errors.append(f"{rid}: comment property ID is not applicable")
        if rule["Timing"] not in VALID_TIMINGS and not rule["Timing"].upper().startswith("PENDING"):
            errors.append(f"{rid}: invalid Timing")
        if rule["Completion"] not in VALID_COMPLETIONS and not rule["Completion"].upper().startswith("PENDING"):
            errors.append(f"{rid}: invalid Completion")
        if rule["Failure"] not in VALID_FAILURES and not rule["Failure"].upper().startswith("PENDING"):
            errors.append(f"{rid}: invalid Failure")
        if rule["Cooldown scope"] not in VALID_COOLDOWN_SCOPES and not rule["Cooldown scope"].upper().startswith("PENDING"):
            errors.append(f"{rid}: invalid Cooldown scope")
        linked = [s for s in steps if s["Rule ID"] == rid]
        if not 1 <= len(linked) <= 8 or [s["Step"] for s in linked] != [str(i + 1) for i in range(len(linked))]:
            errors.append(f"{rid}: requires 1-8 contiguous ordered steps")
        if "Wait seconds" in (linked[0] if linked else {}):
            total_wait = 0
            for s in linked:
                w = s["Wait seconds"]
                if not w.isdigit() or not 0 <= int(w) <= 300:
                    errors.append(f"{rid} step {s['Step']}: Wait seconds must be integer 0-300")
                else:
                    total_wait += int(w)
            if total_wait > 1200:
                errors.append(f"{rid}: sum of Wait seconds ({total_wait}) exceeds 1200")
        for field, lower, upper in [("Cooldown seconds", 0, 86400), ("Expiry seconds", 1, 86400)]:
            value = rule[field]
            if field == "Expiry seconds" and value == "EMPTY":
                continue
            if not value.isdigit() or not lower <= int(value) <= upper:
                errors.append(f"{rid}: {field} needs a supported value or manual review")
    for step in steps:
        rid = step["Rule ID"]
        if rid not in ids:
            errors.append(f"{rid}: orphan step")
        if step["Action"] not in VALID_ACTIONS and not step["Action"].upper().startswith("PENDING"):
            errors.append(f"{rid}: unsupported Action {step['Action']}")
        category = step["Template category"]
        if category.upper().startswith("PENDING:"):
            category = category.partition(":")[2].strip()
        if step["Template mode"] == "Fixed category" and category not in categories:
            errors.append(f"{rid}: fixed template category not in package")
        if step["Action"] == "Switch template" and step["Switch trigger"] != "N/A":
            errors.append(f"{rid}: standalone switch has no speech trigger")
        if step["Action"] == "Switch template" and step["Template mode"] == "Keep current template":
            errors.append(f"{rid}: standalone Switch template requires Fixed or LLM-assisted mode")
        if step["Action"] == "Generate reply":
            if any(step[f] in ("EMPTY", "N/A") for f in ("Text or prompt", "Spoken language")):
                errors.append(f"{rid}: reply needs instruction and spoken language")
            elif step["Spoken language"] not in VALID_SCRIPT_LANGUAGES and not step["Spoken language"].upper().startswith("PENDING"):
                errors.append(f"{rid}: unsupported Spoken language {step['Spoken language']}")
        if step["Action"] == "Speak text" and step["Text or prompt"] in ("EMPTY", "N/A"):
            errors.append(f"{rid}: Speak text requires non-empty speech text")
    return tables, errors, pending


def _extract_script_spoken_lines(script_text):
    lines = [line.strip() for line in script_text.lstrip("\ufeff").splitlines() if line.strip()]
    spoken = {}
    errors = []
    for idx, val in enumerate(lines, 1):
        if NOTE_RE.match(val):
            continue
        if INLINE_EMOTION_RE.search(val):
            errors.append(f"LiveScript.md nonempty line {idx}: inline emotion tag belongs in emotion index table")
        spoken[idx] = val
    return lines, spoken, errors


def _validate_index(index_text, script_text, categories, rules=None, audience_kv=None):
    """Validate structured sections in LiveScript_Nonempty_Line_Index.md."""
    errors = []
    warnings = []
    parsed_tables = parse_markdown_tables(index_text)
    settings = parse_kv_section(index_text, ["Scenario Settings", "场景配置", "配置摘要"])
    prog_tbl = next((t for t in parsed_tables if t["header"] == PROG_HEADER), None)
    sim_tbl = next((t for t in parsed_tables if t["header"] == SIM_HEADER), None)
    emo_tbl = next((t for t in parsed_tables if t["header"] == EMOTION_HEADER), None)

    missing_sections = []
    if not settings:
        missing_sections.append("Scenario Settings")
    if not prog_tbl:
        missing_sections.append("Programme Orchestration")
    if not emo_tbl:
        missing_sections.append("Line Speech Emotions")
    if missing_sections:
        errors.append("LiveScript_Nonempty_Line_Index.md missing required sections: " + ", ".join(missing_sections))
        return {"format": "invalid", "errors": errors, "warnings": warnings}

    lang = settings.get("Generated script language")
    if lang and lang not in VALID_SCRIPT_LANGUAGES:
        errors.append(f"index settings: unsupported Generated script language '{lang}'")
    sl_mode = settings.get("Speech language mode")
    if sl_mode and sl_mode.lower() not in {"omit", "disabled", "none", "empty", "unconstrained", "auto", "fixed"}:
        errors.append(f"index settings: invalid Speech language mode '{sl_mode}'")
    if sl_mode == "fixed" and _is_empty_token(settings.get("Allowed speech languages", "")):
        errors.append("index settings: fixed speech language mode requires Allowed speech languages")
    mem_limit = settings.get("Memory limit")
    if mem_limit and (not mem_limit.isdigit() or not 1 <= int(mem_limit) <= 50):
        errors.append("index settings: Memory limit must be 1-50")
    know_limit = settings.get("Knowledge limit")
    if know_limit and know_limit.lower() != "dynamic" and (not know_limit.isdigit() or not 1 <= int(know_limit) <= 50):
        errors.append("index settings: Knowledge limit must be 'dynamic' or integer 1-50")

    all_nonempty, spoken_map, script_errs = _extract_script_spoken_lines(script_text)
    errors.extend(script_errs)

    # Check if index has a simulated comments heading with an outdated table width
    for tbl in parsed_tables:
        if "simulated comment" in tbl["heading"].lower() and tbl["header"] != SIM_HEADER:
            errors.append(f"Simulated Comments must use 6-column header {SIM_HEADER}")

    rule_ids = {r["Rule ID"] for r in (rules or []) if "__malformed_line__" not in r}
    rule_info_by_id = {
        r["Rule ID"]: (r.get("Cooldown scope", ""), r.get("Cooldown seconds", "0"))
        for r in (rules or [])
        if "__malformed_line__" not in r
    }
    sim_units_declared = set()
    sim_rule_by_unit = {}
    seen_sim_texts = {}
    if sim_tbl:
        for r in sim_tbl["rows"]:
            if "__malformed_line__" in r:
                errors.append(f"Simulated Comments: malformed row at line {r['__malformed_line__']}")
                continue
            unit = r["Unit"]
            uid = r["userId"]
            txt = r["Text"]
            trig = r["Trigger keyword"].strip()
            exp_rule = r["Expected rule"].strip()
            sim_units_declared.add(unit)

            if not 1 <= len(uid) <= 64 or any(ch.isspace() for ch in uid) or "&" in uid:
                errors.append(
                    f"Simulated Comments {unit}: userId length must be 1-64 without whitespace or '&' (got {uid!r})"
                )
            if not 1 <= len(txt) <= 500 or any(ord(ch) < 32 for ch in txt):
                errors.append(f"Simulated Comments {unit}: Text must be 1-500 single-line chars without control chars")
            norm_txt = " ".join(txt.split()).casefold()
            if norm_txt in seen_sim_texts:
                errors.append(
                    f"Simulated Comments {unit}: duplicate simulated comment Text (matches {seen_sim_texts[norm_txt]})"
                )
            elif norm_txt:
                seen_sim_texts[norm_txt] = unit

            # Validate Trigger keyword, Expected rule, and userId _suffix consistency (no '&', spaces -> _)
            expected_suffix = "LLM" if trig.upper() == "LLM" else re.sub(r"\s+", "_", trig)
            required_tail = f"_{expected_suffix}"
            if not uid.endswith(required_tail) or len(uid) <= len(required_tail):
                errors.append(
                    f"Simulated Comments {unit}: userId '{uid}' must end with '{required_tail}' without spaces or '&'"
                )

            exp_match = re.match(r"^(R\d+)\b", exp_rule)
            if not exp_match:
                errors.append(
                    f"Simulated Comments {unit}: Expected rule '{exp_rule}' must start with rule ID (e.g. R01)"
                )
            else:
                exp_rid = exp_match.group(1)
                sim_rule_by_unit[unit] = exp_rid
                if rules is not None:
                    if exp_rid not in rule_ids:
                        errors.append(f"Simulated Comments {unit}: Expected rule '{exp_rid}' missing in Interaction Rules")
                    matched_rid, matched_kw = _first_keyword_match(txt, rules)
                    if trig.upper() == "LLM":
                        if matched_rid is not None:
                            errors.append(
                                f"Simulated Comments {unit}: Trigger keyword is LLM but Text matches keyword '{matched_kw}' of {matched_rid}"
                            )
                    else:
                        if _norm_fold(trig) not in _norm_fold(txt):
                            errors.append(
                                f"Simulated Comments {unit}: Trigger keyword '{trig}' does not appear in Text"
                            )
                        elif matched_rid is None:
                            errors.append(
                                f"Simulated Comments {unit}: Trigger keyword '{trig}' does not match any enabled rule Keywords"
                            )
                        elif matched_rid != exp_rid:
                            errors.append(
                                f"Simulated Comments {unit}: Expected rule {exp_rid} is preempted by earlier rule {matched_rid} ('{matched_kw}')"
                            )
                        elif _norm_fold(matched_kw) != _norm_fold(trig):
                            errors.append(
                                f"Simulated Comments {unit}: first matching keyword in {exp_rid} is '{matched_kw}', not '{trig}'"
                            )

    rows = prog_tbl["rows"]
    if len(rows) > 500:
        errors.append(f"Programme Orchestration exceeds 500 elements ({len(rows)})")
    prog_rows = []
    prev_etype = None
    prev_unit = None
    has_sim_row = False
    burst_units = []
    max_adjacent_run = 0
    for r in rows:
        if "__malformed_line__" in r:
            errors.append(f"Programme Orchestration: malformed row at line {r['__malformed_line__']}")
            continue
        prog_rows.append(r)
        etype = r["Type"]
        if etype not in VALID_ELEMENT_TYPES:
            errors.append(f"Programme {r['Unit']}: unsupported Type '{etype}'")
        if r["End condition"] not in VALID_END_CONDITIONS:
            errors.append(f"Programme {r['Unit']}: invalid End condition '{r['End condition']}'")
        if etype == "template_video" and r["Template category"] not in categories:
            errors.append(f"Programme {r['Unit']}: template_video category '{r['Template category']}' missing in package")
        if r["Switch mode"] not in ("N/A", *VALID_SWITCH_MODES):
            errors.append(f"Programme {r['Unit']}: invalid Switch mode '{r['Switch mode']}'")
        if r["Script source"] == "script":
            if not r["Spoken start"].isdigit() or not r["Spoken end"].isdigit():
                errors.append(f"Programme {r['Unit']}: script source requires numeric Spoken start/end")
            else:
                s_line, e_line = int(r["Spoken start"]), int(r["Spoken end"])
                if s_line < 1 or e_line < s_line or e_line > len(all_nonempty):
                    errors.append(f"Programme {r['Unit']}: line range {s_line}-{e_line} out of bounds")
                elif any(n not in spoken_map for n in range(s_line, e_line + 1)):
                    errors.append(f"Programme {r['Unit']}: line range {s_line}-{e_line} includes configuration note")
        if r["Script source"] == "none" and r["End condition"] == "script_exhausted":
            errors.append(f"Programme {r['Unit']}: source=none cannot use script_exhausted")
        if etype == "live" and r["Script source"] == "none" and r["End condition"] == "duration":
            warnings.append(
                f"Programme {r['Unit']}: unscripted duration element (source=none) without spoken script"
            )
        if r["End condition"] == "duration":
            dur = r["Duration (s)"]
            if not dur.isdigit() or not 1 <= int(dur) <= 86400:
                errors.append(f"Programme {r['Unit']}: duration end condition requires integer 1-86400")
        if r["End condition"] == "performance_limit":
            errors.append(f"Programme {r['Unit']}: avoid performance_limit with max_performances=1 due to backend bug")
        if etype == "simulated_comment":
            has_sim_row = True
            burst_units.append(r["Unit"])
            if len(burst_units) > max_adjacent_run:
                max_adjacent_run = len(burst_units)
            if r["Unit"] not in sim_units_declared:
                errors.append(f"Programme {r['Unit']}: simulated_comment missing row in Simulated Comments table")
            if prev_etype == "simulated_comment":
                warnings.append(
                    f"Programme {r['Unit']}: adjacent simulated_comment right after {prev_unit}; verify Per viewer cooldown scope and sufficient live digestion window"
                )
                cur_rid = sim_rule_by_unit.get(r["Unit"])
                prev_rids = [sim_rule_by_unit.get(u) for u in burst_units[:-1]]
                if cur_rid and cur_rid in prev_rids:
                    scope_val, cd_val = rule_info_by_id.get(cur_rid, ("", "0"))
                    if scope_val == "Per session" and cd_val.isdigit() and int(cd_val) > 0:
                        errors.append(
                            f"Programme {r['Unit']}: adjacent simulated_comment wave hits {cur_rid} repeatedly with Cooldown scope 'Per session'; switch {cur_rid} to 'Per viewer' so consecutive triggers are not swallowed"
                        )
        else:
            burst_units = []
        prev_etype = etype
        prev_unit = r["Unit"]

    if max_adjacent_run >= 2 and audience_kv and str(audience_kv.get("Enabled", "false")).strip().lower() == "true":
        cap_raw = str(audience_kv.get("Capacity", "20")).strip()
        if cap_raw.isdigit() and int(cap_raw) < max_adjacent_run:
            errors.append(
                f"Audience Comment Selection: Capacity ({cap_raw}) is smaller than consecutive simulated_comment burst ({max_adjacent_run})"
            )

    if has_sim_row and not sim_tbl:
        errors.append("Simulated Comments table is required when programme contains simulated_comment elements")

    if not _is_empty_token(settings.get("Programme loop", "")):
        loop_val = settings["Programme loop"]
        m = re.fullmatch(r"(\d+)\s*-\s*(\d+)", loop_val)
        if not m:
            errors.append(f"Programme loop '{loop_val}' must be '<start>-<end>' or EMPTY")
        else:
            ls, le = int(m.group(1)), int(m.group(2))
            if ls < 1 or le < ls or le > len(prog_rows):
                errors.append(f"Programme loop {ls}-{le} out of range 1..{len(prog_rows)}")
            else:
                for idx in range(ls - 1, le):
                    if prog_rows[idx]["Script source"] == "prologue":
                        errors.append(f"Programme loop must not include Prologue element {prog_rows[idx]['Unit']}")

    emo_lines = {}
    for r in emo_tbl["rows"]:
        if "__malformed_line__" in r:
            errors.append(f"Line Speech Emotions: malformed row at line {r['__malformed_line__']}")
            continue
        if not r["Line"].isdigit():
            errors.append(f"Line Speech Emotions: non-numeric Line '{r['Line']}'")
            continue
        ln = int(r["Line"])
        if r["Emotion"] not in VALID_EMOTIONS:
            errors.append(f"Line Speech Emotions line {ln}: invalid emotion '{r['Emotion']}'")
        emo_lines[ln] = r["Spoken text"]
    for ln, expected_text in spoken_map.items():
        if ln not in emo_lines:
            errors.append(f"Line Speech Emotions: missing spoken line {ln}")
        elif emo_lines[ln].strip() != expected_text.strip():
            warnings.append(f"Line Speech Emotions line {ln}: snippet text differs from LiveScript.md")

    return {"format": "schema_v2", "errors": errors, "warnings": warnings}


def check(root):
    root = Path(root)
    errors, warnings, fingerprints, categories, media_keys = [], [], {}, set(), set()
    knowledge_files = []
    required = [
        "Soul.md", "Agents.md", "LiveScript.md",
        "LiveScript_Nonempty_Line_Index.md", "Media_Resources_and_Pending_Checks.md",
    ]
    files = {p.name.casefold(): p for p in root.glob("*.md")}
    texts = {}
    for name in required:
        p = files.get(name.casefold())
        if not p:
            errors.append(f"missing {name}")
            continue
        raw = p.read_bytes()
        texts[name] = raw.decode("utf-8-sig")
        fingerprints[name] = hashlib.sha256(raw).hexdigest()

    for opt_name in ("Prologue.md", "LiveMat.md"):
        p = files.get(opt_name.casefold())
        if p:
            raw = p.read_bytes()
            texts[opt_name] = raw.decode("utf-8-sig")
            fingerprints[opt_name] = hashlib.sha256(raw).hexdigest()

    for p in sorted(root.glob("video_template_*.md")):
        raw = p.read_bytes()
        content = raw.decode("utf-8-sig")
        match = re.search(r"^video_template_category:\s*(\S+)\s*$", content, re.M)
        if not match:
            errors.append(f"{p.name}: missing category")
        elif not CATEGORY_RE.fullmatch(match[1]):
            errors.append(f"{p.name}: invalid category format '{match[1]}'")
        elif match[1] in categories:
            errors.append(f"{p.name}: duplicate category")
        else:
            categories.add(match[1])
        if len(re.findall(r"^##\s+Introduction\b", content, re.M)) > 1:
            warnings.append(f"{p.name}: duplicate '## Introduction' heading")
        fingerprints[p.name] = hashlib.sha256(raw).hexdigest()
        knowledge_files.append(p.name)

    for p in sorted(root.glob("multimedia_*.md")):
        raw = p.read_bytes()
        content = raw.decode("utf-8-sig")
        match = re.search(r"^media_key:\s*(\S+)\s*$", content, re.M)
        if not match:
            errors.append(f"{p.name}: missing media_key")
        elif not MEDIA_KEY_RE.fullmatch(match[1]):
            errors.append(f"{p.name}: invalid media_key '{match[1]}'")
        elif match[1] in media_keys:
            errors.append(f"{p.name}: duplicate media_key")
        else:
            media_keys.add(match[1])
        if len(re.findall(r"^##\s+Introduction\b", content, re.M)) > 1:
            warnings.append(f"{p.name}: duplicate '## Introduction' heading")
        fingerprints[p.name] = hashlib.sha256(raw).hexdigest()
        knowledge_files.append(p.name)

    media_text = texts.get("Media_Resources_and_Pending_Checks.md", "")
    tables, issues, pending = validate_tables(media_text, categories)
    errors.extend(issues)

    audience_kv = parse_kv_section(media_text, ["Audience Comment Selection", "观众评论筛选"])
    if audience_kv:
        cap = audience_kv.get("Capacity", "20")
        if not cap.isdigit() or not 1 <= int(cap) <= 200:
            errors.append("Audience Comment Selection: Capacity must be 1-200")
        exp = audience_kv.get("Expiry seconds", "EMPTY")
        if exp != "EMPTY" and (not exp.isdigit() or not 1 <= int(exp) <= 86400):
            errors.append("Audience Comment Selection: Expiry seconds must be EMPTY or 1-86400")

    index_check = _validate_index(
        texts.get("LiveScript_Nonempty_Line_Index.md", ""),
        texts.get("LiveScript.md", ""),
        categories,
        rules=tables.get("rules"),
        audience_kv=audience_kv,
    )
    errors.extend(index_check["errors"])
    warnings.extend(index_check["warnings"])

    k_count = len(knowledge_files)
    rec_k_limit = min(max(k_count, 1), 50) if k_count > 0 else 0

    return {
        "status": "REVIEW" if errors or pending else "OK",
        "errors": errors,
        "warnings": warnings,
        "pending": pending,
        "package_format": index_check["format"],
        "rules": len(tables.get("rules", [])),
        "steps": len(tables.get("steps", [])),
        "template_categories": sorted(categories),
        "media_keys": sorted(media_keys),
        "knowledge_files": knowledge_files,
        "recommended_knowledge_limit": rec_k_limit,
        "sha256": fingerprints,
        "script_nonempty_lines": sum(bool(line.strip()) for line in texts.get("LiveScript.md", "").splitlines()),
        "scope": "Structure and constraint validation only; no semantic, bilingual, or live playback verification.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path)
    args = parser.parse_args()
    try:
        result = check(args.package)
    except (OSError, UnicodeError) as exc:
        result = {"status": "ERROR", "errors": [str(exc)]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "OK" else 1


if __name__ == "__main__":
    raise SystemExit(main())
