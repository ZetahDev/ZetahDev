import datetime as dt
import json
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
        self.assertIn("Contribution Streak", cards["streak.svg"])
        self.assertIn("4 contributions", cards["activity.svg"])

    def test_calendar_counts_include_anonymous_contributions(self):
        today = dt.date(2026, 12, 31)
        payload = {"data": {"user": {"contributionsCollection": {"contributionCalendar": {
            "totalContributions": 7,
            "weeks": [{"contributionDays": [{"date": "2026-12-31", "contributionCount": 7}]}]
        }}}}}
        with patch.object(stats.subprocess, "check_output", return_value=json.dumps(payload)):
            self.assertEqual(stats.contribution_calendar("ZetahDev", today, today), {today: 7})

    def test_reject_incomplete_calendar(self):
        today = dt.date(2026, 12, 31)
        payload = {"data": {"user": {"contributionsCollection": {"contributionCalendar": {
            "totalContributions": 7, "weeks": []
        }}}}}
        with patch.object(stats.subprocess, "check_output", return_value=json.dumps(payload)):
            with self.assertRaises(RuntimeError):
                stats.contribution_calendar("ZetahDev", today, today)


if __name__ == "__main__":
    unittest.main()
