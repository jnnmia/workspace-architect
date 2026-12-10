#!/usr/bin/env python3
"""Comprehensive unit and CLI tests for Workspace Architect (zero third-party deps, Python 3.9+)."""

from __future__ import annotations

import ast
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

SKILL_ROOT = Path(__file__).resolve().parent.parent
SCRIPT_PATH = SKILL_ROOT / "scripts" / "scaffold_workspace.py"
if str(SCRIPT_PATH.parent) not in sys.path:
    sys.path.insert(0, str(SCRIPT_PATH.parent))

import scaffold_workspace as sw  # noqa: E402


_SENSITIVE_ENV_PREFIXES = (
    "CLAUDE",
    "CURSOR",
    "GEMINI",
    "CODEX",
    "COPILOT",
    "GH_COPILOT",
    "GITHUB_COPILOT",
    "VSCODE",
    "ANTIGRAVITY",
    "WINDSURF",
    "TRAE",
    "CLINE",
    "ROO_CODE",
    "CONTINUE",
    "CODEBUDDY",
    "WORKBUDDY",
    "QODER",
    "QWEN",
    "LINGMA",
    "COMATE",
    "BAIDU_COMATE",
    "IFLOW",
    "KIMI",
    "DOUBAO",
    "OPENAI_CODEX",
    "ANTHROPIC_CLAUDE",
    "GOOGLE_GEMINI",
)
_SENSITIVE_ENV_EXACT = {
    "TERM_PROGRAM",
    "TERMINAL_EMULATOR",
    "AGENT_MODE",
    "ACTIVE_AGENT",
    "CURRENT_AGENT",
    "AGENT_TOOL",
}


def clean_env(**overrides: str) -> dict[str, str]:
    """Build a host-isolated environment dict with agent variables stripped cleanly."""
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.startswith(_SENSITIVE_ENV_PREFIXES) and k not in _SENSITIVE_ENV_EXACT
    }
    env["PYTHONIOENCODING"] = "utf-8"
    env.update(overrides)
    return env


def run_cli(*args: str, env_overrides: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
    """Run scaffold_workspace.py CLI in a clean isolated environment."""
    return subprocess.run(
        [sys.executable, str(SCRIPT_PATH), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=clean_env(**(env_overrides or {})),
    )


def write_utf8(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def read_utf8(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _github_anchor_slug(heading: str) -> str:
    """Approximate GitHub Markdown heading anchor slug generation cleanly."""
    slug = heading.strip().lower()
    slug = re.sub(r"[`*_~]", "", slug)
    out: list[str] = []
    for ch in slug:
        if ch == " ":
            out.append("-")
        elif ch == "-" or ch == "_" or ch.isalnum():
            out.append(ch)
    return "".join(out)


class WorkspaceTestCase(unittest.TestCase):
    """Base test case providing a managed temporary directory and clean init helper."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self._tmp.name).resolve()

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def make_symlink(self, link_path: Path, target: Path | str, target_is_directory: bool = False) -> None:
        try:
            os.symlink(target, link_path, target_is_directory=target_is_directory)
        except (OSError, NotImplementedError) as exc:
            self.skipTest(f"Symlinks unavailable in test environment: {exc}")

    def init_clean(self, target: Path, *extra: str) -> subprocess.CompletedProcess[str]:
        res = run_cli(
            "init",
            "--dir", str(target),
            "--deliverable", "Executive Decision Brief",
            "--audience", "VP of Engineering",
            *extra,
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        return res


class TestInitAndPresets(WorkspaceTestCase):
    def test_all_presets_zh_pass_strict_audit(self) -> None:
        for preset in ("general", "research", "writing", "delivery", "knowledge"):
            with self.subTest(preset=preset):
                d = self.ws / f"zh_{preset}"
                self.init_clean(d, "--name", f"ws-{preset}", "--goal", "Topic validation goal", "--preset", preset, "--lang", "zh")
                aud = run_cli("audit", "--dir", str(d), "--strict")
                self.assertEqual(aud.returncode, 0, aud.stderr + aud.stdout)
                for md in d.rglob("*.md"):
                    self.assertNotIn("PREV_OUTPUTS_LINK", read_utf8(md), str(md))

    def test_all_presets_en_pass_strict_audit(self) -> None:
        for preset in ("general", "research", "writing", "delivery", "knowledge"):
            with self.subTest(preset=preset):
                d = self.ws / f"en_{preset}"
                self.init_clean(d, "--name", f"ws-{preset}", "--goal", "Topic validation goal", "--preset", preset, "--lang", "en")
                aud = run_cli("audit", "--dir", str(d), "--strict")
                self.assertEqual(aud.returncode, 0, aud.stderr + aud.stdout)
                for md in d.rglob("*.md"):
                    self.assertNotIn("PREV_OUTPUTS_LINK", read_utf8(md), str(md))

    def test_deliverable_audience_and_single_pass_substitution(self) -> None:
        d = self.ws / "single_pass"
        res = run_cli(
            "init",
            "--dir", str(d),
            "--name", "[WORKSPACE_GOAL]",
            "--goal", "Primary Goal",
            "--deliverable", "[TARGET_AUDIENCE]",
            "--audience", "VP Team",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        brief = read_utf8(d / "_workspace" / "brief.md")
        self.assertIn("# Workspace Brief — [WORKSPACE_GOAL]", brief)
        self.assertIn("**最终交付物**：[TARGET_AUDIENCE]", brief)
        self.assertIn("**主要读者 / 接收方**：VP Team", brief)

    def test_audit_strict_flags_omitted_deliverable_audience_placeholders(self) -> None:
        d = self.ws / "missing_brief_fields"
        self.assertEqual(run_cli("init", "--dir", str(d)).returncode, 0)
        aud_non_strict = run_cli("audit", "--dir", str(d))
        self.assertEqual(aud_non_strict.returncode, 0)
        self.assertIn("[FINAL_DELIVERABLE]", aud_non_strict.stderr)
        aud_strict = run_cli("audit", "--dir", str(d), "--strict")
        self.assertEqual(aud_strict.returncode, 1)

    def test_custom_stages_auto_numbered_and_underscores_allowed(self) -> None:
        d = self.ws / "custom_auto"
        self.init_clean(
            d,
            "--name", "custom",
            "--goal", "Custom pipeline",
            "--stages", " scope , data_collect , final-edit ",
        )
        for slug in ("01-scope", "02-data_collect", "03-final-edit"):
            self.assertTrue((d / "stages" / slug / "CONTEXT.md").is_file())
        aud = run_cli("audit", "--dir", str(d), "--strict")
        self.assertEqual(aud.returncode, 0, aud.stderr + aud.stdout)

    def test_custom_stages_explicit_numbers_preserved_and_linked(self) -> None:
        d = self.ws / "custom_explicit"
        self.init_clean(d, "--stages", "02-alpha, 05-beta")
        self.assertTrue((d / "stages" / "02-alpha" / "CONTEXT.md").is_file())
        self.assertTrue((d / "stages" / "05-beta" / "CONTEXT.md").is_file())
        beta_ctx = read_utf8(d / "stages" / "05-beta" / "CONTEXT.md")
        self.assertIn("../02-alpha/outputs/", beta_ctx)
        self.assertEqual(run_cli("audit", "--dir", str(d), "--strict").returncode, 0)

    def test_custom_stages_rejects_empty_invalid_and_duplicate_prefixes(self) -> None:
        for bad_stages in ("", "   ", "../escape", "bad slug!", "01-a,01-b", "alpha,01-beta"):
            with self.subTest(stages=bad_stages):
                d = self.ws / "bad_stages"
                res = run_cli("init", "--dir", str(d), "--stages", bad_stages)
                self.assertEqual(res.returncode, 1, f"{bad_stages}: {res.stdout} {res.stderr}")

    def test_init_non_clobbering_without_force_and_overwrite_with_force(self) -> None:
        d = self.ws / "non_clobber"
        self.init_clean(d, "--name", "demo")
        custom = read_utf8(d / "CONTEXT.md") + "\n<!-- CUSTOM_USER_LINE -->\n"
        write_utf8(d / "CONTEXT.md", custom)

        res_skip = run_cli("init", "--dir", str(d), "--name", "changed")
        self.assertEqual(res_skip.returncode, 0)
        self.assertIn("[SKIP]", res_skip.stdout)
        self.assertIn("CUSTOM_USER_LINE", read_utf8(d / "CONTEXT.md"))

        res_force = run_cli("init", "--dir", str(d), "--name", "changed", "--force")
        self.assertEqual(res_force.returncode, 0)
        self.assertNotIn("CUSTOM_USER_LINE", read_utf8(d / "CONTEXT.md"))

    def test_init_status_wraps_stage_progress_in_markers(self) -> None:
        d = self.ws / "status_markers"
        self.init_clean(d, "--preset", "delivery")
        status_text = read_utf8(d / "STATUS.md")
        self.assertIn(sw.STAGE_PROGRESS_START_MARKER, status_text)
        self.assertIn(sw.STAGE_PROGRESS_END_MARKER, status_text)
        for slug in ("01-discovery", "02-proposal", "03-execution", "04-handoff"):
            self.assertIn(f"`{slug}`", status_text)

    def test_shared_02_research_stage_links_correct_upstream_per_preset(self) -> None:
        d_gen = self.ws / "gen"
        d_writ = self.ws / "writ"
        self.init_clean(d_gen, "--preset", "general")
        self.init_clean(d_writ, "--preset", "writing")

        gen_r = read_utf8(d_gen / "stages" / "02-research" / "CONTEXT.md")
        writ_r = read_utf8(d_writ / "stages" / "02-research" / "CONTEXT.md")
        self.assertIn("../01-intake/outputs/", gen_r)
        self.assertIn("../01-outline/outputs/", writ_r)

    def test_init_rejects_regular_file_as_target_dir(self) -> None:
        f = self.ws / "not_a_dir.txt"
        write_utf8(f, "hello\n")
        res = run_cli("init", "--dir", str(f))
        self.assertEqual(res.returncode, 2)

    def test_init_outputs_utf8_no_bom_lf_only(self) -> None:
        d = self.ws / "encoding_check"
        self.init_clean(d, "--preset", "research")
        for path in d.rglob("*"):
            if path.is_file():
                raw = path.read_bytes()
                self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), str(path))
                self.assertNotIn(b"\r", raw, str(path))
                raw.decode("utf-8")


class TestAddStage(WorkspaceTestCase):
    def test_add_stage_updates_context_status_and_links_prev_stage(self) -> None:
        d = self.ws / "add_basic"
        self.init_clean(d, "--preset", "writing")
        res = run_cli(
            "add-stage",
            "--dir", str(d),
            "--name", "fact_check",
            "--title", "Fact Check",
            "--goal", "Cross-verify all numbers",
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertIn("[NOTICE]", res.stderr)
        new_ctx = read_utf8(d / "stages" / "05-fact_check" / "CONTEXT.md")
        self.assertIn("../04-edit/outputs/", new_ctx)
        self.assertIn("`05-fact_check`", read_utf8(d / "CONTEXT.md"))
        self.assertIn("`05-fact_check`", read_utf8(d / "STATUS.md"))
        aud = run_cli("audit", "--dir", str(d), "--strict")
        self.assertEqual(aud.returncode, 0, aud.stderr + aud.stdout)

    def test_add_stage_explicit_slug_picks_highest_preceding_stage(self) -> None:
        d = self.ws / "add_mid"
        self.init_clean(d, "--stages", "01-alpha,03-gamma")
        res = run_cli(
            "add-stage", "--dir", str(d), "--name", "02-beta", "--title", "Beta", "--goal", "Mid"
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        beta_ctx = read_utf8(d / "stages" / "02-beta" / "CONTEXT.md")
        self.assertIn("../01-alpha/outputs/", beta_ctx)
        self.assertNotIn("../03-gamma/outputs/", beta_ctx)

    def test_add_stage_inherits_lang_from_l0_and_supports_lang_override(self) -> None:
        d = self.ws / "add_lang"
        self.init_clean(d, "--lang", "en")
        res_en = run_cli("add-stage", "--dir", str(d), "--name", "extra")
        self.assertEqual(res_en.returncode, 0)
        self.assertIn("## Inputs", read_utf8(d / "stages" / "05-extra" / "CONTEXT.md"))

        res_zh = run_cli("add-stage", "--dir", str(d), "--name", "zh-step", "--lang", "zh")
        self.assertEqual(res_zh.returncode, 0)
        self.assertIn("## 输入 (Inputs)", read_utf8(d / "stages" / "06-zh-step" / "CONTEXT.md"))

    def test_add_stage_rejects_invalid_slug_duplicate_prefix_and_non_clobbering(self) -> None:
        d = self.ws / "add_err"
        self.init_clean(d, "--preset", "knowledge")

        self.assertEqual(run_cli("add-stage", "--dir", str(d), "--name", "bad/name").returncode, 1)
        self.assertEqual(run_cli("add-stage", "--dir", str(d), "--name", "01-other").returncode, 1)

        skip_res = run_cli("add-stage", "--dir", str(d), "--name", "01-inbox", "--goal", "Ignored update")
        self.assertEqual(skip_res.returncode, 0, skip_res.stderr)
        self.assertIn("[SKIP]", skip_res.stdout)
        self.assertNotIn("Ignored update", read_utf8(d / "stages" / "01-inbox" / "CONTEXT.md"))

        force_res = run_cli(
            "add-stage", "--dir", str(d), "--name", "01-inbox", "--goal", "Updated inbox", "--force"
        )
        self.assertEqual(force_res.returncode, 0, force_res.stderr)
        self.assertIn("Updated inbox", read_utf8(d / "stages" / "01-inbox" / "CONTEXT.md"))
        self.assertIn("Updated inbox", read_utf8(d / "CONTEXT.md"))

    def test_add_stage_rejects_dir_collision_on_context_or_status(self) -> None:
        d = self.ws / "add_dir_collision"
        (d / "CONTEXT.md").mkdir(parents=True)
        res = run_cli("add-stage", "--dir", str(d), "--name", "alpha")
        self.assertEqual(res.returncode, 2)

        d2 = self.ws / "add_status_dir_collision"
        self.init_clean(d2)
        (d2 / "STATUS.md").unlink()
        (d2 / "STATUS.md").mkdir()
        res2 = run_cli("add-stage", "--dir", str(d2), "--name", "extra")
        self.assertEqual(res2.returncode, 2)

    def test_add_stage_warns_when_markers_missing_or_corrupted(self) -> None:
        d = self.ws / "add_warn"
        self.init_clean(d, "--preset", "knowledge")
        ctx = read_utf8(d / "CONTEXT.md").replace(sw.STAGES_START_MARKER, "<!-- NO START -->")
        write_utf8(d / "CONTEXT.md", ctx)
        st = read_utf8(d / "STATUS.md").replace(sw.STAGE_PROGRESS_START_MARKER, "")
        write_utf8(d / "STATUS.md", st)

        res = run_cli("add-stage", "--dir", str(d), "--name", "extra")
        self.assertEqual(res.returncode, 0)
        self.assertIn("[WARN]", res.stderr)
        self.assertTrue((d / "stages" / "04-extra" / "CONTEXT.md").is_file())


class TestDetect(WorkspaceTestCase):
    def test_detect_ignores_falsy_env_values(self) -> None:
        for val in ("", "0", "false", "no", "off", "FALSE", "No", "Off"):
            with self.subTest(val=val):
                env = clean_env(CLAUDE_CODE=val, CURSOR_AGENT=val, GEMINI_CLI=val)
                self.assertEqual(sw.detect_active_agents(env=env), [])

    def test_detect_tightened_cursor_askpass_regex(self) -> None:
        self.assertEqual(
            sw.detect_active_agents(env=clean_env(VSCODE_GIT_ASKPASS_MAIN="/home/cursor/vscode/askpass.sh")),
            [],
        )
        self.assertEqual(
            sw.detect_active_agents(env=clean_env(VSCODE_GIT_ASKPASS_MAIN="/Users/traeger/.vscode/askpass.sh")),
            [],
        )
        for path in (
            "/home/u/.cursor-server/bin/123/askpass.sh",
            "/Applications/Cursor.app/Contents/Resources/app/askpass.sh",
            "/opt/cursor/askpass-main.sh",
        ):
            with self.subTest(path=path):
                agents = [a for a, _ in sw.detect_active_agents(env=clean_env(VSCODE_GIT_ASKPASS_MAIN=path))]
                self.assertIn("cursor", agents)

    def test_detect_on_disk_signatures_and_type_checks(self) -> None:
        write_utf8(self.ws / "CLAUDE.md", "# local\n")
        (self.ws / ".claude").mkdir()
        (self.ws / ".cursor" / "rules").mkdir(parents=True)
        write_utf8(self.ws / "GEMINI.md", "# gemini\n")
        (self.ws / ".github").mkdir()
        write_utf8(self.ws / ".github" / "copilot-instructions.md", "# copilot\n")
        write_utf8(self.ws / "AGENTS.md", "# agents\n")

        sigs = sw.detect_tool_signatures(self.ws)
        self.assertEqual(set(sigs.keys()), {"agents", "claude", "gemini", "cursor", "copilot"})

        d2 = self.ws / "wrong_types"
        d2.mkdir()
        write_utf8(d2 / ".claude", "file-not-dir")
        (d2 / "GEMINI.md").mkdir()
        self.assertEqual(sw.detect_tool_signatures(d2), {})

    def test_detect_active_only_stdout(self) -> None:
        res_none = run_cli("detect", "--dir", str(self.ws), "--active-only")
        self.assertEqual(res_none.returncode, 0)
        self.assertEqual(res_none.stdout.strip(), "none")

        res_claude = run_cli(
            "detect", "--dir", str(self.ws), "--active-only", env_overrides={"CLAUDE_CODE": "1"}
        )
        self.assertEqual(res_claude.returncode, 0)
        self.assertEqual(res_claude.stdout.strip(), "claude")

    def test_detect_fail_if_empty_respects_active_agents(self) -> None:
        res_empty = run_cli("detect", "--dir", str(self.ws), "--fail-if-empty")
        self.assertEqual(res_empty.returncode, 1)

        res_active = run_cli(
            "detect", "--dir", str(self.ws), "--fail-if-empty", env_overrides={"CLAUDE_CODE": "1"}
        )
        self.assertEqual(res_active.returncode, 0)

        write_utf8(self.ws / "CLAUDE.md", "# local\n")
        res_active_only = run_cli("detect", "--dir", str(self.ws), "--active-only", "--fail-if-empty")
        self.assertEqual(res_active_only.returncode, 1)

    def test_detect_missing_dir_exits_2(self) -> None:
        res = run_cli("detect", "--dir", str(self.ws / "missing"))
        self.assertEqual(res.returncode, 2)


class TestInventory(WorkspaceTestCase):
    def test_inventory_greenfield_on_empty_dir(self) -> None:
        res = run_cli("inventory", "--dir", str(self.ws), "--json")
        self.assertEqual(res.returncode, 0)
        data = json.loads(res.stdout)
        self.assertEqual(data["recommended_mode"], "greenfield")
        self.assertEqual(data["knowledge_file_count"], 0)
        self.assertEqual(data["other_file_count"], 0)

    def test_inventory_one_shot_counts_other_files_and_promotes_to_brownfield(self) -> None:
        (self.ws / "a.png").write_bytes(b"PNG")
        (self.ws / "b.bin").write_bytes(b"BIN")
        res2 = run_cli("inventory", "--dir", str(self.ws), "--json")
        self.assertEqual(res2.returncode, 0)
        d2 = json.loads(res2.stdout)
        self.assertEqual(d2["other_file_count"], 2)
        self.assertEqual(d2["knowledge_file_count"], 0)
        self.assertEqual(d2["recommended_mode"], "one-shot")

        (self.ws / "c.dat").write_bytes(b"DATA")
        res3 = run_cli("inventory", "--dir", str(self.ws), "--json")
        d3 = json.loads(res3.stdout)
        self.assertEqual(d3["other_file_count"], 3)
        self.assertEqual(d3["recommended_mode"], "brownfield")

    def test_inventory_pdf_counts_as_knowledge_not_other(self) -> None:
        (self.ws / "whitepaper.pdf").write_bytes(b"%PDF-1.4\n")
        data = json.loads(run_cli("inventory", "--dir", str(self.ws), "--json").stdout)
        self.assertEqual(data["knowledge_file_count"], 1)
        self.assertEqual(data["other_file_count"], 0)
        self.assertEqual(data["recommended_mode"], "one-shot")

    def test_inventory_brownfield_on_workspace_dirs_or_tool_configs(self) -> None:
        (self.ws / "materials").mkdir()
        d1 = json.loads(run_cli("inventory", "--dir", str(self.ws), "--json").stdout)
        self.assertEqual(d1["recommended_mode"], "brownfield")

        d_tool = self.ws / "with_tool"
        d_tool.mkdir()
        write_utf8(d_tool / "CLAUDE.md", "# manual\n")
        d2 = json.loads(run_cli("inventory", "--dir", str(d_tool), "--json").stdout)
        self.assertEqual(d2["recommended_mode"], "brownfield")

    def test_inventory_engineering_redirect_vs_explicit_workspace(self) -> None:
        write_utf8(self.ws / "package.json", "{}\n")
        res = run_cli("inventory", "--dir", str(self.ws), "--json")
        self.assertEqual(json.loads(res.stdout)["recommended_mode"], "engineering-redirect")

        self.init_clean(self.ws)
        res_after = run_cli("inventory", "--dir", str(self.ws), "--json")
        self.assertEqual(json.loads(res_after.stdout)["recommended_mode"], "brownfield")

    def test_inventory_docs_repo_with_github_workflows_not_redirected(self) -> None:
        write_utf8(self.ws / ".github" / "workflows" / "docs.yml", "name: docs\n")
        write_utf8(self.ws / "guide.md", "# Guide\n")
        write_utf8(self.ws / "faq.md", "# FAQ\n")
        data = json.loads(run_cli("inventory", "--dir", str(self.ws), "--json").stdout)
        self.assertIn(".github/workflows", data["code_manifests"])
        self.assertEqual(data["code_file_count"], 0)
        self.assertEqual(data["recommended_mode"], "brownfield")

    def test_inventory_json_data_in_materials_stays_non_code(self) -> None:
        write_utf8(self.ws / "materials" / "survey.json", '{"rows": []}\n')
        write_utf8(self.ws / "materials" / "notes.md", "# Notes\n")
        write_utf8(self.ws / "materials" / "notes2.md", "# Notes 2\n")
        out = run_cli("inventory", "--dir", str(self.ws), "--json")
        self.assertEqual(out.returncode, 0)
        self.assertTrue(out.stdout.strip())
        data = json.loads(out.stdout)
        self.assertEqual(data["code_file_count"], 0)
        self.assertGreaterEqual(data["knowledge_file_count"], 2)

    def test_inventory_walk_truncated_warning_and_human_output(self) -> None:
        write_utf8(self.ws / "CLAUDE.md", f"{sw.WORKSPACE_START_MARKER}\n@CONTEXT.md\n")
        fake_walk = [(str(self.ws), [], [f"f{i}.md" for i in range(5005)])]
        with mock.patch("os.walk", return_value=iter(fake_walk)):
            rep = sw.collect_workspace_inventory(self.ws, env=clean_env())
        self.assertTrue(rep["walk_truncated"])

        res_human = run_cli("inventory", "--dir", str(self.ws))
        self.assertEqual(res_human.returncode, 0)
        self.assertIn("other file(s)", res_human.stdout)
        self.assertIn("[corrupted-markers] CLAUDE.md", res_human.stdout)

    def test_inventory_skips_node_modules_and_venv(self) -> None:
        write_utf8(self.ws / "node_modules" / "pkg" / "index.js", "console.log(1)\n")
        write_utf8(self.ws / ".venv" / "lib" / "mod.py", "x = 1\n")
        write_utf8(self.ws / "notes.md", "# note\n")
        data = json.loads(run_cli("inventory", "--dir", str(self.ws), "--json").stdout)
        self.assertEqual(data["code_file_count"], 0)
        self.assertEqual(data["recommended_mode"], "one-shot")


class TestLinkAndUnlink(WorkspaceTestCase):
    def test_link_missing_tools_exits_2_and_empty_tools_exits_1(self) -> None:
        self.init_clean(self.ws)
        self.assertEqual(run_cli("link", "--dir", str(self.ws)).returncode, 2)
        self.assertEqual(run_cli("link", "--dir", str(self.ws), "--tools", " , ").returncode, 1)

    def test_link_atomicity_on_mixed_valid_and_unknown_tools(self) -> None:
        self.init_clean(self.ws)
        res = run_cli("link", "--dir", str(self.ws), "--tools", "agents,bogus")
        self.assertEqual(res.returncode, 1)
        self.assertFalse((self.ws / "AGENTS.md").exists())

    def test_current_symmetry_never_adds_or_strips_agents_implicitly(self) -> None:
        self.init_clean(self.ws)
        write_utf8(self.ws / "AGENTS.md", "# Pre-existing\n")

        lnk = run_cli(
            "link", "--dir", str(self.ws), "--tools", "current", "--strict",
            env_overrides={"CLAUDE_CODE": "1"},
        )
        self.assertEqual(lnk.returncode, 0, lnk.stderr)
        self.assertTrue((self.ws / "CLAUDE.md").is_file())
        self.assertEqual(read_utf8(self.ws / "AGENTS.md"), "# Pre-existing\n")

        self.assertEqual(run_cli("link", "--dir", str(self.ws), "--tools", "agents").returncode, 0)
        unlnk = run_cli(
            "unlink", "--dir", str(self.ws), "--tools", "current",
            env_overrides={"CLAUDE_CODE": "1"},
        )
        self.assertEqual(unlnk.returncode, 0)
        self.assertFalse((self.ws / "CLAUDE.md").exists())
        self.assertIn(sw.WORKSPACE_START_MARKER, read_utf8(self.ws / "AGENTS.md"))

    def test_auto_includes_agents_only_when_agents_file_exists(self) -> None:
        self.init_clean(self.ws)
        res1 = run_cli(
            "link", "--dir", str(self.ws), "--tools", "auto", "--strict",
            env_overrides={"CLAUDE_CODE": "1"},
        )
        self.assertEqual(res1.returncode, 0)
        self.assertFalse((self.ws / "AGENTS.md").exists())

        write_utf8(self.ws / "AGENTS.md", "# Team Agents\n")
        res2 = run_cli(
            "link", "--dir", str(self.ws), "--tools", "auto", "--strict",
            env_overrides={"CLAUDE_CODE": "1"},
        )
        self.assertEqual(res2.returncode, 0)
        self.assertIn(sw.WORKSPACE_START_MARKER, read_utf8(self.ws / "AGENTS.md"))

    def test_dry_run_predicts_exact_utf8_bytes_for_link_and_unlink(self) -> None:
        self.init_clean(self.ws)
        write_utf8(self.ws / "CLAUDE.md", "# My Custom Header\n- rule 1\n")

        dry_link = run_cli("link", "--dir", str(self.ws), "--tools", "claude", "--dry-run")
        self.assertEqual(dry_link.returncode, 0)
        m = re.search(r"\((\d+) -> (\d+) bytes", dry_link.stdout)
        self.assertIsNotNone(m, dry_link.stdout)
        predicted_after_link = int(m.group(2))
        self.assertEqual(read_utf8(self.ws / "CLAUDE.md"), "# My Custom Header\n- rule 1\n")

        self.assertEqual(run_cli("link", "--dir", str(self.ws), "--tools", "claude").returncode, 0)
        actual_bytes = len((self.ws / "CLAUDE.md").read_bytes())
        self.assertEqual(actual_bytes, predicted_after_link)

        dry_unlink = run_cli("unlink", "--dir", str(self.ws), "--tools", "claude", "--dry-run")
        m_u = re.search(r"\((\d+) -> (\d+) bytes", dry_unlink.stdout)
        self.assertIsNotNone(m_u, dry_unlink.stdout)
        predicted_after_unlink = int(m_u.group(2))

        self.assertEqual(run_cli("unlink", "--dir", str(self.ws), "--tools", "claude").returncode, 0)
        self.assertEqual(len((self.ws / "CLAUDE.md").read_bytes()), predicted_after_unlink)

    def test_single_blank_line_separator_and_idempotency(self) -> None:
        self.init_clean(self.ws)
        write_utf8(self.ws / "CLAUDE.md", "# Header\n")
        self.assertEqual(run_cli("link", "--dir", str(self.ws), "--tools", "claude").returncode, 0)
        first = read_utf8(self.ws / "CLAUDE.md")
        self.assertNotIn("\n\n\n", first)

        self.assertEqual(run_cli("link", "--dir", str(self.ws), "--tools", "claude").returncode, 0)
        self.assertEqual(read_utf8(self.ws / "CLAUDE.md"), first)

    def test_preserves_custom_prose_and_hybrid_rules_markers(self) -> None:
        self.init_clean(self.ws)
        initial = (
            "# Top Notes\n\n"
            "<!-- RULES START -->\nFollow TDD.\n<!-- RULES END -->\n\n"
            "# Bottom Notes\n"
        )
        write_utf8(self.ws / "CLAUDE.md", initial)
        self.assertEqual(run_cli("link", "--dir", str(self.ws), "--tools", "claude").returncode, 0)
        linked = read_utf8(self.ws / "CLAUDE.md")
        self.assertIn("<!-- RULES START -->\nFollow TDD.\n<!-- RULES END -->", linked)
        self.assertIn(sw.WORKSPACE_START_MARKER, linked)

        self.assertEqual(run_cli("unlink", "--dir", str(self.ws), "--tools", "claude").returncode, 0)
        unlinked = read_utf8(self.ws / "CLAUDE.md")
        self.assertNotIn(sw.WORKSPACE_START_MARKER, unlinked)
        self.assertIn("<!-- RULES START -->\nFollow TDD.\n<!-- RULES END -->", unlinked)
        self.assertIn("# Top Notes", unlinked)
        self.assertIn("# Bottom Notes", unlinked)

    def test_cursor_mdc_creates_and_upgrades_always_apply_false_preserving_extra_keys(self) -> None:
        self.init_clean(self.ws)
        mdc = self.ws / ".cursor" / "rules" / "workspace-context.mdc"
        write_utf8(mdc, "---\ndescription: keep-me\nalwaysApply: false\n---\n\n# User Cursor Rule\n")

        res = run_cli("link", "--dir", str(self.ws), "--tools", "cursor", "--strict")
        self.assertEqual(res.returncode, 0, res.stderr)
        content = read_utf8(mdc)
        self.assertIn("description: keep-me", content)
        self.assertIn("alwaysApply: true", content)
        self.assertNotIn("alwaysApply: false", content)
        self.assertIn("# User Cursor Rule", content)
        aud = run_cli("audit", "--dir", str(self.ws), "--strict")
        self.assertEqual(aud.returncode, 0, aud.stdout + aud.stderr)

    def test_unlink_cursor_mdc_prunes_empty_dirs_but_keeps_custom_metadata(self) -> None:
        self.init_clean(self.ws)
        self.assertEqual(run_cli("link", "--dir", str(self.ws), "--tools", "cursor").returncode, 0)
        mdc = self.ws / ".cursor" / "rules" / "workspace-context.mdc"
        self.assertTrue(mdc.is_file())
        self.assertEqual(run_cli("unlink", "--dir", str(self.ws), "--tools", "cursor").returncode, 0)
        self.assertFalse((self.ws / ".cursor").exists())

        write_utf8(mdc, "---\ndescription: keep\nalwaysApply: true\n---\n")
        self.assertEqual(run_cli("link", "--dir", str(self.ws), "--tools", "cursor").returncode, 0)
        self.assertEqual(run_cli("unlink", "--dir", str(self.ws), "--tools", "cursor").returncode, 0)
        self.assertTrue(mdc.is_file())
        self.assertIn("description: keep", read_utf8(mdc))

    def test_link_lossless_repair_of_corrupted_markers(self) -> None:
        self.init_clean(self.ws)
        cases = [
            f"Before A\n\n{sw.WORKSPACE_START_MARKER}\nstale chunk\nKeep After\n",
            f"Keep Before\n\n{sw.WORKSPACE_END_MARKER}\nAfter B\n",
            f"Top\n\n{sw.WORKSPACE_END_MARKER}\nMiddle Keep\n{sw.WORKSPACE_START_MARKER}\nTail Keep\n",
            (
                f"Header Keep\n\n{sw.WORKSPACE_START_MARKER}\nold1\n{sw.WORKSPACE_END_MARKER}\n\n"
                f"Between Keep\n\n{sw.WORKSPACE_START_MARKER}\nold2\n{sw.WORKSPACE_END_MARKER}\nFooter Keep\n"
            ),
        ]
        for idx, body in enumerate(cases):
            with self.subTest(case=idx):
                claude_file = self.ws / "CLAUDE.md"
                write_utf8(claude_file, body)
                res = run_cli("link", "--dir", str(self.ws), "--tools", "claude", "--strict")
                self.assertEqual(res.returncode, 0, res.stderr)
                repaired = read_utf8(claude_file)
                self.assertEqual(repaired.count(sw.WORKSPACE_START_MARKER), 1)
                self.assertEqual(repaired.count(sw.WORKSPACE_END_MARKER), 1)
                for keep in ("Keep After", "Keep Before", "After B", "Top", "Middle Keep", "Tail Keep", "Header Keep", "Between Keep", "Footer Keep"):
                    if keep in body:
                        self.assertIn(keep, repaired)
                aud = run_cli("audit", "--dir", str(self.ws), "--strict")
                self.assertEqual(aud.returncode, 0, aud.stdout + aud.stderr)

    def test_unlink_corrupted_markers_warns_and_preserves_prose(self) -> None:
        self.init_clean(self.ws)
        broken = f"Important Note\n\n{sw.WORKSPACE_START_MARKER}\nnot closed\n"
        write_utf8(self.ws / "CLAUDE.md", broken)
        res = run_cli("unlink", "--dir", str(self.ws), "--tools", "claude")
        self.assertEqual(res.returncode, 0)
        self.assertIn("[WARN]", res.stderr)
        self.assertEqual(read_utf8(self.ws / "CLAUDE.md"), broken)

    def test_link_and_unlink_internal_symlink_resolves_relative_and_safe_unlink(self) -> None:
        self.init_clean(self.ws)
        notes_dir = self.ws / "notes"
        real_claude = notes_dir / "shared-claude.md"
        write_utf8(real_claude, "")
        symlink_claude = self.ws / "CLAUDE.md"
        self.make_symlink(symlink_claude, real_claude)

        lnk = run_cli("link", "--dir", str(self.ws), "--tools", "claude", "--strict")
        self.assertEqual(lnk.returncode, 0, lnk.stderr)
        self.assertIn("@../CONTEXT.md", read_utf8(real_claude))
        aud = run_cli("audit", "--dir", str(self.ws), "--strict")
        self.assertEqual(aud.returncode, 0, aud.stderr + aud.stdout)

        unlnk = run_cli("unlink", "--dir", str(self.ws), "--tools", "claude")
        self.assertEqual(unlnk.returncode, 0)
        self.assertFalse(symlink_claude.exists() or symlink_claude.is_symlink())
        self.assertTrue(notes_dir.is_dir())

    def test_link_strict_requires_context_md_while_non_strict_warns(self) -> None:
        res_strict = run_cli("link", "--dir", str(self.ws), "--tools", "agents", "--strict")
        self.assertEqual(res_strict.returncode, 1)
        self.assertFalse((self.ws / "AGENTS.md").exists())

        res_warn = run_cli("link", "--dir", str(self.ws), "--tools", "agents")
        self.assertEqual(res_warn.returncode, 0)
        self.assertIn("[WARN]", res_warn.stderr)
        self.assertTrue((self.ws / "AGENTS.md").is_file())

    def test_link_ancestor_file_collision_fails_before_mutating(self) -> None:
        self.init_clean(self.ws)
        write_utf8(self.ws / ".cursor", "i am a regular file\n")
        res = run_cli("link", "--dir", str(self.ws), "--tools", "agents,cursor")
        self.assertEqual(res.returncode, 2)
        self.assertFalse((self.ws / "AGENTS.md").exists())

    def test_unlink_missing_file_skips_cleanly(self) -> None:
        self.init_clean(self.ws)
        res = run_cli("unlink", "--dir", str(self.ws), "--tools", "claude")
        self.assertEqual(res.returncode, 0)
        self.assertIn("[SKIP]", res.stdout)

    def test_marker_lines_ignore_markers_inside_fences_and_inline_code(self) -> None:
        sample = (
            "Prose with `"
            + sw.WORKSPACE_START_MARKER
            + "` inline.\n\n```markdown\n"
            + sw.WORKSPACE_START_MARKER
            + "\nfake\n"
            + sw.WORKSPACE_END_MARKER
            + "\n```\n"
        )
        events = sw._find_marker_lines(sample, sw.WORKSPACE_START_MARKER, sw.WORKSPACE_END_MARKER)
        self.assertEqual(events, [])


class TestAuditAndContracts(WorkspaceTestCase):
    def test_audit_detects_broken_links_at_imports_and_ref_defs(self) -> None:
        self.init_clean(self.ws, "--lang", "en")
        ctx = read_utf8(self.ws / "CONTEXT.md")
        write_utf8(self.ws / "CONTEXT.md", ctx + "\n[bad](missing.md)\n@missing-at.md\n[ref]: missing-ref.md\n")
        res = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res.returncode, 1)
        self.assertIn("missing.md", res.stdout)
        self.assertIn("missing-at.md", res.stdout)
        self.assertIn("missing-ref.md", res.stdout)

    def test_audit_detects_broken_symlink_context(self) -> None:
        self.init_clean(self.ws, "--lang", "en")
        (self.ws / "CONTEXT.md").unlink()
        self.make_symlink(self.ws / "CONTEXT.md", self.ws / "dangling-target.md")
        res_sym = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res_sym.returncode, 1)
        self.assertIn("broken symlink", res_sym.stdout)

    def test_audit_blocks_escapes_null_byte_backslash_drive_and_allows_escaped_parens(self) -> None:
        self.init_clean(self.ws, "--lang", "en")
        write_utf8(self.ws / "materials" / "file(1).md", "# OK\n")
        ctx_ok = read_utf8(self.ws / "CONTEXT.md") + "\nSee [ok](materials/file\\(1\\).md).\n"
        write_utf8(self.ws / "CONTEXT.md", ctx_ok)
        aud = run_cli("audit", "--dir", str(self.ws), "--strict")
        self.assertEqual(aud.returncode, 0, aud.stdout + aud.stderr)

        for bad_line in (
            "[escape](../outside.md)",
            "@/etc/passwd",
            "[null](materials/a%00b.md)",
            "[win](materials\\a.md)",
            "[drive](C:/foo.md)",
        ):
            with self.subTest(bad=bad_line):
                write_utf8(self.ws / "CONTEXT.md", ctx_ok + "\n" + bad_line + "\n")
                res = run_cli("audit", "--dir", str(self.ws))
                self.assertEqual(res.returncode, 1, bad_line)

    def test_audit_commonmark_lexer_ignores_code_and_comments_without_swallowing(self) -> None:
        self.init_clean(self.ws, "--lang", "en")
        base = read_utf8(self.ws / "CONTEXT.md")
        safe_code = (
            base
            + "\n```markdown\n[ignored1](nope1.md)\n```\n"
            + "\n~~~md\n[ignored2](nope2.md)\n~~~\n"
            + "\nInline `[ignored3](nope3.md)` and `<!--` stay safe.\n"
            + "\n<!--\n[ignored4](nope4.md)\n```\n-->\n"
        )
        write_utf8(self.ws / "CONTEXT.md", safe_code)
        res_ok = run_cli("audit", "--dir", str(self.ws), "--strict")
        self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)

        write_utf8(self.ws / "CONTEXT.md", safe_code + "\nAfter safe spans: [real-broken](real-missing.md)\n")
        res_fail = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res_fail.returncode, 1)
        self.assertIn("real-missing.md", res_fail.stdout)

    def test_audit_status_consistency_checks(self) -> None:
        self.init_clean(self.ws, "--preset", "research", "--lang", "en")
        st_path = self.ws / "STATUS.md"
        orig = read_utf8(st_path)

        write_utf8(st_path, orig.replace("`01-scope`", "`99-ghost`", 1))
        self.assertEqual(run_cli("audit", "--dir", str(self.ws)).returncode, 1)

        write_utf8(
            st_path,
            orig.replace(
                "[stages/01-scope/CONTEXT.md](stages/01-scope/CONTEXT.md)",
                "[stages/02-sources/CONTEXT.md](stages/02-sources/CONTEXT.md)",
            ),
        )
        self.assertEqual(run_cli("audit", "--dir", str(self.ws)).returncode, 1)

        write_utf8(st_path, orig.replace("`in-progress`", "`completed`"))
        res_comp = run_cli("audit", "--dir", str(self.ws), "--strict")
        self.assertEqual(res_comp.returncode, 1)
        self.assertIn("Working status 'completed'", res_comp.stderr)

        write_utf8(st_path, orig.replace(sw.STAGE_PROGRESS_END_MARKER, ""))
        self.assertEqual(run_cli("audit", "--dir", str(self.ws)).returncode, 1)

    def test_audit_status_anti_ghost_progress_enforcement(self) -> None:
        self.init_clean(self.ws, "--preset", "research", "--lang", "en")
        st_path = self.ws / "STATUS.md"
        orig = read_utf8(st_path)

        write_utf8(st_path, orig.replace("- [ ] `01-scope`", "- [x] `01-scope`"))
        res_empty_out = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res_empty_out.returncode, 1)
        self.assertIn("ghost progress", res_empty_out.stdout)

        write_utf8(st_path, orig + "\n- [x] `99-nope`\n")
        self.assertEqual(run_cli("audit", "--dir", str(self.ws)).returncode, 1)

        write_utf8(st_path, orig.replace("- [ ] `01-scope`", "- [x] `01-scope`"))
        write_utf8(self.ws / "stages" / "01-scope" / "outputs" / "scope.md", "# Done\n")
        res_pass = run_cli("audit", "--dir", str(self.ws), "--strict")
        self.assertEqual(res_pass.returncode, 0, res_pass.stdout + res_pass.stderr)

    def test_audit_status_ignores_comments_but_keeps_backticks_across_unclosed(self) -> None:
        self.init_clean(self.ws, "--preset", "general", "--lang", "en")
        st_path = self.ws / "STATUS.md"
        orig = read_utf8(st_path)
        write_utf8(
            st_path,
            f"<!-- - Active stage: `99-fake` -->\nStray `unclosed note\n\n{orig}",
        )
        res = run_cli("audit", "--dir", str(self.ws), "--strict")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def test_audit_stage_contract_requires_four_distinct_headings(self) -> None:
        self.init_clean(self.ws, "--preset", "general", "--lang", "en")
        s1 = self.ws / "stages" / "01-intake" / "CONTEXT.md"

        write_utf8(
            s1,
            "# Stage 01\n\n## Inputs / Outputs / Quality Gate / Handoff\n\n- combined\n",
        )
        res = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res.returncode, 1)
        self.assertIn("separate '##' headings", res.stdout)

        s1.unlink()
        self.assertEqual(run_cli("audit", "--dir", str(self.ws)).returncode, 1)

    def test_audit_inspects_workspace_meta_and_stage_outputs_md(self) -> None:
        self.init_clean(self.ws, "--preset", "general", "--lang", "en")
        write_utf8(self.ws / "_workspace" / "notes.md", "[broken-meta](no-such-file.md)\n")
        res_meta = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res_meta.returncode, 1)
        self.assertIn("no-such-file.md", res_meta.stdout)

        (self.ws / "_workspace" / "notes.md").unlink()
        write_utf8(self.ws / "stages" / "01-intake" / "outputs" / "draft.md", "[broken-out](missing.md)\n")
        res_out = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res_out.returncode, 1)
        self.assertIn("missing.md", res_out.stdout)

    def test_audit_corrupted_stages_markers_and_orphan_stage_warning(self) -> None:
        self.init_clean(self.ws, "--preset", "general", "--lang", "en")
        write_utf8(
            self.ws / "CONTEXT.md",
            read_utf8(self.ws / "CONTEXT.md").replace(sw.STAGES_END_MARKER, ""),
        )
        res_corrupt = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res_corrupt.returncode, 1)
        self.assertIn("STAGES START", res_corrupt.stdout)

        self.init_clean(self.ws, "--preset", "general", "--lang", "en", "--force")
        orphan = self.ws / "stages" / "99-orphan"
        orphan.mkdir()
        write_utf8(orphan / "CONTEXT.md", read_utf8(self.ws / "stages" / "01-intake" / "CONTEXT.md"))
        res_strict = run_cli("audit", "--dir", str(self.ws), "--strict")
        self.assertEqual(res_strict.returncode, 1)
        self.assertIn("99-orphan", res_strict.stderr)

    def test_audit_bilingual_l0_detection_with_lone_foreign_noun(self) -> None:
        self.init_clean(self.ws, "--lang", "en", "--name", "测试项目", "--goal", "Evaluate tools")
        self.assertEqual(
            run_cli("link", "--dir", str(self.ws), "--tools", "claude,agents", "--strict").returncode,
            0,
        )
        self.assertIn("Workspace Navigation", read_utf8(self.ws / "AGENTS.md"))
        aud = run_cli("audit", "--dir", str(self.ws), "--strict")
        self.assertEqual(aud.returncode, 0, aud.stdout + aud.stderr)

    def test_audit_detects_pointer_drift_and_mdc_always_apply_false(self) -> None:
        self.init_clean(self.ws, "--lang", "en")
        self.assertEqual(run_cli("link", "--dir", str(self.ws), "--tools", "agents,cursor", "--strict").returncode, 0)

        agents_file = self.ws / "AGENTS.md"
        orig_agents = read_utf8(agents_file)
        write_utf8(agents_file, orig_agents.replace("[STATUS.md](STATUS.md)", "[CONTEXT.md](CONTEXT.md)"))
        res_drift = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res_drift.returncode, 1)
        self.assertIn("out of sync", res_drift.stdout)

        write_utf8(agents_file, orig_agents)
        mdc_file = self.ws / ".cursor" / "rules" / "workspace-context.mdc"
        write_utf8(mdc_file, read_utf8(mdc_file).replace("alwaysApply: true", "alwaysApply: false"))
        res_mdc = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res_mdc.returncode, 1)
        self.assertIn("alwaysApply: true", res_mdc.stdout)

    def test_audit_tools_flag_checks_specific_files_and_unmanaged_warnings(self) -> None:
        self.init_clean(self.ws, "--preset", "knowledge", "--lang", "en")
        write_utf8(self.ws / "AGENTS.md", "# manual only\n")
        res = run_cli("audit", "--dir", str(self.ws), "--tools", "agents,claude", "--strict")
        self.assertEqual(res.returncode, 1)
        self.assertIn("no managed workspace pointer block", res.stderr)
        self.assertIn("does not exist", res.stderr)

        self.assertEqual(run_cli("audit", "--dir", str(self.ws), "--tools", "bogus").returncode, 1)
        self.assertEqual(run_cli("audit", "--dir", str(self.ws), "--tools", "  ").returncode, 1)

    def test_audit_exact_pass_counts_budgets_and_negative_args(self) -> None:
        self.init_clean(self.ws, "--preset", "research", "--lang", "en")
        self.assertEqual(run_cli("link", "--dir", str(self.ws), "--tools", "agents,claude", "--strict").returncode, 0)
        write_utf8(self.ws / "stages" / "01-scope" / "outputs" / "a.md", "# Output\n")

        res = run_cli("audit", "--dir", str(self.ws), "--strict")
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertIn("Audited 9 workspace file(s) and 2 tool pointer file(s)", res.stdout)

        self.assertEqual(
            run_cli("audit", "--dir", str(self.ws), "--strict", "--max-l0-lines", "5").returncode, 1
        )
        self.assertEqual(
            run_cli("audit", "--dir", str(self.ws), "--strict", "--max-stage-lines", "5").returncode, 1
        )
        self.assertEqual(
            run_cli("audit", "--dir", str(self.ws), "--strict", "--max-tokens", "10").returncode, 1
        )
        self.assertEqual(run_cli("audit", "--dir", str(self.ws), "--max-tokens", "-1").returncode, 2)

    def test_audit_missing_dir_and_empty_workspace_warnings(self) -> None:
        self.assertEqual(run_cli("audit", "--dir", str(self.ws / "nonexistent")).returncode, 2)
        res_empty = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res_empty.returncode, 1)
        self.assertIn("CONTEXT.md not found", res_empty.stdout)


class TestSecurityIOAndPlatform(WorkspaceTestCase):
    def test_resolve_within_blocks_null_byte_windows_drive_and_traversal(self) -> None:
        for bad in ("a\x00b", "C:foo", "D:/bar.md", "\\rooted\\path", "../escape.md"):
            with self.subTest(bad=bad):
                with self.assertRaises(sw.WorkspaceIOError):
                    sw.resolve_within(self.ws, bad, "--test")

    def test_resolve_within_blocks_symlink_escape_and_loop(self) -> None:
        outside = Path(tempfile.mkdtemp()).resolve()
        try:
            write_utf8(outside / "secret.txt", "secret\n")
            self.make_symlink(self.ws / "escape.md", outside / "secret.txt")
            with self.assertRaises(sw.WorkspaceIOError):
                sw.resolve_within(self.ws, "escape.md", "--test")

            self.make_symlink(self.ws / "dangling_escape.md", os.path.join("..", "outside_dangling.txt"))
            with self.assertRaises(sw.WorkspaceIOError) as ctx_err:
                sw.resolve_within(self.ws, "dangling_escape.md", "--test")
            self.assertIn("outside", str(ctx_err.exception))

            a = self.ws / "loop_a"
            b = self.ws / "loop_b"
            self.make_symlink(a, b)
            self.make_symlink(b, a)
            with self.assertRaises(sw.WorkspaceIOError):
                sw.resolve_within(self.ws, "loop_a", "--test")
        finally:
            shutil.rmtree(outside, ignore_errors=True)

    def test_non_utf8_file_exits_2_cleanly(self) -> None:
        self.init_clean(self.ws)
        (self.ws / "CONTEXT.md").write_bytes(b"\xff\xfe\x00bad")
        res = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res.returncode, 2)
        self.assertIn("[ERROR]", res.stderr)

    def test_permission_error_chmod_000_exits_2_cleanly(self) -> None:
        if os.name == "nt" or (hasattr(os, "geteuid") and os.geteuid() == 0):
            self.skipTest("chmod 000 permission test requires non-root POSIX environment")
        self.init_clean(self.ws)
        ctx = self.ws / "CONTEXT.md"
        os.chmod(ctx, 0)
        try:
            res = run_cli("audit", "--dir", str(self.ws))
            self.assertEqual(res.returncode, 2)
            self.assertIn("[ERROR]", res.stderr)
        finally:
            os.chmod(ctx, stat.S_IRUSR | stat.S_IWUSR)

        locked_dir = self.ws / "locked"
        locked_dir.mkdir()
        os.chmod(locked_dir, 0)
        try:
            res_inv = run_cli("inventory", "--dir", str(locked_dir))
            self.assertEqual(res_inv.returncode, 2)
            self.assertIn("[ERROR]", res_inv.stderr)
        finally:
            os.chmod(locked_dir, stat.S_IRWXU)

    def test_write_text_normalises_crlf_and_strips_bom(self) -> None:
        out = self.ws / "crlf.md"
        sw.write_text(out, "a\r\nb\rc\r\n")
        raw = out.read_bytes()
        self.assertEqual(raw, b"a\nb\nc\n")
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))

    def test_unknown_cli_subcommand_exits_2(self) -> None:
        res = run_cli("bogus-cmd")
        self.assertEqual(res.returncode, 2)

    def test_missing_dir_returns_exit_2_across_inventory_link_and_unlink(self) -> None:
        missing = str(self.ws / "no_such_dir")
        self.assertEqual(run_cli("inventory", "--dir", missing).returncode, 2)
        self.assertEqual(run_cli("link", "--dir", missing, "--tools", "agents").returncode, 2)
        self.assertEqual(run_cli("unlink", "--dir", missing, "--tools", "agents").returncode, 2)


class TestDocsAndRepoContracts(unittest.TestCase):
    def test_pyproject_version_matches_skill_md_and_pytest_list(self) -> None:
        pyproject_text = read_utf8(SKILL_ROOT / "pyproject.toml")
        m_py = re.search(r'(?m)^version\s*=\s*"([^"]+)"', pyproject_text)
        self.assertIsNotNone(m_py)
        self.assertRegex(pyproject_text, r'(?m)^python_files\s*=\s*\["test_\*\.py"\]')

        skill_text = read_utf8(SKILL_ROOT / "SKILL.md")
        m_sk = re.search(r'(?m)^\s*version:\s*"?([0-9]+\.[0-9]+\.[0-9]+)"?\s*$', skill_text)
        self.assertIsNotNone(m_sk)
        self.assertEqual(m_py.group(1), m_sk.group(1))
        self.assertEqual(m_py.group(1), "0.3.1")

    def test_skill_md_documents_cli_flags_exit_codes_and_no_hardcoded_install_prefix(self) -> None:
        skill_text = read_utf8(SKILL_ROOT / "SKILL.md")
        self.assertNotIn("skills/workspace-architect/scripts/", skill_text)
        self.assertIn("scripts/scaffold_workspace.py", skill_text)
        self.assertTrue((SKILL_ROOT / "scripts" / "scaffold_workspace.py").is_file())
        for token in (
            "--deliverable",
            "--audience",
            "--json",
            "--active-only",
            "--fail-if-empty",
            "--max-l0-lines",
            "--max-stage-lines",
            "--max-tokens",
            "--lang",
            "--force",
            "`0`",
            "`1`",
            "`2`",
        ):
            self.assertIn(token, skill_text, f"SKILL.md missing {token}")

    def test_all_repo_files_utf8_no_bom_lf_no_emojis(self) -> None:
        emoji_re = re.compile(
            "[\U0001f300-\U0001faff\U00002600-\U000027bf\U0001f000-\U0001f02f]"
        )
        for path in SKILL_ROOT.rglob("*"):
            if ".git" in path.parts or "__pycache__" in path.parts or ".pytest_cache" in path.parts:
                continue
            if not path.is_file():
                continue
            raw = path.read_bytes()
            self.assertFalse(raw.startswith(b"\xef\xbb\xbf"), f"BOM found: {path}")
            self.assertNotIn(b"\r", raw, f"CR found: {path}")
            text = raw.decode("utf-8")
            self.assertIsNone(emoji_re.search(text), f"Emoji found in {path}")

    def test_python_3_9_ast_compatibility(self) -> None:
        for py_file in (SCRIPT_PATH, Path(__file__).resolve()):
            ast.parse(read_utf8(py_file), filename=str(py_file), feature_version=(3, 9))

    def test_readme_toc_anchors_resolve_to_actual_headings(self) -> None:
        for name, toc_heading in (("README.md", "## 目录"), ("README.en.md", "## Table of Contents")):
            with self.subTest(doc=name):
                text = read_utf8(SKILL_ROOT / name)
                headings = re.findall(r"(?m)^#{1,6}[ \t]+(.+?)[ \t]*$", text)
                anchors = {_github_anchor_slug(h) for h in headings}
                toc_start = text.index(toc_heading)
                toc_end = text.index("\n---", toc_start)
                toc_block = text[toc_start:toc_end]
                links = re.findall(r"\[[^\]]+\]\(#([^)]+)\)", toc_block)
                self.assertGreater(len(links), 5)
                for link in links:
                    self.assertIn(link, anchors, f"{name}: broken TOC anchor #{link}")

    def test_readme_topology_trees_match_actual_references_and_templates(self) -> None:
        expected_refs = {p.name for p in (SKILL_ROOT / "references").glob("*.md")}
        expected_tpls = {p.name for p in (SKILL_ROOT / "assets" / "templates").glob("*.md")}
        for name in ("README.md", "README.en.md"):
            with self.subTest(doc=name):
                text = read_utf8(SKILL_ROOT / name)
                for m in expected_refs | expected_tpls:
                    self.assertIn(m, text, f"{name} topology missing {m}")
                m_tree = re.search(r"workspace-architect/\n(.*?)\n```", text, flags=re.DOTALL)
                self.assertIsNotNone(m_tree)
                tree = m_tree.group(1)
                listed_md = set(re.findall(r"([A-Za-z0-9_.-]+\.md)", tree))
                self.assertTrue(expected_refs.issubset(listed_md))
                self.assertTrue(expected_tpls.issubset(listed_md))

    def test_documented_tools_flags_stay_narrow(self) -> None:
        files = [
            SKILL_ROOT / "SKILL.md",
            SKILL_ROOT / "README.md",
            SKILL_ROOT / "README.en.md",
            *(SKILL_ROOT / "references").glob("*.md"),
        ]
        for path in files:
            text = read_utf8(path)
            for match in re.finditer(r'--tools[=\s]+(?:"([^"]+)"|\'([^\']+)\'|([^\s`\)]+))', text):
                val = match.group(1) or match.group(2) or match.group(3)
                keys = [k.strip() for k in val.split(",") if k.strip()]
                self.assertLessEqual(
                    len(keys),
                    3,
                    f"{path.name}: --tools example '{val}' exceeds 3 narrow tools",
                )

    def test_market_research_example_passes_strict_audit(self) -> None:
        example_dir = SKILL_ROOT / "examples" / "market-research"
        self.assertTrue(example_dir.is_dir())
        res = run_cli("audit", "--dir", str(example_dir), "--strict")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)


class TestAlignedAutoDetectAndDomesticAgents(WorkspaceTestCase):
    """Coverage for project-architect auto-detect alignment, 15 tools, domestic agents, aliases, and Qoder frontmatter."""

    def test_registry_integrity_all_15_targets_and_aliases(self) -> None:
        expected_targets = {
            "agents",
            "claude",
            "copilot",
            "gemini",
            "cursor",
            "windsurf",
            "trae",
            "cline",
            "continue",
            "codebuddy",
            "qoder",
            "qwen",
            "lingma",
            "comate",
            "iflow",
        }
        self.assertEqual(set(sw.TOOL_TARGET_MAP.keys()), expected_targets)
        self.assertEqual(set(sw.TOOL_SIGNATURES.keys()), expected_targets)
        self.assertEqual(set(sw.ACTIVE_AGENT_INDICATORS.keys()), expected_targets)
        for key in sw.ACTIVE_AGENT_PROCESS_PATTERNS:
            self.assertIn(key, sw.TOOL_TARGET_MAP)
        for target in sw.IDE_TERMINAL_TARGET_MAP.values():
            self.assertIn(target, sw.TOOL_TARGET_MAP)
        for alias, canonical in sw.TOOL_ALIASES.items():
            self.assertIn(canonical, sw.TOOL_TARGET_MAP)
            self.assertNotIn(alias, sw.TOOL_TARGET_MAP)

    def test_explicit_override_env_vars_short_circuit_none_and_aliases(self) -> None:
        for var in ("ACTIVE_AGENT", "CURRENT_AGENT", "AGENT_TOOL"):
            with self.subTest(var=var):
                found = sw.detect_active_agents({var: "trae", "CLAUDE_CODE": "1", "CURSOR_AGENT": "1"})
                self.assertEqual(len(found), 1)
                self.assertEqual(found[0][0], "trae")
                self.assertIn(var, found[0][1])

        self.assertEqual(
            sw.detect_active_agents({"ACTIVE_AGENT": "none", "CLAUDE_CODE": "1"}),
            [],
        )
        self.assertEqual(
            sw.detect_active_agent({"ACTIVE_AGENT": "none", "CLAUDE_CODE": "1"})[0],
            None,
        )

        for alias, expected in (
            ("workbuddy", "codebuddy"),
            ("doubao", "agents"),
            ("doubao-work", "agents"),
            ("qwen-go", "agents"),
            ("qwengo", "agents"),
            ("qwenwork", "agents"),
            ("kimi", "agents"),
        ):
            with self.subTest(alias=alias):
                primary, reason = sw.detect_active_agent({"ACTIVE_AGENT": alias})
                self.assertEqual(primary, expected)
                self.assertIn(alias, reason)

    def test_env_terminal_askpass_and_anchored_process_detection(self) -> None:
        env_cases = (
            ({"WINDSURF_AGENT": "1"}, "windsurf"),
            ({"TRAE_AGENT": "1"}, "trae"),
            ({"CLINE_AGENT": "1"}, "cline"),
            ({"ROO_CODE_AGENT": "1"}, "cline"),
            ({"CONTINUE_AGENT": "1"}, "continue"),
            ({"GITHUB_COPILOT": "1"}, "copilot"),
            ({"CODEBUDDY_AGENT": "1"}, "codebuddy"),
            ({"WORKBUDDY_AGENT": "1"}, "codebuddy"),
            ({"QODER_AGENT": "1"}, "qoder"),
            ({"QWEN_CODE": "1"}, "qwen"),
            ({"LINGMA_AGENT": "1"}, "lingma"),
            ({"COMATE_AGENT": "1"}, "comate"),
            ({"BAIDU_COMATE": "1"}, "comate"),
            ({"IFLOW_CLI": "1"}, "iflow"),
            ({"KIMI_CODE": "1"}, "agents"),
            ({"DOUBAO_WORK": "1"}, "agents"),
            ({"QWEN_GO": "1"}, "agents"),
            ({"QWENWORK_AGENT": "1"}, "agents"),
        )
        for env_map, expected in env_cases:
            with self.subTest(env=env_map):
                found = [a for a, _ in sw.detect_active_agents(env_map)]
                self.assertEqual(found, [expected])

        # Falsy 'none' must also be ignored
        self.assertEqual(sw.detect_active_agents({"CLAUDE_CODE": "none", "QODER_AGENT": "NONE"}), [])

        # Terminal emulator & askpass across all 8 IDE entries
        for term, expected in (
            ("cursor", "cursor"),
            ("windsurf", "windsurf"),
            ("trae", "trae"),
            ("qoder", "qoder"),
            ("codebuddy", "codebuddy"),
            ("workbuddy", "codebuddy"),
            ("lingma", "lingma"),
            ("comate", "comate"),
        ):
            with self.subTest(ide=term):
                self.assertEqual(
                    [a for a, _ in sw.detect_active_agents({"TERMINAL_EMULATOR": term})],
                    [expected],
                )
                self.assertEqual(
                    [
                        a
                        for a, _ in sw.detect_active_agents(
                            {"VSCODE_GIT_ASKPASS_MAIN": f"/Applications/{term}.app/Contents/askpass.sh"}
                        )
                    ],
                    [expected],
                )

        # Anchored process patterns (including qwen vs qwen-go and rejecting false substrings)
        proc_cases = (
            ("windsurf-helper", ["windsurf"]),
            ("trae", ["trae"]),
            ("cline-cli", ["cline"]),
            ("workbuddy-cli", ["codebuddy"]),
            ("codebuddy", ["codebuddy"]),
            ("qoder", ["qoder"]),
            ("qwen-code", ["qwen"]),
            ("qwen", ["qwen"]),
            ("qwen-go", ["agents"]),
            ("qwengo", ["agents"]),
            ("qwenwork", ["agents"]),
            ("lingma-helper", ["lingma"]),
            ("comate", ["comate"]),
            ("iflow", ["iflow"]),
            ("kimi-cli", ["agents"]),
            ("doubao-work", ["agents"]),
            ("mycursor_helper", []),
            ("traeger", []),
        )
        for proc_name, expected in proc_cases:
            with self.subTest(proc=proc_name):
                found = [a for a, _ in sw.detect_active_agents({}, proc_names=["bash", proc_name])]
                self.assertEqual(found, expected)

    def test_on_disk_signatures_for_all_new_international_and_domestic_tools(self) -> None:
        dir_cases = (
            (".windsurf", "windsurf"),
            (".trae", "trae"),
            (".cline", "cline"),
            (".continue", "continue"),
            (".codebuddy", "codebuddy"),
            (".workbuddy", "codebuddy"),
            (".qoder", "qoder"),
            (".qwen", "qwen"),
            (".lingma", "lingma"),
            (".comate", "comate"),
            (".iflow", "iflow"),
            (".kimi-code", "agents"),
            (".doubao", "agents"),
            (".qwenwork", "agents"),
        )
        for marker, expected in dir_cases:
            with self.subTest(marker=marker):
                d = self.ws / f"sig_{marker.strip('.')}"
                (d / marker).mkdir(parents=True)
                sigs = sw.detect_tool_signatures(d)
                self.assertIn(expected, sigs)

        file_cases = (
            (".clinerules", "cline"),
            ("CODEBUDDY.md", "codebuddy"),
            ("QWEN.md", "qwen"),
            ("IFLOW.md", "iflow"),
        )
        for fname, expected in file_cases:
            with self.subTest(file=fname):
                d = self.ws / f"fsig_{fname.replace('.', '_')}"
                d.mkdir()
                write_utf8(d / fname, "# local\n")
                self.assertIn(expected, sw.detect_tool_signatures(d))

    def test_all_10_new_tools_link_audit_unlink_round_trip(self) -> None:
        new_tools = (
            "windsurf",
            "trae",
            "cline",
            "continue",
            "codebuddy",
            "qoder",
            "qwen",
            "lingma",
            "comate",
            "iflow",
        )
        res_init = run_cli(
            "init",
            "--dir",
            str(self.ws),
            "--name",
            "cn-workspace",
            "--goal",
            "多工具指针挂载测试",
            "--deliverable",
            "调研报告",
            "--audience",
            "产品团队",
        )
        self.assertEqual(res_init.returncode, 0, res_init.stderr)

        res_link = run_cli("link", "--dir", str(self.ws), "--tools", ",".join(new_tools), "--strict")
        self.assertEqual(res_link.returncode, 0, res_link.stdout + res_link.stderr)

        for key in new_tools:
            dest = self.ws / sw.TOOL_TARGET_MAP[key]
            self.assertTrue(dest.is_file(), f"missing linked file for {key}: {dest}")
            text = read_utf8(dest)
            self.assertIn(sw.WORKSPACE_START_MARKER, text)
            self.assertIn(sw.WORKSPACE_END_MARKER, text)

        # Nested files compute relative ../../CONTEXT.md cleanly
        self.assertIn("[CONTEXT.md](../../CONTEXT.md)", read_utf8(self.ws / ".qoder/rules/workspace-context.md"))
        self.assertIn("[CONTEXT.md](../../CONTEXT.md)", read_utf8(self.ws / ".comate/rules/workspace-context.mdr"))
        self.assertIn("[CONTEXT.md](CONTEXT.md)", read_utf8(self.ws / "CODEBUDDY.md"))

        res_audit = run_cli("audit", "--dir", str(self.ws), "--strict")
        self.assertEqual(res_audit.returncode, 0, res_audit.stdout + res_audit.stderr)

        res_unlink = run_cli("unlink", "--dir", str(self.ws), "--tools", ",".join(new_tools))
        self.assertEqual(res_unlink.returncode, 0, res_unlink.stdout + res_unlink.stderr)

        for key in new_tools:
            self.assertFalse((self.ws / sw.TOOL_TARGET_MAP[key]).exists())
        for pruned in (".windsurf", ".trae", ".continue", ".qoder", ".lingma", ".comate"):
            self.assertFalse((self.ws / pruned).exists())

    def test_qoder_frontmatter_link_audit_and_unlink(self) -> None:
        run_cli(
            "init",
            "--dir",
            str(self.ws),
            "--name",
            "qoder-ws",
            "--goal",
            "Qoder frontmatter check",
            "--deliverable",
            "Brief",
            "--audience",
            "Team",
            "--lang",
            "en",
        )
        qoder_file = self.ws / ".qoder" / "rules" / "workspace-context.md"

        res_link = run_cli("link", "--dir", str(self.ws), "--tools", "qoder", "--strict")
        self.assertEqual(res_link.returncode, 0, res_link.stderr)
        text = read_utf8(qoder_file)
        self.assertTrue(text.startswith("---\ntrigger: always_on\n---\n\n"))

        # Missing/non-always_on trigger fails audit and is upgraded by link preserving extra YAML keys
        write_utf8(qoder_file, "---\ndescription: Custom Qoder rule\ntrigger: manual\n---\n\n# User Notes\n")
        res_bad = run_cli("audit", "--dir", str(self.ws), "--tools", "qoder")
        self.assertEqual(res_bad.returncode, 1)
        self.assertIn("trigger: always_on", res_bad.stdout)

        res_fix = run_cli("link", "--dir", str(self.ws), "--tools", "qoder", "--strict")
        self.assertEqual(res_fix.returncode, 0, res_fix.stderr)
        fixed = read_utf8(qoder_file)
        self.assertIn("description: Custom Qoder rule", fixed)
        self.assertIn("trigger: always_on", fixed)
        self.assertIn("# User Notes", fixed)

        res_ok = run_cli("audit", "--dir", str(self.ws), "--tools", "qoder", "--strict")
        self.assertEqual(res_ok.returncode, 0, res_ok.stdout + res_ok.stderr)

        # Unlink with user content keeps file; pure-frontmatter file is removed and .qoder/ pruned
        run_cli("unlink", "--dir", str(self.ws), "--tools", "qoder")
        self.assertTrue(qoder_file.is_file())
        self.assertIn("# User Notes", read_utf8(qoder_file))

        qoder_file.unlink()
        run_cli("link", "--dir", str(self.ws), "--tools", "qoder", "--strict")
        run_cli("unlink", "--dir", str(self.ws), "--tools", "qoder")
        self.assertFalse(qoder_file.exists())
        self.assertFalse((self.ws / ".qoder").exists())

    def test_aliases_in_link_unlink_audit_and_symmetric_current(self) -> None:
        run_cli(
            "init",
            "--dir",
            str(self.ws),
            "--name",
            "alias-ws",
            "--goal",
            "Alias test",
            "--deliverable",
            "Memo",
            "--audience",
            "Ops",
            "--lang",
            "en",
        )
        res_link = run_cli(
            "link",
            "--dir",
            str(self.ws),
            "--tools",
            "workbuddy,doubao,qwen-go",
            "--strict",
        )
        self.assertEqual(res_link.returncode, 0, res_link.stdout + res_link.stderr)
        self.assertTrue((self.ws / "CODEBUDDY.md").is_file())
        self.assertTrue((self.ws / "AGENTS.md").is_file())
        self.assertFalse((self.ws / "WORKBUDDY.md").exists())
        self.assertFalse((self.ws / "DOUBAO.md").exists())

        res_aud = run_cli("audit", "--dir", str(self.ws), "--tools", "workbuddy,kimi", "--strict")
        self.assertEqual(res_aud.returncode, 0, res_aud.stdout + res_aud.stderr)

        # Symmetric --tools current via ACTIVE_AGENT=workbuddy unlinks CODEBUDDY.md without touching AGENTS.md
        res_cur_unlink = run_cli(
            "unlink",
            "--dir",
            str(self.ws),
            "--tools",
            "current",
            env_overrides={"ACTIVE_AGENT": "workbuddy"},
        )
        self.assertEqual(res_cur_unlink.returncode, 0, res_cur_unlink.stderr)
        self.assertFalse((self.ws / "CODEBUDDY.md").exists())
        self.assertTrue((self.ws / "AGENTS.md").is_file())


class TestAuditRound2Regressions(WorkspaceTestCase):
    """Regression tests for the v0.3.1 adversarial audit fixes."""

    def test_multiline_html_comment_does_not_swallow_later_broken_link(self) -> None:
        self.init_clean(self.ws)
        ctx = self.ws / "CONTEXT.md"
        write_utf8(ctx, read_utf8(ctx) + "\n<!-- a\nmultiline -->\n\n[bad](missing-file.md)\n")
        res = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)

    def test_at_mention_is_not_an_import_but_mdr_is(self) -> None:
        self.assertIsNone(sw._AT_IMPORT_RE.search("@john.doe"))
        self.assertIsNotNone(sw._AT_IMPORT_RE.search("@rules/x.mdr"))
        self.assertIsNotNone(sw._AT_IMPORT_RE.search("@CONTEXT.md"))

    def test_qwen_go_and_work_process_names_map_to_agents(self) -> None:
        for name in ("qwen_go", "qwen-work", "qwen_work"):
            found = sw.detect_active_agents(env=clean_env(), proc_names=[name])
            self.assertEqual([k for k, _ in found], ["agents"], name)

    def test_askpass_new_negatives_and_positives(self) -> None:
        for bad in (
            "/home/cursor/vscode/askpass.sh",
            "/opt/cursor-theme/askpass.sh",
            "/users/alice-cursor.exe",
        ):
            self.assertEqual(sw.detect_active_agents(env=clean_env(VSCODE_GIT_ASKPASS_MAIN=bad)), [], bad)
        for good in (
            "/usr/share/cursor/resources/app/askpass.sh",
            "/snap/cursor/current/resources/app/askpass.sh",
            "C:\\Program Files\\Cursor\\Cursor.exe",
        ):
            found = sw.detect_active_agents(env=clean_env(VSCODE_GIT_ASKPASS_MAIN=good))
            self.assertEqual([k for k, _ in found], ["cursor"], good)

    def test_qoder_always_on_frontmatter_edge_cases(self) -> None:
        out = sw._ensure_qoder_frontmatter("---\n---\nbody\n")
        self.assertTrue(sw._has_valid_qoder_frontmatter(out))
        out2 = sw._ensure_qoder_frontmatter('---\ntrigger: "always_on" # keep\n---\nbody\n')
        self.assertIn("# keep", out2)
        self.assertTrue(sw._has_valid_qoder_frontmatter(out2))
        self.assertTrue(sw._has_valid_qoder_frontmatter("---\nalwaysApply: true\n---\nbody\n"))
        # Duplicate keys: last wins; ensure_qoder_frontmatter normalises cleanly
        out3 = sw._ensure_qoder_frontmatter("---\ntrigger: manual\ntrigger: always_on\n---\nbody\n")
        self.assertTrue(sw._has_valid_qoder_frontmatter(out3))
        self.assertEqual(out3.count("trigger:"), 1)

    def test_qoder_unlink_preserves_custom_frontmatter_and_strips_pure_always_apply(self) -> None:
        self.init_clean(self.ws)
        qpath = self.ws / ".qoder" / "rules" / "workspace-context.md"
        # Case 1: pure alwaysApply: true + managed block -> unlinking deletes file cleanly
        write_utf8(qpath, "---\nalwaysApply: true\n---\n")
        res_link = run_cli("link", "--dir", str(self.ws), "--tools", "qoder")
        self.assertEqual(res_link.returncode, 0, res_link.stderr)
        res_aud = run_cli("audit", "--dir", str(self.ws), "--tools", "qoder", "--strict")
        self.assertEqual(res_aud.returncode, 0, res_aud.stdout + res_aud.stderr)
        res_un = run_cli("unlink", "--dir", str(self.ws), "--tools", "qoder")
        self.assertEqual(res_un.returncode, 0, res_un.stderr)
        self.assertFalse(qpath.exists())

        # Case 2: custom frontmatter only (description + trigger) -> preserved after unlink
        write_utf8(qpath, "---\ndescription: Custom team Qoder rule\ntrigger: always_on\n---\n")
        res_link2 = run_cli("link", "--dir", str(self.ws), "--tools", "qoder")
        self.assertEqual(res_link2.returncode, 0, res_link2.stderr)
        res_un2 = run_cli("unlink", "--dir", str(self.ws), "--tools", "qoder")
        self.assertEqual(res_un2.returncode, 0, res_un2.stderr)
        self.assertTrue(qpath.is_file())
        self.assertIn("Custom team Qoder rule", read_utf8(qpath))

    def test_dry_run_byte_accuracy_for_qoder_and_comate(self) -> None:
        self.init_clean(self.ws)
        res_dry = run_cli("link", "--dir", str(self.ws), "--tools", "qoder,comate", "--dry-run")
        self.assertEqual(res_dry.returncode, 0, res_dry.stderr)
        matches = dict(re.findall(r"would create .*?([a-z0-9._/-]+\.mdr?) \(0 -> (\d+) bytes", res_dry.stdout))
        self.assertTrue(matches, res_dry.stdout)

        res_apply = run_cli("link", "--dir", str(self.ws), "--tools", "qoder,comate")
        self.assertEqual(res_apply.returncode, 0, res_apply.stderr)
        qbytes = (self.ws / ".qoder" / "rules" / "workspace-context.md").stat().st_size
        cbytes = (self.ws / ".comate" / "rules" / "workspace-context.mdr").stat().st_size
        self.assertIn(str(qbytes), res_dry.stdout)
        self.assertIn(str(cbytes), res_dry.stdout)

    def test_inventory_recognizes_domestic_agent_files(self) -> None:
        self.init_clean(self.ws)
        for rel in (
            "CODEBUDDY.md",
            ".qoder/rules/workspace-context.md",
            "QWEN.md",
            ".lingma/rules/workspace-context.md",
            ".comate/rules/workspace-context.mdr",
            "IFLOW.md",
        ):
            write_utf8(self.ws / rel, "# rule\n")
        for d in (".workbuddy", ".kimi-code", ".doubao", ".qwenwork"):
            (self.ws / d).mkdir(parents=True, exist_ok=True)
        res = run_cli("inventory", "--dir", str(self.ws), "--json")
        self.assertEqual(res.returncode, 0, res.stderr)
        data = json.loads(res.stdout)
        tools_found = {entry["tool"] for entry in data["tool_files"]}
        self.assertTrue({"codebuddy", "qoder", "qwen", "lingma", "comate", "iflow"}.issubset(tools_found))
        on_disk = data["on_disk_tools"]
        for expected in ("codebuddy", "qoder", "qwen", "lingma", "comate", "iflow", "agents"):
            self.assertIn(expected, on_disk)

    def test_detect_active_only_with_alias_override(self) -> None:
        res1 = run_cli("detect", "--dir", str(self.ws), "--active-only", env_overrides={"ACTIVE_AGENT": "workbuddy"})
        self.assertEqual(res1.returncode, 0)
        self.assertEqual(res1.stdout.strip(), "codebuddy")
        res2 = run_cli("detect", "--dir", str(self.ws), "--active-only", env_overrides={"ACTIVE_AGENT": "kimi"})
        self.assertEqual(res2.returncode, 0)
        self.assertEqual(res2.stdout.strip(), "agents")

    def test_add_stage_notice_only_for_new_stage_and_prior_stage_order(self) -> None:
        self.init_clean(self.ws, "--preset", "research")
        res1 = run_cli("add-stage", "--dir", str(self.ws), "--name", "05-review")
        self.assertEqual(res1.returncode, 0, res1.stderr)
        self.assertIn("[NOTICE]", res1.stderr)
        # Re-running add-stage on existing stage is idempotent and does not repeat new-stage handoff notice
        res2 = run_cli("add-stage", "--dir", str(self.ws), "--name", "05-review")
        self.assertEqual(res2.returncode, 0, res2.stderr)
        self.assertNotIn("[NOTICE]", res2.stderr)

    def test_leaf_file_signatures_detect_tools(self) -> None:
        leaf = self.ws / ".windsurf" / "rules" / "workspace-context.md"
        write_utf8(leaf, "x\n")
        self.assertIn("windsurf", sw.detect_tool_signatures(self.ws))

    def test_unknown_tool_error_lists_aliases(self) -> None:
        self.init_clean(self.ws)
        res = run_cli("link", "--dir", str(self.ws), "--tools", "nope")
        self.assertEqual(res.returncode, 1)
        self.assertIn("aliases", res.stderr + res.stdout)

    def test_unlink_never_deletes_through_symlinked_parent(self) -> None:
        self.init_clean(self.ws)
        real = self.ws / "realdir"
        (real / "rules").mkdir(parents=True)
        victim = real / "rules" / "workspace-context.mdc"
        write_utf8(victim, "keep\n")
        self.make_symlink(self.ws / ".cursor", real, target_is_directory=True)
        run_cli("unlink", "--dir", str(self.ws), "--tools", "cursor")
        self.assertTrue(victim.is_file())
        self.assertTrue(real.is_dir())


class TestReviewFixRegressions(WorkspaceTestCase):
    """Regression tests for the six confirmed findings of the whole-project review."""

    def test_link_regexes_resist_catastrophic_backtracking(self) -> None:
        crafted_dest = "[x](" + "\\a" * 26
        crafted_ref = "[" + "\\a" * 26 + "x"
        start = time.perf_counter()
        self.assertIsNone(sw._MD_LINK_RE.search(crafted_dest))
        self.assertIsNone(sw._REF_DEF_RE.search(crafted_ref))
        self.assertLess(time.perf_counter() - start, 2.0)

    def test_audit_completes_on_crafted_backslash_link(self) -> None:
        self.init_clean(self.ws, "--lang", "en")
        ctx = self.ws / "CONTEXT.md"
        write_utf8(ctx, read_utf8(ctx) + "\n[x](" + "\\a" * 26 + "\n")
        res = subprocess.run(
            [sys.executable, "-B", str(SCRIPT_PATH), "audit", "--dir", str(self.ws)],
            capture_output=True, text=True, encoding="utf-8", env=clean_env(), timeout=30,
        )
        self.assertIn(res.returncode, (0, 1))

    def test_add_stage_mid_insertion_links_real_successor(self) -> None:
        self.init_clean(self.ws, "--stages", "01-alpha,03-gamma", "--lang", "en")
        res = run_cli("add-stage", "--dir", str(self.ws), "--name", "02-beta")
        self.assertEqual(res.returncode, 0, res.stderr)
        beta = read_utf8(self.ws / "stages" / "02-beta" / "CONTEXT.md")
        self.assertIn("../03-gamma/CONTEXT.md", beta)
        self.assertNotIn("Final stage complete", beta)
        self.assertTrue((self.ws / "stages" / "03-gamma").is_dir())

    def test_add_stage_append_at_end_still_marks_final(self) -> None:
        self.init_clean(self.ws, "--stages", "01-alpha", "--lang", "en")
        res = run_cli("add-stage", "--dir", str(self.ws), "--name", "02-beta")
        self.assertEqual(res.returncode, 0, res.stderr)
        beta = read_utf8(self.ws / "stages" / "02-beta" / "CONTEXT.md")
        self.assertIn("Final stage complete", beta)

    def test_add_stage_inherits_structural_language_not_lone_cjk(self) -> None:
        self.init_clean(self.ws, "--lang", "en", "--name", "测试项目", "--goal", "Evaluate tools")
        res = run_cli("add-stage", "--dir", str(self.ws), "--name", "extra")
        self.assertEqual(res.returncode, 0, res.stderr)
        extra = read_utf8(self.ws / "stages" / "05-extra" / "CONTEXT.md")
        self.assertIn("## Inputs", extra)
        self.assertNotIn("## 输入", extra)

    def test_audit_ghost_progress_rejects_empty_subdirectory(self) -> None:
        self.init_clean(self.ws, "--preset", "research", "--lang", "en")
        st = self.ws / "STATUS.md"
        write_utf8(st, read_utf8(st).replace("- [ ] `01-scope`", "- [x] `01-scope`"))
        sub = self.ws / "stages" / "01-scope" / "outputs" / "empty-subdir"
        sub.mkdir()
        res = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res.returncode, 1)
        self.assertIn("ghost progress", res.stdout)
        write_utf8(sub / "note.md", "# Done\n")
        res2 = run_cli("audit", "--dir", str(self.ws))
        self.assertEqual(res2.returncode, 0, res2.stdout + res2.stderr)

    def test_init_rejects_prefix_collision_when_l0_missing(self) -> None:
        self.init_clean(self.ws, "--preset", "research", "--lang", "en")
        (self.ws / "CONTEXT.md").unlink()
        res = run_cli(
            "init", "--dir", str(self.ws), "--preset", "general", "--lang", "en",
            "--deliverable", "X", "--audience", "Y",
        )
        self.assertEqual(res.returncode, 1)
        self.assertIn("collides", res.stderr)
        self.assertFalse((self.ws / "stages" / "01-intake").exists())
        self.assertTrue((self.ws / "stages" / "01-scope").is_dir())

    def test_init_same_preset_rebuilds_missing_l0_without_collision(self) -> None:
        self.init_clean(self.ws, "--preset", "research", "--lang", "en")
        (self.ws / "CONTEXT.md").unlink()
        res = run_cli(
            "init", "--dir", str(self.ws), "--preset", "research", "--lang", "en",
            "--deliverable", "X", "--audience", "Y",
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertTrue((self.ws / "CONTEXT.md").is_file())
        stages = sorted(p.name for p in (self.ws / "stages").iterdir() if p.is_dir())
        self.assertEqual(stages, ["01-scope", "02-sources", "03-synthesis", "04-report"])

    def test_init_succeeds_with_non_utf8_stdout(self) -> None:
        d = self.ws / "enc_ws"
        res = run_cli(
            "init", "--dir", str(d), "--name", "中文工作区", "--goal", "测试目标",
            "--deliverable", "报告", "--audience", "团队",
            env_overrides={"PYTHONIOENCODING": "cp1252"},
        )
        self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
        self.assertTrue((d / "CONTEXT.md").is_file())


if __name__ == "__main__":
    unittest.main()

