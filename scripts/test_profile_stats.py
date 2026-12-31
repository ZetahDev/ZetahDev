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
        cards = stats.render({today: 4}, [{"language": "C&++", "stargazers_count": 5}], 2, today)
        self.assertEqual(len(cards), 4)
        for card in cards.values():
            ET.fromstring(card)
        self.assertIn("Public Commit Streak", cards["streak.svg"])
        self.assertIn("4 public commits", cards["activity.svg"])

    def test_reject_private_repository(self):
        today = dt.date(2026, 12, 31)
        with self.assertRaises(RuntimeError):
            stats.public_commits("ZetahDev", [{"private": True, "fork": False}], today, today)

    def test_count_unique_owner_commits(self):
        today = dt.date(2026, 12, 31)
        repo = {"private": False, "fork": False, "size": 1,
                "full_name": "ZetahDev/example", "default_branch": "main"}
        item = {"sha": "abc", "author": {"login": "ZetahDev"},
                "commit": {"author": {"date": "2026-12-31T12:00:00Z"}}}
        other = {**item, "sha": "def", "author": {"login": "other"}}
        after_midnight = {**item, "sha": "ghi", "commit": {"author": {"date": "2027-01-01T02:00:00Z"}}}
        with patch.object(stats, "api", return_value=[item, item, other, after_midnight]):
            self.assertEqual(stats.public_commits("ZetahDev", [repo], today, today), {"abc": today, "ghi": today})

    def test_failure_preserves_existing_cards(self):
        today = dt.date(2026, 12, 31)
        repo = {"private": False, "fork": False, "size": 1,
                "full_name": "ZetahDev/example", "default_branch": "main"}
        with patch.object(stats, "api", side_effect=RuntimeError("unavailable")):
            with self.assertRaises(RuntimeError):
                stats.public_commits("ZetahDev", [repo], today, today)


if __name__ == "__main__":
    unittest.main()
