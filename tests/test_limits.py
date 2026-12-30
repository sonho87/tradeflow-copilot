"""Tests for the daily limit. No API keys, no network."""
import os
import unittest
from datetime import date
from unittest.mock import patch

os.environ["DEEPSEEK_API_KEY"] = "test"
os.environ["GOOGLE_API_KEY"] = "test"

from fastapi.testclient import TestClient

from backend import main
from backend.limits import DailyLimit, LimitReached

DAY = date(2027, 1, 1)


class Limits(unittest.TestCase):
    def test_visitor_and_total_limits_reset_the_next_day(self):
        limit = DailyLimit(total=3, per_visitor=2)
        limit.count("a", DAY), limit.count("a", DAY)
        with self.assertRaisesRegex(LimitReached, "You have reached"):
            limit.count("a", DAY)
        limit.count("b", DAY)
        with self.assertRaisesRegex(LimitReached, "TradeFlow has reached"):
            limit.count("c", DAY)
        limit.count("a", date(2027, 1, 2))

    def test_web_stops_before_calling_the_ai(self):
        client, asked = TestClient(main.app), []
        with patch.object(main, "LIMIT", DailyLimit(total=9, per_visitor=1)), \
                patch.object(main, "answer_question", lambda q: asked.append(q) or {"answer": "ok"}), \
                patch.object(main, "find_code", lambda *a: asked.append(a) or {"status": "none"}):
            send = lambda path, body, ip: client.post(path, json=body, headers={"x-forwarded-for": ip}).status_code
            self.assertEqual(send("/chat", {"question": "q"}, "1.1.1.1"), 200)
            self.assertEqual(send("/chat", {"question": "q"}, "fake, 1.1.1.1"), 429)
            self.assertEqual(send("/hs-code", {"product": "p"}, "1.1.1.1"), 429)
            self.assertEqual(send("/hs-code", {"product": "p"}, "2.2.2.2"), 200)
        self.assertEqual(len(asked), 2)


if __name__ == "__main__":
    unittest.main()
