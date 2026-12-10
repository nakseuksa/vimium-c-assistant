import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "vimium-c" / "scripts"
if str(SKILL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SKILL_SCRIPTS))

from vclib.data_loader import load_data
from vclib.json_ops import PatchRequest, inspect_vimium_json, patch_vimium_json

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SAMPLE_DATA = FIXTURES / "sample_data"
SAMPLE_JSON = FIXTURES / "sample_vimium_c.json"


class TestJsonOps(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data(SAMPLE_DATA)

    def test_inspect_valid_json(self):
        report = inspect_vimium_json(SAMPLE_JSON, self.data)
        self.assertTrue(report.ok)
        self.assertEqual(report.metadata.get("name"), "Vimium C")
        self.assertEqual(report.section_counts["exclusionRules"], 1)
        self.assertEqual(report.section_counts["searchEngines"], 2)

    def test_inspect_accepts_list_key_mappings(self):
        cfg = {
            "name": "Vimium C",
            "keyMappings": ["unmapAll", "map j scrollDown"],
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "list_km.json"
            p.write_text(json.dumps(cfg), encoding="utf-8")
            report = inspect_vimium_json(p, self.data)
            self.assertTrue(report.ok, report.diagnostics)
            self.assertEqual(report.section_counts["keyMappings_lines"], 2)

    def test_inspect_detects_broken_sections(self):
        broken = {
            "name": "Vimium C",
            "unknownSettingFoo": True,
            "keyMappings": "map ,x nonExistentCmd\n",
            "searchEngines": "g: https://google.com/?q=%s\ng: https://dup.com/?q=%s\n",
            "userDefinedCss": ".HUD { color: red;\n",
        }
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "broken.json"
            p.write_text(json.dumps(broken), encoding="utf-8")
            report = inspect_vimium_json(p, self.data)
            self.assertFalse(report.ok)
            codes = [d.code for d in report.diagnostics]
            self.assertIn("UNKNOWN_COMMAND", codes)
            self.assertIn("DUPLICATE_SEARCH_ENGINE", codes)
            self.assertIn("UNBALANCED_CSS_BRACES", codes)
            self.assertIn("UNKNOWN_OPTION_KEY", codes)

    def test_bom_and_unknown_metadata_preserved(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "bom.json"
            out = Path(tmp) / "out.json"
            raw = (
                "\ufeff{\n"
                '  "name": "Vimium C",\n'
                '  "customField": 123,\n'
                '  "keyMappings": "map ,x removeTab\\n"\n'
                "}\n"
            )
            src.write_bytes(raw.encode("utf-8"))
            res = patch_vimium_json(
                src,
                PatchRequest(append_key_mappings="map ,r restoreTab", output_path=out),
                self.data,
            )
            self.assertTrue(res.ok)
            self.assertTrue(res.applied)
            loaded = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(list(loaded.keys()), ["name", "customField", "keyMappings"])
            self.assertEqual(loaded["customField"], 123)
            self.assertIn("map ,r restoreTab", loaded["keyMappings"])

    def test_dry_run_default_non_destructive(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "cfg.json"
            shutil.copy2(SAMPLE_JSON, src)
            before = src.read_text(encoding="utf-8")
            res = patch_vimium_json(
                src,
                PatchRequest(add_exclusions=((":https://docs.google.com/", ""),)),
                self.data,
            )
            self.assertTrue(res.ok)
            self.assertFalse(res.applied)
            self.assertIn("docs.google.com", res.diff)
            self.assertEqual(src.read_text(encoding="utf-8"), before)

    def test_refuses_write_on_keymapping_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "cfg.json"
            out = Path(tmp) / "out.json"
            shutil.copy2(SAMPLE_JSON, src)
            res = patch_vimium_json(
                src,
                PatchRequest(append_key_mappings="map ,x nonExistentCmd", output_path=out),
                self.data,
            )
            self.assertFalse(res.ok)
            self.assertFalse(res.applied)
            self.assertFalse(out.exists())

    def test_in_place_creates_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "cfg.json"
            shutil.copy2(SAMPLE_JSON, src)
            original = src.read_text(encoding="utf-8")
            res = patch_vimium_json(
                src,
                PatchRequest(add_exclusions=((":https://example.com/", "f"),), in_place=True),
                self.data,
            )
            self.assertTrue(res.ok)
            self.assertTrue(res.applied)
            self.assertIsNotNone(res.backup_path)
            bak = Path(res.backup_path)
            self.assertEqual(bak.read_text(encoding="utf-8"), original)
            self.assertIn("example.com", src.read_text(encoding="utf-8"))

    def test_in_place_does_not_clobber_existing_bak(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "cfg.json"
            shutil.copy2(SAMPLE_JSON, src)
            existing_bak = Path(tmp) / "cfg.json.bak"
            existing_bak.write_text("ORIGINAL_BACKUP", encoding="utf-8")
            res = patch_vimium_json(
                src,
                PatchRequest(add_exclusions=((":https://example.com/", ""),), in_place=True),
                self.data,
            )
            self.assertTrue(res.applied)
            self.assertEqual(existing_bak.read_text(encoding="utf-8"), "ORIGINAL_BACKUP")
            self.assertNotEqual(Path(res.backup_path), existing_bak)
            self.assertTrue(Path(res.backup_path).exists())


if __name__ == "__main__":
    unittest.main()
