from datetime import date
import unittest
from unittest.mock import patch
from app.services.market import daily
from app.services.market.service import other_net_amount


class DailyTests(unittest.TestCase):
    def test_series_comparison_dates_and_future_filter(self):
        result = daily.series({"2025-12-30":80, "2026-11-30":100, "2026-12-24":110,
                               "2026-12-28":120,"2026-12-29":999}, date(2026,12,28))
        self.assertEqual((result["change"],result["monthRate"],result["yearRate"]),(10,20,50))

    def test_no_substitution_for_missing_history(self):
        result = daily.series({"2026-11-01":10,"2026-12-23":1,"2026-12-24":2}, date(2026,12,28), True)
        self.assertNotIn("yearRate",result)
        self.assertNotIn("monthRate",result)
        self.assertEqual(result["previousTradingDate"],"2026-12-23")

    def test_rate_formats(self):
        text = "<table><tr><td>12-24-2026</td><td>4.52134 %</td></tr></table>"
        self.assertEqual(daily.rate_points(text,"%m-%d-%Y"),{"2026-12-24":4.52134})
        self.assertEqual(daily.rate_points(text.replace("12-24-","24/12/"),"%d/%m/%Y"),{"2026-12-24":4.52134})

    def test_hang_seng_requires_complete_rows(self):
        html = "<table><tr><td>00001.HK</td>"+"<td></td>"*8+"<td>2.0B</td><td></td></tr></table>"
        more = ','.join('{d0:"%05d.HK",d9:"1B"}'%i for i in range(2,81))
        html += '<script>var tsData = ['+more+'];</script>Last Update: 2026/12/28'
        result = daily.hang_cap(html)
        self.assertEqual(result["value"],81e9)
        self.assertEqual(result["count"],80)
        with self.assertRaises(ValueError):
            daily.hang_cap(html.replace("00080.HK","00001.HK"))

    def test_other_uses_net_not_turnover(self):
        self.assertEqual(other_net_amount({"prsn_ntby_tr_pbmn":767,"frgn_ntby_tr_pbmn":696,"orgn_ntby_tr_pbmn":-1204}),-2.59)
        self.assertIsNone(other_net_amount({}))

    @patch.object(daily,"rates",side_effect=ValueError("offline"))
    @patch.object(daily,"capitalization",return_value={"date":"2025-01-01","value":50})
    @patch.object(daily,"quote",return_value={"tradingDate":"2025-01-01","current":10})
    def test_failure_preserves_only_failed_series(self,*_):
        old = {"rates":{"SOFR (6M)":{"tradingDate":"2025-01-01","current":3}}}
        with patch("builtins.print"):
            result = daily.update(old)
        self.assertIn("rates/SOFR (6M)",result["errors"])
        self.assertEqual(result["rates"],old["rates"])
        self.assertEqual(len(result["prices"]),8)
        self.assertEqual(len(result["caps"]),12)
