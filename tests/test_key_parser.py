import sys
import unittest
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "vimium-c" / "scripts"
if str(SKILL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SKILL_SCRIPTS))

from vclib.key_parser import parse_key_mappings, tokenize_key_sequence


class TestKeyParser(unittest.TestCase):
    def test_basic_directives(self):
        text = """
# full-line hash comment
" vim-style quote comment

map j scrollDown count=2
mapKey <c-j> <down>
unmap f
unmapAll
shortcut userCustomized1 position="end"
env myEnv host="github.com"
"""
        parsed = parse_key_mappings(text)
        self.assertEqual(parsed.issues, ())
        self.assertEqual(
            [d.directive for d in parsed.directives],
            ["map", "mapKey", "unmap", "unmapAll", "shortcut", "env"],
        )
        self.assertEqual(parsed.directives[0].target, "scrollDown")
        self.assertEqual(parsed.directives[0].options, {"count": "2"})
        self.assertEqual(parsed.directives[1].target, "<down>")
        self.assertEqual(parsed.directives[4].target, "userCustomized1")
        self.assertEqual(parsed.directives[5].target, "myEnv")
        self.assertEqual(parsed.directives[5].options, {"host": "github.com"})

    def test_hash_inside_quoted_option_not_stripped(self):
        text = 'map gn openUrl url="https://example.com/#sec" # trailing comment\n'
        parsed = parse_key_mappings(text)
        self.assertEqual(parsed.issues, ())
        self.assertEqual(len(parsed.directives), 1)
        self.assertEqual(parsed.directives[0].options["url"], "https://example.com/#sec")

    def test_key_tokens_and_modifiers(self):
        tokens, issues = tokenize_key_sequence("gg")
        self.assertEqual(issues, [])
        self.assertEqual([t.canonical for t in tokens], ["g", "g"])

        tokens, issues = tokenize_key_sequence("<c-a><a-s-f><enter><f12><v-next>")
        self.assertEqual(issues, [])
        self.assertEqual(
            [t.canonical for t in tokens],
            ["<c-a>", "<a-s-f>", "<enter>", "<f12>", "<v-next>"],
        )
        self.assertTrue(tokens[-1].is_virtual)

        parsed = parse_key_mappings("mapKey <a:i> <c-e:i>\nmapKey <f:o> <tab:o>\n")
        self.assertEqual(parsed.issues, ())
        self.assertEqual(parsed.directives[0].key_tokens[0].mode_suffix, "i")
        self.assertEqual(parsed.directives[1].key_tokens[0].mode_suffix, "o")

        parsed_insert = parse_key_mappings("map <c-e:i> scrollDown\nmapKey <a:m> b\nmapKey <g:e> h\n")
        self.assertEqual(parsed_insert.issues, ())
        self.assertEqual(parsed_insert.directives[0].key_tokens[0].mode_suffix, "i")

    def test_invalid_key_notation(self):
        _, issues = tokenize_key_sequence("<ctrl-a>")
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].code, "INVALID_MODIFIER")
        self.assertIn("<c-a>", issues[0].suggestion or "")

        _, issues = tokenize_key_sequence("<c-a")
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].code, "UNCLOSED_KEY_BRACKET")

        _, issues = tokenize_key_sequence("<foobar>")
        self.assertEqual(len(issues), 1)
        self.assertEqual(issues[0].code, "INVALID_SPECIAL_KEY")

    def test_runkey_and_line_continuation(self):
        text = (
            'map ,r runKey \\\n'
            '  keys="j" expect="a#b" mask\n'
        )
        parsed = parse_key_mappings(text)
        self.assertEqual(parsed.issues, ())
        self.assertEqual(len(parsed.directives), 1)
        d = parsed.directives[0]
        self.assertEqual(d.line, 1)
        self.assertEqual(d.target, "runKey")
        self.assertEqual(d.options["keys"], "j")
        self.assertEqual(d.options["expect"], "a#b")
        self.assertIs(d.options["mask"], True)

    def test_invalid_directive_and_arity(self):
        text = "mapp j scrollDown\nmap j\nmapKey <a:z> b\n"
        parsed = parse_key_mappings(text)
        codes = [i.code for i in parsed.issues]
        self.assertIn("UNKNOWN_DIRECTIVE", codes)
        self.assertIn("MISSING_ARGUMENT", codes)
        self.assertIn("INVALID_MODE_SUFFIX", codes)

    def test_vimium_c_variant_directives(self):
        text = (
            "unmapall\n"
            "map! j scrollDown\n"
            "run g <a-g> preferTabs=\"new\"\n"
            "run! <a-c> c\n"
            "mapkey <a:i> <c-e:i>\n"
            "unmap! f\n"
            "command myCmd scrollDown\n"
        )
        parsed = parse_key_mappings(text)
        self.assertEqual(parsed.issues, ())
        self.assertEqual(len(parsed.directives), 7)

    def test_literal_lt_and_double_lt_keys(self):
        toks, issues = tokenize_key_sequence("<<")
        self.assertEqual(issues, [])
        self.assertEqual([t.canonical for t in toks], ["<", "<"])

        parsed = parse_key_mappings("unmap <<\nmapKey Б <\n")
        self.assertEqual(parsed.issues, ())
        self.assertEqual([t.canonical for t in parsed.directives[0].key_tokens], ["<", "<"])
        self.assertEqual(parsed.directives[1].target, "<")

    def test_single_char_quote_keys_and_run_inline_hash(self):
        text = (
            "map ' Marks.activate # go to mark\n"
            "mapKey э '\n"
            'mapKey Э "\n'
            "run <c-]:i> #key=Escape%2C27+de-de\n"
        )
        parsed = parse_key_mappings(text)
        self.assertEqual(parsed.issues, (), parsed.issues)
        self.assertEqual(len(parsed.directives), 4)
        self.assertEqual(parsed.directives[0].key_tokens[0].canonical, "'")
        self.assertEqual(parsed.directives[0].target, "Marks.activate")
        self.assertEqual(parsed.directives[1].target, "'")
        self.assertEqual(parsed.directives[2].target, '"')
        self.assertEqual(parsed.directives[3].target, "#key=Escape%2C27+de-de")


if __name__ == "__main__":
    unittest.main()
