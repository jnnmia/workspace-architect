#!/usr/bin/env python3
"""Unit test suite for Workspace Architect scaffolder and audit CLI."""

from __future__ import annotations

import contextlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

SKILL_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SKILL_ROOT / "scripts"))
import scaffold_workspace


class QuietResult:
    """Capture stdout/stderr while invoking scaffold_workspace.main."""

    @staticmethod
    def run(func, argv):
        out = io.StringIO()
        err = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = func(argv)
        return code, out.getvalue(), err.getvalue()


class IsolatedEnvTestCase(unittest.TestCase):
    """Base test case isolating temp dir, environment variables, and /proc inspection."""

    def setUp(self):
        self.test_dir = Path(tempfile.mkdtemp(prefix="ws_arch_test_"))
        self.chmod_restore = []
        env_patcher = mock.patch.dict(os.environ, {}, clear=True)
        proc_patcher = mock.patch.object(
            scaffold_workspace, "_detect_ancestor_process_names", return_value=[]
        )
        env_patcher.start()
        proc_patcher.start()
        self.addCleanup(env_patcher.stop)
        self.addCleanup(proc_patcher.stop)

    def tearDown(self):
        for path, mode in reversed(self.chmod_restore):
            try:
                os.chmod(path, mode)
            except OSError:
                pass
        shutil.rmtree(self.test_dir, ignore_errors=True)

    def _symlink(self, link_path: Path, target, target_is_directory: bool = False):
        try:
            os.symlink(target, link_path, target_is_directory=target_is_directory)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Symlinks unavailable in test environment: {exc}")


class TestInitAndStages(IsolatedEnvTestCase):
    """Verify workspace init presets, custom stages, i18n, idempotency, and add-stage."""

    def test_init_supports_all_presets(self):
        for preset, expected_stages in scaffold_workspace.PRESET_STAGES.items():
            with self.subTest(preset=preset):
                ws = self.test_dir / f"ws_{preset}"
                code, _out, err = QuietResult.run(
                    scaffold_workspace.main,
                    [
                        "init",
                        "--dir", str(ws),
                        "--name", f"demo-{preset}",
                        "--goal", f"Goal for {preset}",
                        "--preset", preset,
                    ],
                )
                self.assertEqual(code, 0, err)
                self.assertTrue((ws / "CONTEXT.md").is_file())
                self.assertTrue((ws / "STATUS.md").is_file())
                self.assertTrue((ws / "_workspace" / "brief.md").is_file())
                self.assertTrue((ws / "_workspace" / "style-guide.md").is_file())
                self.assertTrue((ws / "materials" / ".gitkeep").is_file())
                self.assertTrue((ws / "archive" / ".gitkeep").is_file())

                l0 = (ws / "CONTEXT.md").read_text(encoding="utf-8")
                self.assertIn(f"demo-{preset}", l0)
                self.assertNotIn("[STAGE_TABLE_ROWS]", l0)
                for stage_slug, *_rest in expected_stages:
                    self.assertTrue((ws / "stages" / stage_slug / "CONTEXT.md").is_file())
                    self.assertTrue((ws / "stages" / stage_slug / "outputs" / ".gitkeep").is_file())
                    self.assertIn(f"stages/{stage_slug}/CONTEXT.md", l0)

    def test_init_custom_stages_english_and_output_encoding(self):
        code, _out, err = QuietResult.run(
            scaffold_workspace.main,
            [
                "init",
                "--dir", str(self.test_dir),
                "--name", "custom-en",
                "--goal", "Publish quarterly whitepaper",
                "--stages", "collect,02-synthesize,review",
                "--lang", "en",
            ],
        )
        self.assertEqual(code, 0, err)
        self.assertTrue((self.test_dir / "stages" / "01-collect" / "CONTEXT.md").is_file())
        self.assertTrue((self.test_dir / "stages" / "02-synthesize" / "CONTEXT.md").is_file())
        self.assertTrue((self.test_dir / "stages" / "03-review" / "CONTEXT.md").is_file())

        l0_bytes = (self.test_dir / "CONTEXT.md").read_bytes()
        self.assertFalse(l0_bytes.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn(b"\r", l0_bytes)
        stage_text = (self.test_dir / "stages" / "01-collect" / "CONTEXT.md").read_text(encoding="utf-8")
        self.assertIn("Stage 01", stage_text)
        self.assertIn("## Inputs", stage_text)
        self.assertIn("## Quality Gate", stage_text)

    def test_init_idempotency_and_force_and_invalid_stages(self):
        QuietResult.run(
            scaffold_workspace.main, ["init", "--dir", str(self.test_dir), "--name", "idem"]
        )
        custom_l0 = "# Custom L0\nKeep me intact.\n"
        (self.test_dir / "CONTEXT.md").write_text(custom_l0, encoding="utf-8")

        c2, _o2, _e2 = QuietResult.run(
            scaffold_workspace.main, ["init", "--dir", str(self.test_dir), "--name", "idem"]
        )
        self.assertEqual(c2, 0)
        self.assertEqual((self.test_dir / "CONTEXT.md").read_text(encoding="utf-8"), custom_l0)

        c3, _o3, _e3 = QuietResult.run(
            scaffold_workspace.main,
            ["init", "--dir", str(self.test_dir), "--name", "idem", "--force"],
        )
        self.assertEqual(c3, 0)
        self.assertIn("# CONTEXT.md — idem", (self.test_dir / "CONTEXT.md").read_text(encoding="utf-8"))

        for bad_stages in ("../escape", "bad/slash", "01-a,01-a"):
            c_bad, _ob, eb = QuietResult.run(
                scaffold_workspace.main,
                ["init", "--dir", str(self.test_dir / "bad_ws"), "--stages", bad_stages],
            )
            self.assertEqual(c_bad, 1, eb)

    def test_add_stage_auto_numbering_table_sync_and_idempotency(self):
        QuietResult.run(
            scaffold_workspace.main,
            ["init", "--dir", str(self.test_dir), "--name", "staged", "--preset", "research"],
        )
        # Add user prose outside markers in CONTEXT.md to verify preservation
        ctx_path = self.test_dir / "CONTEXT.md"
        ctx_path.write_text(ctx_path.read_text(encoding="utf-8") + "\n## User Notes\nPreserve this footer.\n", encoding="utf-8")

        c1, _o1, e1 = QuietResult.run(
            scaffold_workspace.main,
            [
                "add-stage",
                "--dir", str(self.test_dir),
                "--name", "fact-check",
                "--title", "Fact Check",
                "--goal", "Cross-verify external figures",
            ],
        )
        self.assertEqual(c1, 0, e1)
        self.assertTrue((self.test_dir / "stages" / "05-fact-check" / "CONTEXT.md").is_file())
        self.assertTrue((self.test_dir / "stages" / "05-fact-check" / "outputs" / ".gitkeep").is_file())

        updated_l0 = ctx_path.read_text(encoding="utf-8")
        self.assertIn("stages/05-fact-check/CONTEXT.md", updated_l0)
        self.assertIn("## User Notes\nPreserve this footer.", updated_l0)

        # Idempotent re-run must not duplicate row in CONTEXT.md
        c2, _o2, _e2 = QuietResult.run(
            scaffold_workspace.main,
            ["add-stage", "--dir", str(self.test_dir), "--name", "05-fact-check"],
        )
        self.assertEqual(c2, 0)
        self.assertEqual(
            ctx_path.read_text(encoding="utf-8").count("stages/05-fact-check/CONTEXT.md"),
            1,
        )

        # Corrupted STAGES markers warn without destroying user notes
        ctx_path.write_text("# Broken\n<!-- STAGES START -->\nno end\nKeep text\n", encoding="utf-8")
        c3, _o3, e3 = QuietResult.run(
            scaffold_workspace.main,
            ["add-stage", "--dir", str(self.test_dir), "--name", "final-polish"],
        )
        self.assertEqual(c3, 0)
        self.assertIn("[WARN]", e3)
        self.assertIn("Keep text", ctx_path.read_text(encoding="utf-8"))


class TestDetectAndInventory(IsolatedEnvTestCase):
    """Verify read-only active tool detection and workspace inventory classification."""

    def test_active_indicator_tables_match_tool_target_map(self):
        for tool in scaffold_workspace.ACTIVE_AGENT_INDICATORS:
            self.assertIn(tool, scaffold_workspace.TOOL_TARGET_MAP)
        for tool in scaffold_workspace.ACTIVE_AGENT_PROCESS_PATTERNS:
            self.assertIn(tool, scaffold_workspace.TOOL_TARGET_MAP)

    def test_detect_active_agents_env_boundary_and_disk_file_only_signatures(self):
        self.assertEqual(
            scaffold_workspace.detect_active_agents(
                env={
                    "CURSOR_THEME": "Adwaita",
                    "VSCODE_GIT_ASKPASS_MAIN": "/Users/traeger/.vscode/askpass.sh",
                }
            ),
            [],
        )
        hits = dict(
            scaffold_workspace.detect_active_agents(
                env={
                    "CLAUDE_CODE": "1",
                    "VSCODE_GIT_ASKPASS_MAIN": "/Applications/Cursor.app/Contents/askpass.sh",
                }
            )
        )
        self.assertIn("claude", hits)
        self.assertIn("cursor", hits)

        # Directory named AGENTS.md or CLAUDE.md must not count as file-only signature
        (self.test_dir / "AGENTS.md").mkdir()
        (self.test_dir / "CLAUDE.md").mkdir()
        self.assertEqual(scaffold_workspace.detect_tool_signatures(self.test_dir), {})

        # Real empty dir detect -> exit 0 with notice; --fail-if-empty -> exit 1; --active-only
        empty = self.test_dir / "empty"
        empty.mkdir()
        c0, out0, err0 = QuietResult.run(scaffold_workspace.main, ["detect", "--dir", str(empty)])
        self.assertEqual(c0, 0)
        self.assertIn("[NOTICE]", err0)
        self.assertIn("[no trace]", out0)

        c1, _o1, _e1 = QuietResult.run(
            scaffold_workspace.main, ["detect", "--dir", str(empty), "--fail-if-empty"]
        )
        self.assertEqual(c1, 1)

        with mock.patch.dict(os.environ, {"CLAUDE_CODE": "1"}, clear=True):
            ca, outa, _ea = QuietResult.run(
                scaffold_workspace.main, ["detect", "--dir", str(empty), "--active-only"]
            )
            self.assertEqual(ca, 0)
            self.assertEqual(outa.strip(), "claude")

    def test_inventory_modes_and_truncation_and_readonly(self):
        # 1. Greenfield empty dir
        green = self.test_dir / "green"
        green.mkdir()
        cg, outg, _ = QuietResult.run(
            scaffold_workspace.main, ["inventory", "--dir", str(green), "--json"]
        )
        self.assertEqual(cg, 0)
        self.assertEqual(json.loads(outg)["recommended_mode"], "greenfield")

        # 2. One-shot (<=2 docs, no stages)
        oneshot = self.test_dir / "oneshot"
        oneshot.mkdir()
        (oneshot / "notes.md").write_text("# Quick summary\n", encoding="utf-8")
        co, outo, _ = QuietResult.run(
            scaffold_workspace.main, ["inventory", "--dir", str(oneshot), "--json"]
        )
        self.assertEqual(co, 0)
        self.assertEqual(json.loads(outo)["recommended_mode"], "one-shot")

        # 3. Engineering redirect (code manifest + >=3 code files)
        eng = self.test_dir / "eng"
        eng.mkdir()
        (eng / "pyproject.toml").write_text("[project]\nname='x'\n", encoding="utf-8")
        for i in range(3):
            (eng / f"mod_{i}.py").write_text("x = 1\n", encoding="utf-8")
        ce, oute, _ = QuietResult.run(
            scaffold_workspace.main, ["inventory", "--dir", str(eng), "--json"]
        )
        self.assertEqual(ce, 0)
        self.assertEqual(json.loads(oute)["recommended_mode"], "engineering-redirect")

        # 4. Managed workspace -> brownfield even if scripts exist
        ws = self.test_dir / "ws"
        QuietResult.run(scaffold_workspace.main, ["init", "--dir", str(ws), "--name", "brown"])
        QuietResult.run(scaffold_workspace.main, ["link", "--dir", str(ws), "--tools", "agents,claude"])
        (ws / "GEMINI.md").write_text("<!-- WORKSPACE CONTEXT START -->\nhalf\n", encoding="utf-8")
        snapshot = sorted(p.relative_to(ws).as_posix() for p in ws.rglob("*"))
        cw, outw, errw = QuietResult.run(
            scaffold_workspace.main, ["inventory", "--dir", str(ws), "--json"]
        )
        self.assertEqual(cw, 0, errw)
        data = json.loads(outw)
        self.assertEqual(data["recommended_mode"], "brownfield")
        tool_status = {entry["path"]: entry["status"] for entry in data["tool_files"]}
        self.assertEqual(tool_status["AGENTS.md"], "managed")
        self.assertEqual(tool_status["CLAUDE.md"], "managed")
        self.assertEqual(tool_status["GEMINI.md"], "corrupted-markers")
        self.assertEqual(snapshot, sorted(p.relative_to(ws).as_posix() for p in ws.rglob("*")))

        # 5. Walk truncation (>5000 files) forces brownfield and warns on stderr
        big = self.test_dir / "big"
        big.mkdir()
        fake_walk = [(str(big), [], [f"doc_{i}.txt" for i in range(5005)])]
        with mock.patch.object(os, "walk", return_value=fake_walk):
            cb, outb, errb = QuietResult.run(
                scaffold_workspace.main, ["inventory", "--dir", str(big), "--json"]
            )
        self.assertEqual(cb, 0)
        self.assertIn("[WARN]", errb)
        parsed = json.loads(outb)
        self.assertTrue(parsed["walk_truncated"])
        self.assertEqual(parsed["recommended_mode"], "brownfield")


class TestLinkAndUnlink(IsolatedEnvTestCase):
    """Verify consent-gated tool pointer linking, dry-run parity, and safe unlinking."""

    def test_tools_flag_required(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit) as ctx:
                scaffold_workspace.main(["link", "--dir", str(self.test_dir)])
            self.assertEqual(ctx.exception.code, 2)

    def test_link_preserves_custom_content_dry_run_parity_and_unlink(self):
        QuietResult.run(
            scaffold_workspace.main,
            ["init", "--dir", str(self.test_dir), "--name", "link-demo", "--lang", "en"],
        )
        claude_path = self.test_dir / "CLAUDE.md"
        claude_path.write_text("# Personal Notes\n- Always cite sources.\n", encoding="utf-8")

        # Strict abort if CONTEXT.md missing
        missing_ctx_dir = self.test_dir / "no_ctx"
        missing_ctx_dir.mkdir()
        c_abort, _oa, ea = QuietResult.run(
            scaffold_workspace.main,
            ["link", "--dir", str(missing_ctx_dir), "--tools", "claude", "--strict"],
        )
        self.assertEqual(c_abort, 1)
        self.assertIn("linking aborted", ea.lower())
        self.assertFalse((missing_ctx_dir / "CLAUDE.md").exists())

        # Dry-run writes nothing, then real link produces exact planned size
        c_dry, out_dry, _ = QuietResult.run(
            scaffold_workspace.main,
            ["link", "--dir", str(self.test_dir), "--tools", "agents,claude,cursor", "--strict", "--dry-run"],
        )
        self.assertEqual(c_dry, 0)
        self.assertIn("[DRY-RUN]", out_dry)
        self.assertFalse((self.test_dir / "AGENTS.md").exists())
        self.assertFalse((self.test_dir / ".cursor" / "rules" / "workspace-context.mdc").exists())

        c_real, _or, er = QuietResult.run(
            scaffold_workspace.main,
            ["link", "--dir", str(self.test_dir), "--tools", "agents,claude,cursor", "--strict"],
        )
        self.assertEqual(c_real, 0, er)

        claude_after = claude_path.read_text(encoding="utf-8")
        self.assertTrue(claude_after.startswith("# Personal Notes"))
        self.assertIn("@CONTEXT.md", claude_after)
        self.assertIn("alwaysApply: true", (self.test_dir / ".cursor" / "rules" / "workspace-context.mdc").read_text(encoding="utf-8"))

        # Unknown tool fails exit 1
        c_unk, _ou, eu = QuietResult.run(
            scaffold_workspace.main,
            ["link", "--dir", str(self.test_dir), "--tools", "bogus"],
        )
        self.assertEqual(c_unk, 1)
        self.assertIn("Unknown tool key", eu)

        # Unlink keeps CLAUDE.md custom notes and deletes pure AGENTS.md and cursor file/dirs
        c_un, _oun, eun = QuietResult.run(
            scaffold_workspace.main,
            ["unlink", "--dir", str(self.test_dir), "--tools", "agents,claude,cursor"],
        )
        self.assertEqual(c_un, 0, eun)
        self.assertEqual(claude_path.read_text(encoding="utf-8").strip(), "# Personal Notes\n- Always cite sources.")
        self.assertFalse((self.test_dir / "AGENTS.md").exists())
        self.assertFalse((self.test_dir / ".cursor").exists())
        self.assertTrue(self.test_dir.is_dir())


class TestAuditCommand(IsolatedEnvTestCase):
    """Verify CommonMark link audit, stage gate verification, placeholder checks, and budgets."""

    def test_audit_passes_valid_workspace_and_ignores_code_and_comments(self):
        QuietResult.run(
            scaffold_workspace.main,
            ["init", "--dir", str(self.test_dir), "--name", "audit-ok", "--lang", "en"],
        )
        QuietResult.run(
            scaffold_workspace.main,
            ["link", "--dir", str(self.test_dir), "--tools", "agents,claude,gemini", "--strict"],
        )
        docs = self.test_dir / "materials"
        (docs / "guide(v1).md").write_text("# v1\n", encoding="utf-8")
        (docs / "my notes.md").write_text("# spaces\n", encoding="utf-8")

        with (self.test_dir / "CLAUDE.md").open("a", encoding="utf-8") as fh:
            fh.write(
                "\n"
                "[parens](materials/guide(v1).md)\n"
                "[spaces](<materials/my notes.md> 'title')\n"
                "Inline `[fake](missing.md)` ignored.\n"
                "<!-- [commented](missing.md) ignored -->\n"
                "```[inline-triple](missing.md)``` ignored.\n"
            )

        code, out, err = QuietResult.run(
            scaffold_workspace.main, ["audit", "--dir", str(self.test_dir), "--strict"]
        )
        self.assertEqual(code, 0, out + err)

    def test_audit_catches_links_stage_gates_placeholders_pointer_drift_and_budgets(self):
        QuietResult.run(
            scaffold_workspace.main,
            ["init", "--dir", str(self.test_dir), "--name", "audit-fail", "--lang", "en"],
        )
        QuietResult.run(
            scaffold_workspace.main,
            ["link", "--dir", str(self.test_dir), "--tools", "agents,claude", "--strict"],
        )

        # 1. Broken badge link, @MISSING.MD, and real broken link after triple backticks
        (self.test_dir / "CLAUDE.md").write_text(
            "```[span](ignored.md)```\n"
            "[![badge](https://example.com/b.svg)](materials/missing_badge.md)\n"
            "@MISSING.MD\n"
            "@../escape.md\n",
            encoding="utf-8",
        )
        c1, out1, _ = QuietResult.run(
            scaffold_workspace.main, ["audit", "--dir", str(self.test_dir)]
        )
        self.assertEqual(c1, 1)
        self.assertIn("missing_badge.md", out1)
        self.assertIn("MISSING.MD", out1)
        self.assertIn("escapes workspace root", out1)

        # Restore clean CLAUDE.md pointer, then drift AGENTS.md pointer block
        QuietResult.run(
            scaffold_workspace.main,
            ["link", "--dir", str(self.test_dir), "--tools", "claude", "--strict"],
        )
        agents_text = (self.test_dir / "AGENTS.md").read_text(encoding="utf-8")
        (self.test_dir / "AGENTS.md").write_text(
            agents_text.replace("STATUS.md", "CONTEXT.md"), encoding="utf-8"
        )
        c_drift, out_drift, _ = QuietResult.run(
            scaffold_workspace.main, ["audit", "--dir", str(self.test_dir), "--tools", "agents"]
        )
        self.assertEqual(c_drift, 1)
        self.assertIn("out of sync", out_drift)

        # Restore AGENTS.md, test empty --tools and missing requested tool under --strict
        QuietResult.run(
            scaffold_workspace.main,
            ["link", "--dir", str(self.test_dir), "--tools", "agents", "--strict"],
        )
        for empty_tools in ("", "   "):
            c_emp, out_emp, _ = QuietResult.run(
                scaffold_workspace.main, ["audit", "--dir", str(self.test_dir), "--tools", empty_tools]
            )
            self.assertEqual(c_emp, 1)
            self.assertIn("No tool targets specified", out_emp)

        c_miss_tool, _, err_mt = QuietResult.run(
            scaffold_workspace.main, ["audit", "--dir", str(self.test_dir), "--tools", "gemini", "--strict"]
        )
        self.assertEqual(c_miss_tool, 1)
        self.assertIn("does not exist", err_mt)

        # Missing required stage section and orphan stage dir
        stage1_ctx = self.test_dir / "stages" / "01-intake" / "CONTEXT.md"
        stage1_ctx.write_text("# Stage 01\nOnly prose, missing required sections.\n", encoding="utf-8")
        orphan = self.test_dir / "stages" / "99-orphan"
        orphan.mkdir()
        (orphan / "CONTEXT.md").write_text("## Inputs\n## Outputs\n## Quality Gate\n", encoding="utf-8")
        c_gate, out_gate, err_gate = QuietResult.run(
            scaffold_workspace.main, ["audit", "--dir", str(self.test_dir), "--strict"]
        )
        self.assertEqual(c_gate, 1)
        self.assertIn("missing required stage section", out_gate)
        self.assertIn("99-orphan", err_gate)

        # Unresolved placeholder warning vs normal [TODO]
        shutil.rmtree(orphan)
        QuietResult.run(
            scaffold_workspace.main,
            ["init", "--dir", str(self.test_dir), "--name", "audit-fail", "--lang", "en", "--force"],
        )
        with (self.test_dir / "STATUS.md").open("a", encoding="utf-8") as fh:
            fh.write("\n[TODO] ordinary note\n[UNFILLED_SLOT_VALUE]\n")
        c_ph, _op, err_ph = QuietResult.run(
            scaffold_workspace.main, ["audit", "--dir", str(self.test_dir), "--strict"]
        )
        self.assertEqual(c_ph, 1)
        self.assertIn("UNFILLED_SLOT_VALUE", err_ph)
        self.assertNotIn("[TODO]", err_ph)

        # Budget thresholds
        c_tok, _ot, err_tok = QuietResult.run(
            scaffold_workspace.main, ["audit", "--dir", str(self.test_dir), "--max-tokens", "5", "--strict"]
        )
        self.assertEqual(c_tok, 1)
        self.assertIn("budget", err_tok)


class TestSecurityAndHardening(IsolatedEnvTestCase):
    """Verify symlink escapes/loops, I/O exit codes, marker repair, and numeric checks."""

    def test_symlink_escapes_and_loops_blocked_across_commands(self):
        outside = Path(tempfile.mkdtemp(prefix="ws_arch_outside_"))
        self.addCleanup(shutil.rmtree, outside, True)
        outside_md = outside / "secret.md"
        outside_md.write_text("# Outside\n<!-- WORKSPACE CONTEXT START -->\nx\n<!-- WORKSPACE CONTEXT END -->\n", encoding="utf-8")

        # Escaping _workspace symlink in init
        ws_esc = self.test_dir / "ws_esc"
        ws_esc.mkdir()
        self._symlink(ws_esc / "_workspace", outside, target_is_directory=True)
        ci, _oi, ei = QuietResult.run(
            scaffold_workspace.main, ["init", "--dir", str(ws_esc), "--name", "esc"]
        )
        self.assertEqual(ci, 2)
        self.assertFalse((outside / "brief.md").exists())
        self.assertIn("outside", ei)

        # Escaping broken symlink in link & audit, and existing escaping symlink in unlink/inventory
        ws = self.test_dir / "ws"
        QuietResult.run(scaffold_workspace.main, ["init", "--dir", str(ws), "--name", "ok"])
        self._symlink(ws / "GEMINI.md", "../outside_leak.txt")
        self.assertEqual(
            QuietResult.run(scaffold_workspace.main, ["link", "--dir", str(ws), "--tools", "gemini"])[0],
            2,
        )
        self.assertFalse((self.test_dir / "outside_leak.txt").exists())
        self.assertEqual(
            QuietResult.run(scaffold_workspace.main, ["audit", "--dir", str(ws)])[0],
            2,
        )
        (ws / "GEMINI.md").unlink()
        self._symlink(ws / "CLAUDE.md", outside_md)
        self.assertEqual(
            QuietResult.run(scaffold_workspace.main, ["unlink", "--dir", str(ws), "--tools", "claude"])[0],
            2,
        )
        self.assertEqual(
            QuietResult.run(scaffold_workspace.main, ["inventory", "--dir", str(ws)])[0],
            2,
        )
        self.assertIn("# Outside", outside_md.read_text(encoding="utf-8"))

        # Symlink loop inside links & target paths handled without RuntimeError
        (ws / "CLAUDE.md").unlink()
        self._symlink(ws / "loop_a.md", "loop_b.md")
        self._symlink(ws / "loop_b.md", "loop_a.md")
        (ws / "CLAUDE.md").write_text("[loop](loop_a.md)\n", encoding="utf-8")
        c_loop_audit, out_la, _ = QuietResult.run(
            scaffold_workspace.main, ["audit", "--dir", str(ws)]
        )
        self.assertEqual(c_loop_audit, 1)
        self.assertIn("cannot resolve link", out_la)

        self._symlink(ws / "GEMINI.md", "loop_a.md")
        self.assertEqual(
            QuietResult.run(scaffold_workspace.main, ["link", "--dir", str(ws), "--tools", "gemini"])[0],
            2,
        )

    def test_internal_cursor_rules_symlink_pointer_round_trip(self):
        QuietResult.run(
            scaffold_workspace.main,
            ["init", "--dir", str(self.test_dir), "--lang", "en", "--name", "cur-sym"],
        )
        (self.test_dir / "cur").mkdir()
        (self.test_dir / ".cursor").mkdir()
        self._symlink(self.test_dir / ".cursor" / "rules", self.test_dir / "cur", target_is_directory=True)

        cl, _ol, el = QuietResult.run(
            scaffold_workspace.main,
            ["link", "--dir", str(self.test_dir), "--tools", "agents,cursor", "--strict"],
        )
        self.assertEqual(cl, 0, el)
        mdc = (self.test_dir / "cur" / "workspace-context.mdc").read_text(encoding="utf-8")
        self.assertIn("[CONTEXT.md](../CONTEXT.md)", mdc)
        self.assertNotIn("../../CONTEXT.md", mdc)

        ca, oa, ea = QuietResult.run(
            scaffold_workspace.main, ["audit", "--dir", str(self.test_dir), "--strict"]
        )
        self.assertEqual(ca, 0, oa + ea)

    def test_io_errors_dir_collisions_marker_repair_and_negative_ints(self):
        regular = self.test_dir / "file.txt"
        regular.write_text("hi\n", encoding="utf-8")
        missing = self.test_dir / "nope"
        for argv in (
            ["init", "--dir", str(regular)],
            ["add-stage", "--dir", str(regular), "--name", "s1"],
            ["inventory", "--dir", str(regular)],
            ["detect", "--dir", str(regular)],
            ["link", "--dir", str(regular), "--tools", "claude"],
            ["unlink", "--dir", str(regular), "--tools", "claude"],
            ["audit", "--dir", str(regular)],
            ["add-stage", "--dir", str(missing), "--name", "s1"],
            ["link", "--dir", str(missing), "--tools", "claude"],
            ["audit", "--dir", str(missing)],
        ):
            with self.subTest(argv=argv):
                self.assertEqual(QuietResult.run(scaffold_workspace.main, argv)[0], 2)

        # Non-UTF-8 CONTEXT.md -> exit 2
        QuietResult.run(scaffold_workspace.main, ["init", "--dir", str(self.test_dir), "--name", "enc"])
        (self.test_dir / "CONTEXT.md").write_bytes("非UTF8".encode("gbk"))
        self.assertEqual(
            QuietResult.run(scaffold_workspace.main, ["audit", "--dir", str(self.test_dir)])[0],
            2,
        )

        # Restore valid CONTEXT.md and test directory collision + marker repair
        QuietResult.run(
            scaffold_workspace.main,
            ["init", "--dir", str(self.test_dir), "--name", "enc", "--force"],
        )
        (self.test_dir / "GEMINI.md").mkdir()
        self.assertEqual(
            QuietResult.run(scaffold_workspace.main, ["link", "--dir", str(self.test_dir), "--tools", "gemini"])[0],
            2,
        )
        self.assertEqual(
            QuietResult.run(scaffold_workspace.main, ["unlink", "--dir", str(self.test_dir), "--tools", "gemini"])[0],
            2,
        )
        (self.test_dir / "GEMINI.md").rmdir()

        # Reversed / duplicate / unclosed markers
        claude_path = self.test_dir / "CLAUDE.md"
        broken = (
            "# Notes\n"
            f"{scaffold_workspace.WORKSPACE_END_MARKER}\nstale\n"
            f"{scaffold_workspace.WORKSPACE_START_MARKER}\n"
            f"{scaffold_workspace.WORKSPACE_END_MARKER}\n"
            f"{scaffold_workspace.WORKSPACE_START_MARKER}\nhalf\n"
        )
        claude_path.write_text(broken, encoding="utf-8")
        self.assertEqual(
            QuietResult.run(scaffold_workspace.main, ["audit", "--dir", str(self.test_dir), "--tools", "claude"])[0],
            1,
        )
        cu, _ou, eu = QuietResult.run(
            scaffold_workspace.main, ["unlink", "--dir", str(self.test_dir), "--tools", "claude"]
        )
        self.assertEqual(cu, 0)
        self.assertIn("[WARN]", eu)
        self.assertEqual(claude_path.read_text(encoding="utf-8"), broken)

        self.assertEqual(
            QuietResult.run(scaffold_workspace.main, ["link", "--dir", str(self.test_dir), "--tools", "claude", "--strict"])[0],
            0,
        )
        repaired = claude_path.read_text(encoding="utf-8")
        self.assertEqual(repaired.count(scaffold_workspace.WORKSPACE_START_MARKER), 1)
        self.assertEqual(repaired.count(scaffold_workspace.WORKSPACE_END_MARKER), 1)
        self.assertIn("# Notes", repaired)
        self.assertEqual(
            QuietResult.run(scaffold_workspace.main, ["audit", "--dir", str(self.test_dir), "--strict"])[0],
            0,
        )

        # Unwritable parent dir on unlink -> exit 2 cleanly via WorkspaceIOError
        if os.name == "posix" and os.geteuid() != 0:
            ro_ws = self.test_dir / "ro_ws"
            QuietResult.run(scaffold_workspace.main, ["init", "--dir", str(ro_ws), "--name", "ro"])
            QuietResult.run(scaffold_workspace.main, ["link", "--dir", str(ro_ws), "--tools", "cursor"])
            rules_dir = ro_ws / ".cursor" / "rules"
            self.chmod_restore.append((rules_dir, 0o755))
            os.chmod(rules_dir, 0o555)
            c_ro, _o_ro, e_ro = QuietResult.run(
                scaffold_workspace.main, ["unlink", "--dir", str(ro_ws), "--tools", "cursor"]
            )
            self.assertEqual(c_ro, 2)
            self.assertIn("Cannot delete", e_ro)

        # Negative numeric args
        for bad_cli in (
            ["audit", "--dir", str(self.test_dir), "--max-l0-lines", "-1"],
            ["audit", "--dir", str(self.test_dir), "--max-stage-lines", "-1"],
            ["audit", "--dir", str(self.test_dir), "--max-tokens", "-1"],
        ):
            with contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    scaffold_workspace.main(bad_cli)
                self.assertEqual(ctx.exception.code, 2)


class TestDocumentationContracts(unittest.TestCase):
    """Guard metadata parity, README anchors/trees, narrow tool sets, and working example."""

    def test_declared_version_matches_skill_metadata_and_no_console_script(self):
        pyproject = (SKILL_ROOT / "pyproject.toml").read_text(encoding="utf-8")
        skill_md = (SKILL_ROOT / "SKILL.md").read_text(encoding="utf-8")

        self.assertNotIn("[project.scripts]", pyproject)
        fm_match = re.match(r"^---\n(.*?)\n---\n", skill_md, re.DOTALL)
        self.assertIsNotNone(fm_match)
        py_ver = re.search(r'(?m)^version\s*=\s*"([^"]+)"', pyproject)
        sk_ver = re.search(r'(?m)^[ \t]+version\s*:\s*"([^"]+)"', fm_match.group(1))
        self.assertIsNotNone(py_ver)
        self.assertIsNotNone(sk_ver)
        self.assertEqual(py_ver.group(1), sk_ver.group(1))
        self.assertIn("jnnmia/project-architect", skill_md)
        self.assertIn("退出码契约", skill_md)

    def test_shipped_templates_never_reference_cli_script(self):
        for tmpl in sorted((SKILL_ROOT / "assets" / "templates").glob("*.md")):
            with self.subTest(template=tmpl.name):
                self.assertNotIn("scaffold_workspace.py", tmpl.read_text(encoding="utf-8"))

    def test_readme_toc_anchors_and_topology_trees(self):
        expected_templates = {p.name for p in (SKILL_ROOT / "assets" / "templates").glob("*.md")}
        expected_refs = {p.name for p in (SKILL_ROOT / "references").glob("*.md")}

        for doc_name, toc_heading in (("README.md", "## 目录"), ("README.en.md", "## Table of Contents")):
            text = (SKILL_ROOT / doc_name).read_text(encoding="utf-8")
            self.assertIn(toc_heading, text)
            after_toc = text.split(toc_heading, 1)[1]
            toc_body = after_toc.split("\n---", 1)[0]
            anchors = re.findall(r"\[[^\]]+\]\(#([^)]+)\)", toc_body)
            self.assertGreater(len(anchors), 5)

            no_fences = scaffold_workspace._strip_fenced_code_blocks(text)
            headings = re.findall(r"(?m)^#{1,6}\s+(.+?)\s*$", no_fences)
            slugs = {
                re.sub(r"[^\w\s-]", "", h.strip().lower()).replace(" ", "-")
                for h in headings
            }
            for anchor in anchors:
                with self.subTest(doc=doc_name, anchor=anchor):
                    self.assertIn(anchor, slugs, f"{doc_name} TOC anchor '#{anchor}' has no matching heading")

            blocks = text.split("```text")
            tree = blocks[-1].split("```", 1)[0] if len(blocks) > 1 else ""
            for tmpl in sorted(expected_templates):
                self.assertIn(tmpl, tree)
            for ref in sorted(expected_refs):
                self.assertIn(ref, tree)

            current_section = ""
            for line in tree.splitlines():
                if "references/" in line:
                    current_section = "references"
                    continue
                if "assets/templates/" in line:
                    current_section = "templates"
                    continue
                if (line.strip().startswith("├── ") or line.strip().startswith("└── ")) and "/" in line:
                    current_section = ""
                    continue
                m = re.search(r"([A-Za-z0-9_.-]+\.md)\b", line)
                if m and current_section in ("references", "templates"):
                    fname = m.group(1)
                    if current_section == "references":
                        self.assertTrue((SKILL_ROOT / "references" / fname).is_file())
                    else:
                        self.assertTrue((SKILL_ROOT / "assets" / "templates" / fname).is_file())

    def test_documented_tool_sets_stay_narrow(self):
        pattern = re.compile(
            r'--tools(?:\s+|=)(?:"([^"]+)"|\'([^\']+)\'|([a-zA-Z0-9_,-]+))'
        )
        docs = [
            "SKILL.md",
            "README.md",
            "README.en.md",
            "references/tool-pointer-mapping.md",
            "references/brownfield-convergence-guide.md",
        ]
        matched = 0
        for doc in docs:
            text = (SKILL_ROOT / doc).read_text(encoding="utf-8")
            for groups in pattern.findall(text):
                value = next(g for g in groups if g)
                keys = [k.strip() for k in value.split(",") if k.strip()]
                matched += 1
                with self.subTest(doc=doc, value=value):
                    self.assertLessEqual(len(keys), 3)
        self.assertGreater(matched, 0)

    def test_market_research_example_passes_strict_audit(self):
        example_dir = SKILL_ROOT / "examples" / "market-research"
        code, out, err = QuietResult.run(
            scaffold_workspace.main, ["audit", "--dir", str(example_dir), "--strict"]
        )
        self.assertEqual(code, 0, out + err)


if __name__ == "__main__":
    unittest.main()
