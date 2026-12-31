from __future__ import annotations

import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class StaticPagesTests(unittest.TestCase):
    def test_frontend_has_no_backend_api_calls(self):
        app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertNotIn("/api/", app)
        self.assertIn("market_latest.json", app)
        self.assertIn("dailyTrendComments:", app)
        self.assertIn("../data/", app)
        self.assertIn("exchange_latest.json", app)
        self.assertIn("assemble(market,layout,exchange,extra)", app)

    def test_unlock_expires_once_per_kst_day(self):
        app = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        self.assertIn("dailyTrendUnlockedDate',seoulDate()", app)
        self.assertIn("localStorage.getItem('dailyTrendUnlockedDate')===seoulDate()", app)
        self.assertIn("visibilitychange", app)
        self.assertNotIn("localStorage.setItem('dailyTrendUnlocked','true')", app)

    def test_report_layout_and_source(self):
        import json
        source = (ROOT / "web" / "tables.js").read_text(encoding="utf-8")
        ref = json.loads((ROOT / "web" / "reference.json").read_text(encoding="utf-8"))
        self.assertEqual(len(ref["stocks"]), 22)
        caf = ref["stocks"].index(["글로벌 철도", "CAF", None])
        self.assertEqual(ref["stocks"][caf-1], ["글로벌 철도", "CRRC (상하이 A)", None])
        self.assertEqual(len(ref["indices"]), 6)
        self.assertEqual(len(ref["rates"]), 3)
        self.assertTrue(all(len(r)==3 for r in ref["stocks"]))
        self.assertTrue(all(len(r)==2 for r in ref["indices"]))
        self.assertNotIn("financials", source)
        self.assertNotIn("usePhoto", source)
        for label in ("하나은행 · 매매기준율", "announcementTime", "전월대비", "전년대비"):
            self.assertIn(label, source)

    def test_euwang_telegram_section_titles_and_photo(self):
        page = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        self.assertIn("으왕 마감시황", page)
        self.assertIn("으왕 종목뉴스", page)
        self.assertEqual(page.count('src="assets/euwang-profile.jpg"'), 2)
        self.assertTrue((ROOT / "web" / "assets" / "euwang-profile.jpg").is_file())

    def test_pages_workflow_deploys_web_and_data(self):
        workflow = (ROOT / ".github" / "workflows" / "deploy-pages.yml").read_text(encoding="utf-8")
        for expected in (
            "workflow_dispatch:", "workflow_run:", "KIS Daily Market Update",
            "Telegram Research Update", "actions/configure-pages@v5",
            "actions/upload-pages-artifact@v3", "actions/deploy-pages@v4",
            "cp -R web/. _site/", "_site/data/market_latest.json",
            "_site/data/exchange_latest.json",
        ):
            self.assertIn(expected, workflow)


if __name__ == "__main__":
    unittest.main()
