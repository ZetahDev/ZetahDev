import datetime as dt
import unittest
import xml.etree.ElementTree as ET
from unittest.mock import patch
import profile_stats as stats


class ProfileStatsTest(unittest.TestCase):
    def test_streak_allows_today_not_finished(self):
        today = dt.date(2026, 12, 31)
        days = {today - dt.timedelta(days=i): 1 for i in (1, 2, 4, 5, 6)}
        self.assertEqual(stats.streaks(days, today), (2, 3))
        days[today] = 2
        self.assertEqual(stats.streaks(days, today), (3, 3))
        self.assertEqual(stats.streaks({}, today), (0, 0))

    def test_render_xml_and_source_labels(self):
        today = dt.date(2026, 12, 31)
        cards = stats.render({today: 4}, [{"language": "C&++", "stargazers_count": 5}], 2, 1, today)
        self.assertEqual(len(cards), 4)
        for card in cards.values():
            ET.fromstring(card)
        self.assertIn("Public Commit Streak", cards["streak.svg"])
        self.assertIn("4 public commits", cards["activity.svg"])

    def test_reject_private_result(self):
        today = dt.date(2026, 12, 31)
        with patch.object(stats, "search", return_value={"total_count": 1, "items": [{"repository": {"private": True}}]}):
            with self.assertRaises(RuntimeError):
                stats.public_commits("ZetahDev", today, today)

    def test_split_incomplete_search(self):
        today = dt.date(2026, 12, 31)
        first = today - dt.timedelta(days=1)
        responses = [
            {"total_count": 0, "incomplete_results": True, "items": []},
            {"total_count": 0, "incomplete_results": False, "items": []},
            {"total_count": 0, "incomplete_results": False, "items": []},
        ]
        with patch.object(stats, "search", side_effect=responses) as search:
            self.assertEqual(stats.public_commits("ZetahDev", first, today), {})
            self.assertEqual(search.call_count, 3)

    def test_reject_incomplete_results(self):
        with patch.object(stats, "api", return_value={"incomplete_results": True}):
            with self.assertRaises(RuntimeError):
                stats.search("author:ZetahDev is:public")


if __name__ == "__main__":
    unittest.main()
