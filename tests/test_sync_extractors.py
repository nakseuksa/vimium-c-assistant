import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SYNC_SCRIPT = REPO_ROOT / "tools" / "sync_upstream.py"
SKILL_SCRIPTS = REPO_ROOT / "skills" / "vimium-c" / "scripts"
if str(SKILL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SKILL_SCRIPTS))

from vclib.data_loader import load_data

MOCK_UPSTREAM = Path(__file__).resolve().parent / "fixtures" / "mock_upstream"


class TestSyncExtractors(unittest.TestCase):
    def test_sync_from_local_fixtures(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "data"
            p = subprocess.run(
                [
                    sys.executable,
                    str(SYNC_SCRIPT),
                    "--local-wiki",
                    str(MOCK_UPSTREAM / "wiki"),
                    "--local-repo",
                    str(MOCK_UPSTREAM / "repo"),
                    "--output-dir",
                    str(out_dir),
                    "--min-commands",
                    "3",
                    "--min-wiki",
                    "1",
                    "--min-options",
                    "3",
                ],
                text=True,
                capture_output=True,
            )
            self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
            ds = load_data(out_dir)
            self.assertIn("LinkHints.activate", ds.commands)
            self.assertEqual(ds.commands["removeTab"].zh_desc, "关闭标签页")
            self.assertEqual(ds.commands["removeTab"].en_desc, "Close N tabs")
            self.assertEqual(ds.commands["removeTab"].category, "tabManipulation")
            self.assertEqual(ds.default_mappings["f"], "LinkHints.activate")
            self.assertIn("LinkHints.activateMode", ds.alias_to_command)
            self.assertIn("scrollStepSize", ds.options)
            self.assertEqual(ds.options["scrollStepSize"].default_type, "number")
            self.assertTrue((out_dir / "wiki" / "Home.md").is_file())
            self.assertGreaterEqual(len(ds.wiki_sections), 2)
            headings = [s.heading for s in ds.wiki_sections]
            self.assertNotIn("this comment inside code fence is not a heading", headings)

    def test_sync_threshold_failure_preserves_existing_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "data"
            out_dir.mkdir(parents=True)
            sentinel = out_dir / "metadata.json"
            sentinel.write_text(json.dumps({"sentinel": "keep-me"}), encoding="utf-8")

            p = subprocess.run(
                [
                    sys.executable,
                    str(SYNC_SCRIPT),
                    "--local-wiki",
                    str(MOCK_UPSTREAM / "wiki"),
                    "--local-repo",
                    str(MOCK_UPSTREAM / "repo"),
                    "--output-dir",
                    str(out_dir),
                    "--min-commands",
                    "999",
                    "--min-wiki",
                    "1",
                    "--min-options",
                    "1",
                ],
                text=True,
                capture_output=True,
            )
            self.assertNotEqual(p.returncode, 0)
            self.assertIn("threshold", p.stderr.lower())
            self.assertEqual(json.loads(sentinel.read_text(encoding="utf-8")), {"sentinel": "keep-me"})


if __name__ == "__main__":
    unittest.main()
