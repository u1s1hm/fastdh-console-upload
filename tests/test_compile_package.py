from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec_c = importlib.util.spec_from_file_location("compile_package", ROOT / "scripts/compile_package.py")
c = importlib.util.module_from_spec(spec_c)
spec_c.loader.exec_module(c)

spec_b = importlib.util.spec_from_file_location("batch_config", ROOT / "scripts/batch_config.py")
b = importlib.util.module_from_spec(spec_b)
spec_b.loader.exec_module(b)


def table(header, rows):
    return "\n".join(
        ["| " + " | ".join(header) + " |", "| " + " | ".join(["---"] * len(header)) + " |"]
        + ["| " + " | ".join(row) + " |" for row in rows]
    )


def build_synthetic_v040_package(root):
    (root / "Soul.md").write_text("# Identity & Background\nSynthetic host.\n", encoding="utf-8")
    (root / "Agents.md").write_text("# Role & Responsibilities\nFollow Soul.\n", encoding="utf-8")
    (root / "Prologue.md").write_text("Welcome in, take a seat.\n", encoding="utf-8")
    (root / "LiveScript.md").write_text(
        "Tea is still warm on the desk.\n"
        "Drop quiz if you want the quick check.\n"
        "[Configuration | U01 end] Base: lip_01. Next: V01, clip_01. Do not read this line.\n"
        "Back from the clip—let us keep moving.\n"
        "[Configuration | U02 end] Base: lip_01. Next: END. Do not read this line.\n",
        encoding="utf-8",
    )
    (root / "video_template_1.md").write_text(
        "video_template_1\nvideo_template_category: lip_01\n\n## Introduction\nSeated host.\n", encoding="utf-8"
    )
    (root / "video_template_2.md").write_text(
        "video_template_2\nvideo_template_category: clip_01\n\n## Introduction\nShort motion.\n", encoding="utf-8"
    )
    (root / "video_template_3.md").write_text(
        "video_template_3\nvideo_template_category: demo_draw\n\n## Introduction\nCard draw pose.\n", encoding="utf-8"
    )
    (root / "multimedia_1.md").write_text(
        "multimedia_1\nmedia_key: media_song_01\n\n## Introduction\nAcoustic piece.\n", encoding="utf-8"
    )

    index_md = (
        "## Scenario Settings\n"
        + table(
            ["Field", "Value"],
            [
                ["Programme enabled", "true"],
                ["Programme loop", "2-4"],
                ["Live mode", "manual"],
                ["When content ends", "graceful"],
                ["Generated script language", "English"],
                ["Speech emotion enabled", "true"],
                ["Live line interval ms", "1200"],
                ["Resume after interruption s", "30"],
                ["Chunk mode", "medium"],
                ["Memory retrieval", "hybrid"],
                ["Memory limit", "6"],
                ["Knowledge retrieval", "hybrid"],
                ["Knowledge limit", "dynamic"],
            ],
        )
        + "\n\n## Programme Orchestration\n"
        + table(
            [
                "Order", "Unit", "Type", "Template category", "Spoken start", "Spoken end",
                "Note line", "Script source", "Switch mode", "Background loop",
                "Duration (s)", "Count interaction", "End condition",
            ],
            [
                ["1", "P01", "live", "lip_01", "—", "—", "—", "prologue", "GRACEFUL", "true", "N/A", "true", "video_ended"],
                ["2", "U01", "live", "lip_01", "1", "2", "3", "script", "GRACEFUL", "true", "N/A", "true", "video_ended"],
                ["3", "V01", "template_video", "clip_01", "—", "—", "—", "none", "GRACEFUL", "N/A", "N/A", "true", "video_ended"],
                ["4", "S01", "simulated_comment", "N/A", "—", "—", "—", "none", "N/A", "N/A", "N/A", "N/A", "legacy"],
                ["5", "U02", "live", "lip_01", "4", "4", "5", "script", "GRACEFUL", "true", "N/A", "true", "video_ended"],
            ],
        )
        + "\n\n## Simulated Comments\n"
        + table(
            ["Unit", "userId", "nickName", "Text", "Trigger keyword", "Expected rule"],
            [["S01", "sim_01_quiz", "小雨", "Can we try the quiz?", "quiz", "R01 三题趣测"]],
        )
        + "\n\n## Line Speech Emotions\n"
        + table(
            ["Line", "Unit", "Spoken text", "Emotion"],
            [
                ["1", "U01", "Tea is still warm on the desk.", "happy"],
                ["2", "U01", "Drop quiz if you want the quick check.", "natural"],
                ["4", "U02", "Back from the clip—let us keep moving.", "surprised"],
            ],
        )
    )
    (root / "LiveScript_Nonempty_Line_Index.md").write_text(index_md, encoding="utf-8")

    media_md = (
        "## Audience Comment Selection\n"
        + table(
            ["Field", "Value"],
            [
                ["Enabled", "false"],
                ["LLM enabled", "false"],
                ["Rejection keywords", "EMPTY"],
                ["Acceptance keywords", "EMPTY"],
                ["Rejection rules", "Exclude exact quiz and tarot triggers."],
                ["Acceptance rules", "EMPTY"],
                ["Capacity", "20"],
                ["Expiry seconds", "EMPTY"],
                ["Basis", "临时采用当前默认策略；待回归测试验证"],
            ],
        )
        + "\n\n## Interaction Rules\n"
        + table(
            [
                "Rule ID", "Order", "Chinese name", "Enabled", "Event", "Keywords",
                "Match semantics", "Property ID", "LLM condition", "Acknowledgement",
                "Timing", "Completion", "Failure", "Cooldown seconds", "Cooldown scope",
                "Expiry seconds", "Basis",
            ],
            [
                [
                    "R01", "1", "三题趣测", "true", "Comments", "quiz", "substring", "N/A",
                    "EMPTY", "Hold on, pulling up the quiz now!", "Immediately", "Resume previous content",
                    "Abort remaining steps", "1", "Per viewer", "EMPTY", "Synthetic quiz",
                ],
                [
                    "R02", "2", "塔罗初验", "true", "Comments", "tarot", "substring", "N/A",
                    "EMPTY", "Wait a second, let me draw one.", "Immediately", "Resume previous content",
                    "Abort remaining steps", "1", "Per viewer", "EMPTY", "Synthetic tarot",
                ],
            ],
        )
        + "\n\n## Interaction Steps\n"
        + table(
            [
                "Rule ID", "Step", "Action", "Wait seconds", "Text or prompt", "Spoken language",
                "Capability", "Parameters", "Template mode", "Template category",
                "Required switch", "Switch trigger", "Basis",
            ],
            [
                ["R01", "1", "Generate reply", "30", "Ask Q1 with A/B/C.", "English", "N/A", "N/A", "Keep current template", "N/A", "N/A", "N/A", "Q1"],
                ["R01", "2", "Generate reply", "0", "Tally Q1 and conclude.", "English", "N/A", "N/A", "Keep current template", "N/A", "N/A", "N/A", "Result"],
                ["R02", "1", "Switch template", "0", "N/A", "N/A", "N/A", "N/A", "Fixed category", "demo_draw", "true", "N/A", "Draw card pose"],
                ["R02", "2", "Generate reply", "30", "Ask viewer to pick 1-3 without claiming visible faces.", "English", "N/A", "N/A", "Keep current template", "N/A", "N/A", "N/A", "Pick"],
                ["R02", "3", "Generate reply", "0", "Interpret draw warmly in character.", "English", "N/A", "N/A", "Keep current template", "N/A", "N/A", "N/A", "Read"],
            ],
        )
    )
    (root / "Media_Resources_and_Pending_Checks.md").write_text(media_md, encoding="utf-8")


class CompilePackageTests(unittest.TestCase):
    def test_end_to_end_compile_prepare_compare_and_read_only(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            build_synthetic_v040_package(p)
            before = {f.name: f.read_bytes() for f in p.iterdir()}

            baseline_cfg = {
                "live_script_entries": [
                    {"id": "speech_keep_uuid_1", "text": "Tea is still warm on the desk.", "emotion": "natural"}
                ]
            }
            compiled = c.compile_package(
                p,
                scenario_id="scn_test123",
                collection_id="kb-test",
                domain="general",
                baseline_config=baseline_cfg,
            )
            self.assertEqual(compiled["status"], "OK")
            self.assertEqual(before, {f.name: f.read_bytes() for f in p.iterdir()})

            cfg = compiled["config_changes"]
            self.assertIs(cfg["live_audience_only"], True)
            # Dynamic knowledge_limit = 3 video_template + 1 multimedia = 4
            self.assertEqual(cfg["context_routing"]["knowledge"], "hybrid")
            self.assertEqual(cfg["context_routing"]["knowledge_limit"], 4)
            self.assertEqual(cfg["context_routing"]["memory"], "hybrid")
            self.assertEqual(cfg["context_routing"]["memory_limit"], 6)
            self.assertTrue(cfg["speech_emotion_enabled"])
            self.assertNotIn("speech_language", cfg)
            self.assertTrue(compiled["audience_regression_reminder"])

            # Speech entry ID reuse & emotion assignment
            entries = cfg["live_script_entries"]
            self.assertEqual(len(entries), 5)
            self.assertEqual(entries[0]["id"], "speech_keep_uuid_1")
            self.assertEqual(entries[0]["emotion"], "happy")
            self.assertEqual(entries[2]["emotion"], "natural")  # config note line
            self.assertEqual(entries[3]["emotion"], "surprised")

            # Programme v2, loop 2-4 -> [1, 4), source_hash, simulated_comment, background_loop=True
            prog = cfg["live_programme"]
            self.assertEqual(prog["schema_version"], "2")
            self.assertEqual((prog["loop_start"], prog["loop_end"]), (1, 4))
            expected_script_hash = hashlib.sha256(
                "\n".join(ln.strip() for ln in cfg["live_script_md"].splitlines() if ln.strip()).encode("utf-8")
            ).hexdigest()
            self.assertEqual(prog["elements"][1]["source_hash"], expected_script_hash)
            self.assertEqual(prog["elements"][1]["end_condition"], "video_ended")
            self.assertEqual(prog["elements"][1]["template_switch_mode"], "GRACEFUL")
            self.assertIs(prog["elements"][1]["background_loop"], True)
            sim_el = prog["elements"][3]
            self.assertEqual(sim_el["type"], "simulated_comment")
            self.assertEqual(sim_el["userId"], "sim_01_quiz")
            self.assertNotIn("nickName", sim_el)
            self.assertEqual(json.loads(sim_el["userInfo"]), {"nickname": "小雨", "imgurl": ""})

            # Quiz & Tarot workflows
            wfs = cfg["interaction_workflows"]
            self.assertEqual(len(wfs), 2)
            self.assertEqual([s["audience_wait_seconds"] for s in wfs[0]["steps"]], [30, 0])
            self.assertEqual(wfs[1]["steps"][0]["type"], "template")
            self.assertEqual(wfs[1]["steps"][0]["category"], "demo_draw")
            self.assertEqual([s["audience_wait_seconds"] for s in wfs[1]["steps"]], [0, 30, 0])

            # Round-trip through batch_config.prepare & compare with server readback normalization
            target = {"agent_id": "agt_test", "scenario_id": "scn_test123"}
            base_snap = {"target": target, "revision": "rev_1", "config": {"extra_unknown": 42}}
            prep = b.prepare({
                "target": target,
                "baseline": base_snap,
                "current": deepcopy(base_snap),
                "changes": cfg,
                "replace_arrays": compiled["replace_arrays"],
                "checks": compiled["checks"],
            })
            self.assertEqual(prep["status"], "OK", prep)

            server_readback = deepcopy(prep["config"])
            server_sim = server_readback["live_programme"]["elements"][3]
            server_sim["user_id"] = server_sim.pop("userId")
            server_sim["user_info"] = server_sim.pop("userInfo")
            for wf in server_readback["interaction_workflows"]:
                wf["revision"] = "server_hash_123"
                wf["schema_version"] = "1"
            cmp_res = b.compare({"target": target, "config": prep["config"]}, {"target": target, "config": server_readback})
            self.assertEqual(cmp_res["status"], "OK", cmp_res)

    def test_dynamic_knowledge_limit_clamping_and_zero_fallback(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            build_synthetic_v040_package(p)
            zero = c.compile_package(p, scenario_id="scn_1", uploaded_md_count=0)
            self.assertEqual(zero["config_changes"]["context_routing"]["knowledge"], "disabled")
            capped = c.compile_package(p, scenario_id="scn_1", uploaded_md_count=80)
            self.assertEqual(capped["config_changes"]["context_routing"]["knowledge"], "hybrid")
            self.assertEqual(capped["config_changes"]["context_routing"]["knowledge_limit"], 50)

    def test_cli_outputs_valid_json(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            build_synthetic_v040_package(p)
            proc = subprocess.run(
                [sys.executable, str(ROOT / "scripts/compile_package.py"), str(p), "--scenario-id", "scn_cli"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stderr)
            out = json.loads(proc.stdout)
            self.assertEqual(out["status"], "OK")

    def test_omits_speech_language_by_default(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            build_synthetic_v040_package(p)
            idx_path = p / "LiveScript_Nonempty_Line_Index.md"
            lines = [
                ln for ln in idx_path.read_text(encoding="utf-8").splitlines()
                if not ln.startswith("| Speech language mode ")
                and not ln.startswith("| Allowed speech languages ")
                and not ln.startswith("| Allowed proper names ")
            ]
            idx_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
            compiled = c.compile_package(p, scenario_id="scn_omit_lang")
            self.assertEqual(compiled["status"], "OK")
            self.assertNotIn("speech_language", compiled["config_changes"])
            self.assertFalse(any(r.startswith("/speech_language") for r in compiled["replace_arrays"]))

    def test_workflow_ids_scoped_by_scenario_and_preserved_with_baseline(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            build_synthetic_v040_package(p)
            a = c.compile_package(p, scenario_id="scn_alpha")
            b_comp = c.compile_package(p, scenario_id="scn_beta")
            ids_a = [w["id"] for w in a["config_changes"]["interaction_workflows"]]
            ids_b = [w["id"] for w in b_comp["config_changes"]["interaction_workflows"]]
            self.assertNotEqual(ids_a, ids_b)

            # Preserves legacy/existing workflow IDs by name when baseline is supplied
            legacy_base = {"interaction_workflows": [{"id": "iwf_legacy_01", "name": w["name"]} for w in a["config_changes"]["interaction_workflows"][:1]]}
            rebased = c.compile_package(p, scenario_id="scn_beta", baseline_config=legacy_base)
            self.assertEqual(rebased["config_changes"]["interaction_workflows"][0]["id"], "iwf_legacy_01")

    def test_background_loop_defaults_false_on_live_when_unspecified(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            build_synthetic_v040_package(p)
            idx_path = p / "LiveScript_Nonempty_Line_Index.md"
            idx_text = idx_path.read_text(encoding="utf-8").replace("| GRACEFUL | true | N/A |", "| GRACEFUL | N/A | N/A |")
            idx_path.write_text(idx_text, encoding="utf-8")
            compiled = c.compile_package(p, scenario_id="scn_bg_default")
            els = compiled["config_changes"]["live_programme"]["elements"]
            self.assertIs(els[1]["background_loop"], False)
            self.assertIsNone(els[2]["background_loop"])
            self.assertIsNone(els[3]["background_loop"])


if __name__ == "__main__":
    unittest.main()

