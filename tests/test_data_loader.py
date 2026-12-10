import os
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "vimium-c" / "scripts"
if str(SKILL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SKILL_SCRIPTS))

from vclib.data_loader import DataLoadError, load_data, skill_root


class TestDataLoader(unittest.TestCase):
    def test_load_sample_data(self):
        sample_dir = Path(__file__).resolve().parent / "fixtures" / "sample_data"
        ds = load_data(sample_dir)
        self.assertIn("LinkHints.activate", ds.commands)
        self.assertEqual(ds.alias_to_command["LinkHints.activateMode"], "LinkHints.activate")
        self.assertEqual(ds.default_mappings["f"], "LinkHints.activate")
        self.assertIn("map", ds.directives)
        self.assertIn("keyMappings", ds.options)
        self.assertGreaterEqual(len(ds.wiki_sections), 1)

    def test_load_data_independent_of_cwd(self):
        old_cwd = Path.cwd()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                os.chdir(tmp)
                self.assertEqual(
                    skill_root(),
                    Path(__file__).resolve().parents[1] / "skills" / "vimium-c",
                )
        finally:
            os.chdir(old_cwd)

    def test_missing_or_corrupt_data_raises(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(DataLoadError):
                load_data(Path(tmp))
            (Path(tmp) / "metadata.json").write_text("{bad json", encoding="utf-8")
            with self.assertRaises(DataLoadError):
                load_data(Path(tmp))


if __name__ == "__main__":
    unittest.main()
