#!/usr/bin/python3
import sys, unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"build/desktop-widgets-next@local/studio"))
from finder import index,find
from main import Studio
from language import Language
from search_cases import CASES

class FinderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.routes={locale:index(Language(locale),Studio.search_actions) for locale in ("ko","en","ja")}
    def test_every_route_by_its_identifier(self):
        for locale,records in self.routes.items():
            for item in records:
                key=item.field or item.page
                with self.subTest(locale=locale,address=key):
                    self.assertEqual(find(records,key)[0],item)
    def test_user_intentions(self):
        for locale,records in self.routes.items():
            for query,key in CASES:
                with self.subTest(locale=locale,query=query):
                    item=find(records,query)[0]
                    self.assertEqual(item.field or item.page,key)
    def test_short_and_composed_queries(self):
        for records in self.routes.values():
            for text,target in [
                ("ㄷㄹ","calendar"),("ㅅㄷㅂ","topbar"),("달력폰트","calendar-body-font"),
                ("파이어폭스","firefox"),("Aurora Firefox","firefox"),("userChrome","firefox"),
                ("ＦＰＳ","wallpaper-fps"),("밝기","theme-color-mode"),("설정","app"),
                ("폰트","common-body-font"),("메모리","topbar-show-ram"),
                ("weather-location","weather-location"),("투명도 독","dock-transparency"),
                ("GitHub","developer-site"),("깃허브","developer-site"),("開発者","developer-site"),
            ]:
                with self.subTest(query=text):
                    item=find(records,text)[0]
                    self.assertEqual(item.field or item.page,target)
            self.assertLess(len(find(records,"a")),20)
            for empty in ["","    ","<?>","/media/PERSONAL"]:
                self.assertFalse(find(records,empty))
if __name__=="__main__":unittest.main(verbosity=2)
