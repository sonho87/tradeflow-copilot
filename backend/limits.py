"""
limits.py: a daily cap on questions, so a public page can't run up the AI bill.

Counts are kept in memory, which works because the live service runs as one
instance. They start again at midnight in India, or if the service restarts.
"""
import os
import threading
from collections import Counter
from datetime import datetime, timedelta, timezone

INDIA = timezone(timedelta(hours=5, minutes=30))
TOTAL_LIMIT = int(os.getenv("DAILY_LIMIT", "300"))
VISITOR_LIMIT = int(os.getenv("VISITOR_DAILY_LIMIT", "40"))


class LimitReached(Exception):
    """The message is shown to the visitor."""


class DailyLimit:
    def __init__(self, total=TOTAL_LIMIT, per_visitor=VISITOR_LIMIT):
        self.total, self.per_visitor = total, per_visitor
        self.day, self.used, self.visitors = None, 0, Counter()
        self.lock = threading.Lock()

    def count(self, visitor: str, today=None):
        today = today or datetime.now(INDIA).date()
        with self.lock:
            if today != self.day:
                self.day, self.used, self.visitors = today, 0, Counter()
            if self.visitors[visitor] >= self.per_visitor:
                raise LimitReached("You have reached today's limit of questions. Please come back tomorrow.")
            if self.used >= self.total:
                raise LimitReached("TradeFlow has reached its limit of questions for today. Please come back tomorrow.")
            self.used += 1
            self.visitors[visitor] += 1


def visitor_id(request) -> str:
    """The visitor's address. Cloud Run adds the real one last, so earlier entries can't be used to fake it."""
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[-1].strip() or (request.client.host if request.client else "unknown")
