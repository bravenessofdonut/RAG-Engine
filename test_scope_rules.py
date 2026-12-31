import unittest
from policy import ARCH, CATEGORY, CORE, MANUAL, RULE, destination, scope


class ScopeRules(unittest.TestCase):
    def test_combined_modules(self):
        files={CORE, MANUAL, "개발/"+CATEGORY, ARCH+"/"+CATEGORY, ARCH+"/"+RULE}
        for module in ("domain","app","local"):
            files.add("개발/모듈/"+module+"/"+RULE)
        needed=set().union(*(scope(files,destination(files,"개발",name))
                             for name in (":domain",":app")))
        self.assertEqual(needed,files-{"개발/모듈/local/"+RULE})
        self.assertEqual(destination(files,"아키텍처"),ARCH)
        files.remove(ARCH+"/"+RULE)
        self.assertIn(ARCH+"/"+RULE,scope(files,"개발")-files)

    def test_legacy(self):
        files={"아키텍처/"+CATEGORY}
        self.assertEqual(destination(files,"아키텍처"),"아키텍처")
        self.assertNotIn(ARCH+"/"+RULE,scope(files,"개발"))
