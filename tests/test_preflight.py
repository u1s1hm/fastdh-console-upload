import importlib.util
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("preflight", ROOT / "scripts/preflight.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def table(header, rows):
    return "\n".join(
        ["| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * len(header)) + " |"]
        + ["| " + " | ".join(row) + " |" for row in rows]
    )


def sample_rule_and_step():
    rule = [
        "R01", "1", "指定模板", "true", "Comments", "111, hello", "substring", "N/A", "EMPTY", "EMPTY",
        "After current speech", "Resume previous content", "Abort remaining steps", "1",
        "Per session", "EMPTY", "合成测试规则",
    ]
    step = [
        "R01", "1", "Switch template", "0", "N/A", "N/A", "N/A", "N/A", "Fixed category", "test_base",
        "true", "N/A", "合成测试步骤",
    ]
    return rule, step


def write_complete_package(root, rules=None, steps=None, prog_rows=None, sim_rows=None, script="Line one.\n[Configuration | U01 end] END\n", emo_rows=None):
    (root / "Soul.md").write_text("Synthetic Soul", encoding="utf-8")
    (root / "Agents.md").write_text("Synthetic Agents", encoding="utf-8")
    (root / "LiveScript.md").write_text(script, encoding="utf-8")
    (root / "video_template_1.md").write_text("video_template_1\nvideo_template_category: test_base\n\n## Introduction\nBase.\n", encoding="utf-8")
    if rules is None or steps is None:
        r, s = sample_rule_and_step()
        rules = [r]
        steps = [s]
    (root / "Media_Resources_and_Pending_Checks.md").write_text(
        table(m.RULE, rules) + "\n\n" + table(m.STEP, steps), encoding="utf-8"
    )
    prog_rows = prog_rows or [
        ["1", "U01", "live", "test_base", "1", "1", "2", "script", "GRACEFUL", "false", "N/A", "true", "video_ended"]
    ]
    emo_rows = emo_rows or [["1", "U01", "Line one.", "natural"]]
    idx_md = (
        "## Scenario Settings\n"
        + table(m.KV_HEADER, [["Generated script language", "English"], ["Knowledge limit", "dynamic"]])
        + "\n\n## Programme Orchestration\n"
        + table(m.PROG_HEADER, prog_rows)
        + (("\n\n## Simulated Comments\n" + table(m.SIM_HEADER, sim_rows)) if sim_rows is not None else "")
        + "\n\n## Line Speech Emotions\n"
        + table(m.EMOTION_HEADER, emo_rows)
    )
    (root / "LiveScript_Nonempty_Line_Index.md").write_text(idx_md, encoding="utf-8")


class Preflight(unittest.TestCase):
    def test_complete_package_read_only_and_ok(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            write_complete_package(
                p,
                prog_rows=[
                    ["1", "U01", "live", "test_base", "1", "1", "2", "script", "GRACEFUL", "true", "N/A", "true", "video_ended"],
                    ["2", "S01", "simulated_comment", "N/A", "—", "—", "—", "none", "N/A", "N/A", "N/A", "N/A", "legacy"],
                ],
                sim_rows=[["S01", "sim_01_111", "Guest", "Send 111 hello now", "111", "R01 指定模板"]],
            )
            before = {f.name: f.read_bytes() for f in p.iterdir()}
            res = m.check(p)
            self.assertEqual(res["status"], "OK", res)
            self.assertEqual(res["recommended_knowledge_limit"], 1)
            self.assertEqual(before, {f.name: f.read_bytes() for f in p.iterdir()})

    def test_zero_rules(self):
        self.assertEqual(m.validate_tables(table(m.RULE, []) + "\n\n" + table(m.STEP, []), set())[1], [])

    def test_comments_only_enforced_and_explicit_expiry(self):
        r, s = sample_rule_and_step()
        self.assertEqual(m.validate_tables(table(m.RULE, [r]) + "\n\n" + table(m.STEP, [s]), {"test_base"})[1], [])

        bad_gift = list(r)
        bad_gift[m.RULE.index("Event")] = "Gifts"
        errs = m.validate_tables(table(m.RULE, [bad_gift]) + "\n\n" + table(m.STEP, [s]), {"test_base"})[1]
        self.assertTrue(any("only Comments" in e for e in errs))

        bad_empty = list(r)
        bad_empty[m.RULE.index("Expiry seconds")] = ""
        self.assertTrue(m.validate_tables(table(m.RULE, [bad_empty]) + "\n\n" + table(m.STEP, [s]), {"test_base"})[1])

    def test_bad_steps_and_wait_limits(self):
        for field, value in [
            ("Rule ID", "R99"),
            ("Switch trigger", "Before this speech"),
            ("Template category", "missing"),
            ("Step", "2"),
            ("Wait seconds", "301"),
            ("Wait seconds", "-1"),
        ]:
            with self.subTest(field=field, value=value):
                r, s = sample_rule_and_step()
                s[m.STEP.index(field)] = value
                self.assertTrue(m.validate_tables(table(m.RULE, [r]) + "\n\n" + table(m.STEP, [s]), {"test_base"})[1])

        r, _ = sample_rule_and_step()
        steps = [
            [
                "R01", str(i), "Generate reply", "300", "用中文要求回复英语。", "English", "N/A", "N/A",
                "Keep current template", "N/A", "N/A", "N/A", "合成",
            ]
            for i in range(1, 6)
        ]
        errs = m.validate_tables(table(m.RULE, [r]) + "\n\n" + table(m.STEP, steps), set())[1]
        self.assertTrue(any("exceeds 1200" in e for e in errs))

    def test_missing_tables_rejected(self):
        self.assertTrue(m.validate_tables("Existing narrative only", set())[1])

    def test_pending_category_distinct_from_invalid_category(self):
        rule, step = sample_rule_and_step()
        step[m.STEP.index("Template category")] = "PENDING: test_base"
        text = table(m.RULE, [rule]) + "\n\n" + table(m.STEP, [step])
        _, errors, pending = m.validate_tables(text, {"test_base"})
        self.assertEqual(errors, [])
        self.assertEqual(
            pending,
            [{"rule_id": "R01", "step": "1", "field": "Template category", "value": "PENDING: test_base"}],
        )
        self.assertTrue(m.validate_tables(text, {"other_base"})[1])

    def test_pending_disabled_and_missing(self):
        for field, value in [("Expiry seconds", "PENDING: verify"), ("Enabled", "false"), ("Timing", "")]:
            r, s = sample_rule_and_step()
            r[m.RULE.index(field)] = value
            _, errs, pend = m.validate_tables(table(m.RULE, [r]) + "\n\n" + table(m.STEP, [s]), {"test_base"})
            self.assertTrue(errs or pend)

    def test_reply_requires_real_prompt(self):
        r, s = sample_rule_and_step()
        s[m.STEP.index("Action")] = "Generate reply"
        s[m.STEP.index("Spoken language")] = "English"
        self.assertTrue(m.validate_tables(table(m.RULE, [r]) + "\n\n" + table(m.STEP, [s]), {"test_base"})[1])

    def test_inline_emotion_and_sim_newline_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            write_complete_package(
                p,
                prog_rows=[["1", "S01", "simulated_comment", "N/A", "—", "—", "—", "none", "N/A", "N/A", "N/A", "N/A", "legacy"]],
                sim_rows=[["S01", "sim_1_111", "Guest", "Bad\x07111text", "111", "R01 指定模板"]],
                script="Line one [happy]\n[Configuration | U01 end] END\n",
                emo_rows=[["1", "U01", "Line one [happy]", "happy"]],
            )
            res = m.check(p)
            self.assertEqual(res["status"], "REVIEW")
            self.assertTrue(any("inline emotion tag" in e for e in res["errors"]))
            self.assertTrue(any("control chars" in e for e in res["errors"]))

    def test_simulated_comment_order_first_preemption_and_userid_suffix(self):
        r1, s1 = sample_rule_and_step()  # Keywords: "111, hello"
        r2 = [
            "R02", "2", "聊天兜底", "true", "Comments", "hello, chat", "substring", "N/A", "普通聊天", "EMPTY",
            "After current speech", "Resume previous content", "Abort remaining steps", "1",
            "Per viewer", "EMPTY", "合成",
        ]
        s2 = [
            "R02", "1", "Generate reply", "0", "用英文口语简短回应。", "English", "N/A", "N/A",
            "Keep current template", "N/A", "N/A", "N/A", "合成",
        ]
        r3 = [
            "R03", "3", "纯LLM兜底", "true", "Comments", "EMPTY", "LLM", "N/A", "无关键词兜底", "EMPTY",
            "After current speech", "Resume previous content", "Abort remaining steps", "1",
            "Per viewer", "EMPTY", "合成",
        ]
        s3 = [
            "R03", "1", "Generate reply", "0", "用英文口语回复。", "English", "N/A", "N/A",
            "Keep current template", "N/A", "N/A", "N/A", "合成",
        ]
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            # Valid: "hello" hits R01 first (not R02), and "how is your night?" falls through to LLM -> R03
            write_complete_package(
                p,
                rules=[r1, r2, r3],
                steps=[s1, s2, s3],
                prog_rows=[
                    ["1", "U01", "live", "test_base", "1", "1", "2", "script", "GRACEFUL", "true", "N/A", "true", "video_ended"],
                    ["2", "S01", "simulated_comment", "N/A", "—", "—", "—", "none", "N/A", "N/A", "N/A", "N/A", "legacy"],
                    ["3", "S02", "simulated_comment", "N/A", "—", "—", "—", "none", "N/A", "N/A", "N/A", "N/A", "legacy"],
                ],
                sim_rows=[
                    ["S01", "sim_01_hello", "Guest1", "hello there!", "hello", "R01 指定模板"],
                    ["S02", "sim_02_LLM", "Guest2", "how is your night going?", "LLM", "R03 纯LLM兜底"],
                ],
            )
            ok_res = m.check(p)
            self.assertEqual(ok_res["status"], "OK", ok_res)

            # Invalid: claiming S01 hits R02 instead of R01, bad userId suffix, duplicate text & adjacent warning
            write_complete_package(
                p,
                rules=[r1, r2, r3],
                steps=[s1, s2, s3],
                prog_rows=[
                    ["1", "S01", "simulated_comment", "N/A", "—", "—", "—", "none", "N/A", "N/A", "N/A", "N/A", "legacy"],
                    ["2", "S02", "simulated_comment", "N/A", "—", "—", "—", "none", "N/A", "N/A", "N/A", "N/A", "legacy"],
                ],
                sim_rows=[
                    ["S01", "sim_bad", "Guest1", "hello there!", "hello", "R02 聊天兜底"],
                    ["S02", "sim_02_LLM", "Guest2", "Hello   there!", "LLM", "R03 纯LLM兜底"],
                ],
                script="Line one.\n[Configuration | U01 end] END\n",
                emo_rows=[["1", "U01", "Line one.", "happy"]],
            )
            bad_res = m.check(p)
            self.assertEqual(bad_res["status"], "REVIEW")
            errs = " | ".join(bad_res["errors"])
            self.assertIn("must end with '_hello'", errs)
            self.assertIn("preempted by earlier rule R01", errs)
            self.assertIn("duplicate simulated comment Text", errs)
            self.assertTrue(any("adjacent simulated_comment" in w for w in bad_res["warnings"]))

    def test_simulated_comment_underscore_separator_and_no_spaces_or_ampersand(self):
        r1, s1 = sample_rule_and_step()
        r1[m.RULE.index("Keywords")] = "midnight snack, quiet tea"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            write_complete_package(
                p,
                rules=[r1],
                steps=[s1],
                prog_rows=[
                    ["1", "U01", "live", "test_base", "1", "1", "2", "script", "GRACEFUL", "true", "N/A", "true", "video_ended"],
                    ["2", "S01", "simulated_comment", "N/A", "—", "—", "—", "none", "N/A", "N/A", "N/A", "N/A", "legacy"],
                ],
                sim_rows=[["S01", "sim_01_midnight_snack", "Guest1", "craving a midnight snack right now", "midnight snack", "R01 指定模板"]],
            )
            self.assertEqual(m.check(p)["status"], "OK")

            # Raw space or '&' inside userId must be rejected
            for bad_uid in ("sim_01_midnight snack", "sim_01&midnight_snack"):
                with self.subTest(bad_uid=bad_uid):
                    write_complete_package(
                        p,
                        rules=[r1],
                        steps=[s1],
                        prog_rows=[
                            ["1", "U01", "live", "test_base", "1", "1", "2", "script", "GRACEFUL", "false", "N/A", "true", "video_ended"],
                            ["2", "S01", "simulated_comment", "N/A", "—", "—", "—", "none", "N/A", "N/A", "N/A", "N/A", "legacy"],
                        ],
                        sim_rows=[["S01", bad_uid, "Guest1", "craving a midnight snack right now", "midnight snack", "R01 指定模板"]],
                    )
                    bad = m.check(p)
                    self.assertEqual(bad["status"], "REVIEW")
                    errs = " | ".join(bad["errors"])
                    self.assertIn("without whitespace or '&'", errs)
                    self.assertIn("must end with '_midnight_snack'", errs)

    def test_adjacent_simulated_comments_require_per_viewer_cooldown_scope(self):
        r1, s1 = sample_rule_and_step()  # Cooldown=1, Cooldown scope='Per session'
        r2 = list(r1)
        r2[m.RULE.index("Cooldown scope")] = "Per viewer"
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            prog = [
                ["1", "U01", "live", "test_base", "1", "1", "2", "script", "GRACEFUL", "true", "N/A", "true", "video_ended"],
                ["2", "S01", "simulated_comment", "N/A", "—", "—", "—", "none", "N/A", "N/A", "N/A", "N/A", "legacy"],
                ["3", "S02", "simulated_comment", "N/A", "—", "—", "—", "none", "N/A", "N/A", "N/A", "N/A", "legacy"],
            ]
            sims = [
                ["S01", "sim_01_hello", "Guest1", "hello pls", "hello", "R01 指定模板"],
                ["S02", "sim_02_111", "Guest2", "111 rn", "111", "R01 指定模板"],
            ]
            write_complete_package(p, rules=[r1], steps=[s1], prog_rows=prog, sim_rows=sims)
            bad = m.check(p)
            self.assertEqual(bad["status"], "REVIEW")
            self.assertTrue(any("Per session" in e and "Per viewer" in e for e in bad["errors"]), bad)

            write_complete_package(p, rules=[r2], steps=[s1], prog_rows=prog, sim_rows=sims)
            ok = m.check(p)
            self.assertEqual(ok["status"], "OK", ok)
            self.assertTrue(any("adjacent simulated_comment" in w for w in ok["warnings"]))


if __name__ == "__main__":
    unittest.main()
