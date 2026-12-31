import unittest
from policy import CATEGORY, scope, destination
from layout import validate_layout, Index


class LayoutTest(unittest.TestCase):
    def test_parent_and_child(self):
        i=Index()
        i.layout=validate_layout(dict(version=1,categories=["기획","기획/접근성"],dated=[],include={}))
        self.assertEqual(destination(i,"접근성"),"기획/접근성")
        self.assertIn("기획/"+CATEGORY,scope(i,"기획/접근성"))
        self.assertIn("기획/접근성/"+CATEGORY,scope(i,"기획/접근성"))
        with self.assertRaises(ValueError):
            validate_layout(dict(version=1,categories=["기획/접근성"],dated=[],include={}))
