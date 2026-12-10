import sys
import unittest
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "vimium-c" / "scripts"
if str(SKILL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SKILL_SCRIPTS))

from vclib.data_loader import load_data
from vclib.validator import validate_key_mappings

SAMPLE_DATA = Path(__file__).resolve().parent / "fixtures" / "sample_data"


class TestValidator(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data(SAMPLE_DATA)

    def test_valid_clean_config(self):
        text = "map ,x removeTab\nmap ,f LinkHints.activateMode\n"
        res = validate_key_mappings(text, self.data)
        self.assertTrue(res.ok)
        self.assertEqual(res.error_count, 0)
        self.assertEqual(res.warning_count, 0)

    def test_unknown_command_suggests_closest(self):
        res = validate_key_mappings("map ,x removTab\n", self.data)
        self.assertFalse(res.ok)
        self.assertEqual(res.error_count, 1)
        diag = res.diagnostics[0]
        self.assertEqual(diag.severity, "error")
        self.assertEqual(diag.code, "UNKNOWN_COMMAND")
        self.assertIn("removeTab", diag.suggestion or "")

    def test_prefix_shadowing_custom(self):
        text = "unmapAll\nmap g scrollDown\nmap gg scrollToTop\n"
        res = validate_key_mappings(text, self.data)
        self.assertTrue(res.ok)
        codes = [d.code for d in res.diagnostics]
        self.assertIn("PREFIX_SHADOWING", codes)

    def test_default_override_and_unmap_awareness(self):
        res1 = validate_key_mappings("map f scrollDown\n", self.data)
        self.assertIn("OVERRIDES_DEFAULT", [d.code for d in res1.diagnostics])

        res2 = validate_key_mappings("unmap f\nmap f scrollDown\n", self.data)
        self.assertNotIn("OVERRIDES_DEFAULT", [d.code for d in res2.diagnostics])

        res3 = validate_key_mappings("unmapAll\nmap g scrollDown\n", self.data)
        self.assertNotIn("PREFIX_SHADOWING", [d.code for d in res3.diagnostics])

    def test_duplicate_mapping_warning(self):
        text = "map ,x removeTab\nmap ,x restoreTab\n"
        res = validate_key_mappings(text, self.data)
        self.assertTrue(res.ok)
        self.assertIn("DUPLICATE_MAPPING", [d.code for d in res.diagnostics])

    def test_runkey_options_and_virtual_key_reference(self):
        res_empty = validate_key_mappings("map ,r runKey\n", self.data)
        self.assertFalse(res_empty.ok)
        self.assertIn("RUNKEY_MISSING_TARGET", [d.code for d in res_empty.diagnostics])

        res_missing_v = validate_key_mappings('map ,r runKey keys="<v-missing>"\n', self.data)
        self.assertTrue(res_missing_v.ok)
        self.assertIn("UNDEFINED_VIRTUAL_KEY", [d.code for d in res_missing_v.diagnostics])

        text_defined = 'map <v-next> scrollDown\nmap ,r runKey keys="<v-next>"\n'
        res_ok = validate_key_mappings(text_defined, self.data)
        self.assertTrue(res_ok.ok)
        self.assertNotIn("UNDEFINED_VIRTUAL_KEY", [d.code for d in res_ok.diagnostics])

    def test_mapkey_cycle_detection(self):
        res_cycle = validate_key_mappings("mapKey a b\nmapKey b a\n", self.data)
        self.assertIn("MAPKEY_CYCLE", [d.code for d in res_cycle.diagnostics])

        res_self = validate_key_mappings("mapKey a a\n", self.data)
        self.assertIn("MAPKEY_SELF", [d.code for d in res_self.diagnostics])

    def test_strict_mode_fails_on_warnings(self):
        res = validate_key_mappings("map f scrollDown\n", self.data, strict=True)
        self.assertFalse(res.ok)
        self.assertEqual(res.error_count, 0)
        self.assertGreater(res.warning_count, 0)

    def test_run_and_command_directives_validated(self):
        res_run = validate_key_mappings(
            'run f scrollDown\nrun ,r <v-missing> env="missingEnv"\n', self.data
        )
        codes = [d.code for d in res_run.diagnostics]
        self.assertIn("OVERRIDES_DEFAULT", codes)
        self.assertIn("UNDEFINED_VIRTUAL_KEY", codes)
        self.assertIn("UNDEFINED_ENV", codes)

        res_cmd_bad = validate_key_mappings("command myBad nonExistentCmd\n", self.data)
        self.assertFalse(res_cmd_bad.ok)
        self.assertIn("UNKNOWN_COMMAND", [d.code for d in res_cmd_bad.diagnostics])

        res_cmd_ok = validate_key_mappings(
            "command myScroll scrollDown count=3\nmap ,j myScroll\n", self.data
        )
        self.assertTrue(res_cmd_ok.ok, res_cmd_ok.diagnostics)
        self.assertEqual(res_cmd_ok.error_count, 0)


if __name__ == "__main__":
    unittest.main()
