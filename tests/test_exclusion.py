import sys
import unittest
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "vimium-c" / "scripts"
if str(SKILL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SKILL_SCRIPTS))

from vclib.exclusion import (
    ExclusionRule,
    evaluate_exclusion,
    parse_exclusion_rules_text,
    validate_exclusion_rules,
)


class TestExclusion(unittest.TestCase):
    def test_prefix_rule_with_colon(self):
        rules = [ExclusionRule(pattern=":https://mail.google.com/", pass_keys="")]
        m1 = evaluate_exclusion(rules, "https://mail.google.com/mail/u/0/")
        self.assertTrue(m1.matched)
        self.assertEqual(m1.mode, "disable_all")

        m2 = evaluate_exclusion(rules, "https://example.com/?next=https://mail.google.com/")
        self.assertFalse(m2.matched)
        self.assertEqual(m2.mode, "none")

    def test_regex_rule_with_caret(self):
        rules = [ExclusionRule(pattern=r"^https?://(www\.)?github\.com/.*", pass_keys="j k")]
        m = evaluate_exclusion(rules, "https://github.com/gdh1995/vimium-c")
        self.assertTrue(m.matched)
        self.assertEqual(m.mode, "pass_keys")
        self.assertEqual(m.effective_pass_keys, ("j", "k"))

    def test_plain_substring_rule(self):
        rules = [ExclusionRule(pattern="docs.google.com", pass_keys="")]
        m = evaluate_exclusion(rules, "https://docs.google.com/document/d/1")
        self.assertTrue(m.matched)
        self.assertEqual(m.mode, "disable_all")

    def test_pass_keys_modes(self):
        r_all = [ExclusionRule(pattern=":https://a.com/", pass_keys="")]
        self.assertEqual(evaluate_exclusion(r_all, "https://a.com/x").mode, "disable_all")

        r_pass = [ExclusionRule(pattern=":https://a.com/", pass_keys="j k f")]
        m_pass = evaluate_exclusion(r_pass, "https://a.com/x")
        self.assertEqual(m_pass.mode, "pass_keys")
        self.assertEqual(m_pass.effective_pass_keys, ("j", "k", "f"))

        r_allow = [ExclusionRule(pattern=":https://a.com/", pass_keys="^ f j")]
        m_allow = evaluate_exclusion(r_allow, "https://a.com/x")
        self.assertEqual(m_allow.mode, "allow_only")
        self.assertEqual(m_allow.effective_pass_keys, ("f", "j"))

    def test_multi_rule_precedence(self):
        rules_disable = [
            ExclusionRule(pattern=":https://a.com/", pass_keys="j k", index=0),
            ExclusionRule(pattern=":https://a.com/admin", pass_keys="", index=1),
        ]
        m = evaluate_exclusion(rules_disable, "https://a.com/admin/panel")
        self.assertTrue(m.matched)
        self.assertEqual(len(m.matched_rules), 2)
        self.assertEqual(m.mode, "disable_all")

        rules_merge = [
            ExclusionRule(pattern=":https://a.com/", pass_keys="j k", index=0),
            ExclusionRule(pattern=":https://a.com/app", pass_keys="k f", index=1),
        ]
        m2 = evaluate_exclusion(rules_merge, "https://a.com/app/1")
        self.assertEqual(m2.mode, "pass_keys")
        self.assertEqual(m2.effective_pass_keys, ("j", "k", "f"))

    def test_js_specific_regex_warning_and_invalid_regex(self):
        rules = [
            ExclusionRule(pattern=r"^https://example\.com/\p{L}+", pass_keys="", index=0),
            ExclusionRule(pattern=r"^https://[unclosed", pass_keys="", index=1),
        ]
        m = evaluate_exclusion(rules, "https://example.com/abc")
        codes = [w.code for w in m.warnings]
        self.assertIn("JS_REGEX_UNSUPPORTED", codes)
        self.assertIn("INVALID_REGEX", codes)

    def test_parse_exclusion_rules_text_and_validation(self):
        json_text = '[{"pattern": ":https://example.com/", "passKeys": "j k"}]'
        parsed_json = parse_exclusion_rules_text(json_text)
        self.assertEqual(len(parsed_json), 1)
        self.assertEqual(parsed_json[0].pattern, ":https://example.com/")
        self.assertEqual(parsed_json[0].pass_keys, "j k")

        line_text = "# comment\n:https://a.com/ j k\n^https?://b\\.com/.*\n"
        parsed_lines = parse_exclusion_rules_text(line_text)
        self.assertEqual(len(parsed_lines), 2)
        self.assertEqual(parsed_lines[0].pass_keys, "j k")
        self.assertEqual(parsed_lines[1].pass_keys, "")

        warns = validate_exclusion_rules([ExclusionRule(pattern=r"https?://example\.com", pass_keys="")])
        self.assertIn("POSSIBLE_MISSING_CARET", [w.code for w in warns])

    def test_null_pass_keys_treated_as_empty(self):
        parsed = parse_exclusion_rules_text('[{"pattern": ":https://example.com/", "passKeys": null}]')
        self.assertEqual(parsed[0].pass_keys, "")
        m = evaluate_exclusion(parsed, "https://example.com/x")
        self.assertEqual(m.mode, "disable_all")


if __name__ == "__main__":
    unittest.main()
