import sys
import unittest
from pathlib import Path

SKILL_SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "vimium-c" / "scripts"
if str(SKILL_SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SKILL_SCRIPTS))

from vclib.data_loader import load_data
from vclib.search import (
    lookup_command,
    read_wiki_slice,
    search_knowledge,
    tokenize_bilingual,
)

SAMPLE_DATA = Path(__file__).resolve().parent / "fixtures" / "sample_data"


class TestSearch(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data(SAMPLE_DATA)

    def test_tokenize_bilingual_handles_camel_and_cjk(self):
        toks = tokenize_bilingual("LinkHints.activate 关闭标签页")
        self.assertIn("linkhints", toks)
        self.assertIn("activate", toks)
        self.assertIn("关闭", toks)
        self.assertIn("标签", toks)

    def test_bilingual_chinese_and_english_search(self):
        zh_hits = search_knowledge("关闭标签页", self.data)
        self.assertTrue(zh_hits)
        self.assertEqual(zh_hits[0].title, "removeTab")

        en_hits = search_knowledge("LinkHints", self.data)
        self.assertTrue(en_hits)
        self.assertEqual(en_hits[0].title, "LinkHints.activate")

        wiki_hits = search_knowledge("中文输入法", self.data, scope="wiki")
        self.assertTrue(wiki_hits)
        self.assertTrue(all(h.kind == "wiki" for h in wiki_hits))
        self.assertIn("Home.md", wiki_hits[0].location)

    def test_lookup_command_by_name_and_default_key(self):
        by_key = lookup_command("f", self.data)
        self.assertIsNotNone(by_key)
        self.assertEqual(by_key.command.name, "LinkHints.activate")
        self.assertEqual(by_key.matched_via, "default_key")

        by_name = lookup_command("removeTab", self.data)
        self.assertIsNotNone(by_name)
        self.assertEqual(by_name.command.name, "removeTab")
        self.assertEqual(by_name.matched_via, "name")

        by_alias = lookup_command("LinkHints.activateMode", self.data)
        self.assertIsNotNone(by_alias)
        self.assertEqual(by_alias.command.name, "LinkHints.activate")
        self.assertEqual(by_alias.matched_via, "alias")

    def test_read_wiki_slice_by_section_and_lines(self):
        full = read_wiki_slice(self.data, "Home")
        self.assertIn("# Vimium C Wiki", full)

        sec = read_wiki_slice(self.data, "Home.md", section="Keyboard Layouts")
        self.assertIn("mapKey", sec)
        self.assertNotIn("Welcome to the Vimium C wiki", sec)

        sliced = read_wiki_slice(self.data, "Home", lines=(1, 3))
        self.assertEqual(len(sliced.splitlines()), 3)

    def test_wiki_path_traversal_rejected(self):
        with self.assertRaises(ValueError):
            read_wiki_slice(self.data, "../../etc/passwd")
        with self.assertRaises(ValueError):
            read_wiki_slice(self.data, "/etc/passwd")


if __name__ == "__main__":
    unittest.main()
