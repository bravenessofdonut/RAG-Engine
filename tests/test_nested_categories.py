"""Regression cases for old and nested document layouts (no remote calls)."""
import unittest
from policy import (CORE, MANUAL, CATEGORY, RULE, REQUIREMENTS, DECISIONS,
                    categories, destination, scope, dated_category)


def marker(folder):
    return folder + "/" + CATEGORY


class NestedCategories(unittest.TestCase):
    def setUp(self):
        self.old = {CORE, MANUAL, marker("기획"), marker("회의록"),
                    marker("요구사항"), marker("의사결정")}
        self.new = self.old - {marker("요구사항"), marker("의사결정")}
        self.new |= {marker(REQUIREMENTS), marker(DECISIONS)}

    def test_legacy_projects(self):
        self.assertIn("요구사항", categories(self.old))
        self.assertEqual(destination(self.old, "의사결정"), "의사결정")

    def test_nested_aliases_and_scope(self):
        for alias, path, parent in (("요구사항", REQUIREMENTS, "기획"),
                                    ("의사결정", DECISIONS, "회의록")):
            self.assertIn(path, categories(self.new))
            self.assertNotIn(alias, categories(self.new))
            self.assertEqual(destination(self.new, alias), path)
            self.assertEqual(destination(self.new, path), path)
            self.assertEqual(scope(self.new, path),
                             {CORE, MANUAL, marker(parent), marker(path)})
            self.assertIn(path+"/"+RULE, scope(self.new-{marker(path)}, path))
            with self.assertRaises(ValueError):
                destination(self.new, path, "domain")

    def test_nested_dates(self):
        self.assertTrue(dated_category("회의록"))
        self.assertTrue(dated_category("의사결정"))
        self.assertTrue(dated_category(DECISIONS))
        self.assertFalse(dated_category(REQUIREMENTS))
