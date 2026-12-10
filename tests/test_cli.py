import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
CLI_PATH = REPO_ROOT / "skills" / "vimium-c" / "scripts" / "vimium_cli.py"
FIXTURES = Path(__file__).resolve().parent / "fixtures"
SAMPLE_DATA = FIXTURES / "sample_data"
SAMPLE_JSON = FIXTURES / "sample_vimium_c.json"


def run_cli(*args: str, stdin: str | None = None, data_dir: Path | None = SAMPLE_DATA):
    cmd = [sys.executable, str(CLI_PATH)]
    if data_dir is not None:
        cmd.extend(["--data-dir", str(data_dir)])
    cmd.extend(args)
    return subprocess.run(cmd, input=stdin, text=True, capture_output=True)


class TestCli(unittest.TestCase):
    def test_search_text_and_json(self):
        p_text = run_cli("search", "关闭标签页")
        self.assertEqual(p_text.returncode, 0, p_text.stderr)
        self.assertIn("removeTab", p_text.stdout)

        p_json = run_cli("search", "LinkHints", "--format", "json")
        self.assertEqual(p_json.returncode, 0, p_json.stderr)
        payload = json.loads(p_json.stdout)
        self.assertEqual(payload["hits"][0]["title"], "LinkHints.activate")

    def test_command_lookup_and_not_found(self):
        p_ok = run_cli("command", "f", "--format", "json")
        self.assertEqual(p_ok.returncode, 0, p_ok.stderr)
        payload = json.loads(p_ok.stdout)
        self.assertEqual(payload["command"]["name"], "LinkHints.activate")

        p_miss = run_cli("command", "NonExistentCommandXYZ")
        self.assertEqual(p_miss.returncode, 1)

    def test_wiki_slice_and_path_traversal(self):
        p_ok = run_cli("wiki", "Home", "--lines", "1:3")
        self.assertEqual(p_ok.returncode, 0, p_ok.stderr)
        self.assertIn("Vimium C Wiki", p_ok.stdout)

        p_bad = run_cli("wiki", "../../etc/passwd")
        self.assertEqual(p_bad.returncode, 1)

    def test_validate_text_stdin_and_errors(self):
        p_ok = run_cli("validate", "--text", "map ,x removeTab")
        self.assertEqual(p_ok.returncode, 0, p_ok.stderr)

        p_stdin = run_cli("validate", "--stdin", stdin="map ,x removeTab\n")
        self.assertEqual(p_stdin.returncode, 0, p_stdin.stderr)

        p_err = run_cli("validate", "--format", "json", "--text", "map ,x badCmd")
        self.assertEqual(p_err.returncode, 1)
        payload = json.loads(p_err.stdout)
        self.assertFalse(payload["ok"])
        self.assertEqual(payload["error_count"], 1)

    def test_exclusion_and_json_commands(self):
        p_ex = run_cli(
            "test-exclusion",
            "--format",
            "json",
            "--pattern",
            ":https://example.com/",
            "--pass-keys",
            "j k",
            "--url",
            "https://example.com/a",
        )
        self.assertEqual(p_ex.returncode, 0, p_ex.stderr)
        payload = json.loads(p_ex.stdout)
        self.assertTrue(payload["matched"])
        self.assertEqual(payload["mode"], "pass_keys")

        p_ins = run_cli("inspect-json", str(SAMPLE_JSON), "--format", "json")
        self.assertEqual(p_ins.returncode, 0, p_ins.stderr)
        self.assertTrue(json.loads(p_ins.stdout)["ok"])

        p_patch = run_cli(
            "patch-json",
            str(SAMPLE_JSON),
            "--append-key-mappings",
            "map ,r restoreTab",
            "--dry-run",
            "--format",
            "json",
        )
        self.assertEqual(p_patch.returncode, 0, p_patch.stderr)
        patch_payload = json.loads(p_patch.stdout)
        self.assertFalse(patch_payload["applied"])
        self.assertIn("restoreTab", patch_payload["diff"])

    def test_missing_data_dir_returns_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = run_cli("search", "f", data_dir=Path(tmp) / "missing")
            self.assertEqual(p.returncode, 2)
            self.assertIn("DataLoadError", p.stderr)


if __name__ == "__main__":
    unittest.main()
