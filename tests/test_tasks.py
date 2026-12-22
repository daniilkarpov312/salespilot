from datetime import datetime
from zoneinfo import ZoneInfo

from app.services.tasks import _next_due_date


def test_monthly_recurrence_clamps_to_last_day_of_short_month():
    january = datetime(2026, 1, 31, 9, 30, tzinfo=ZoneInfo("UTC"))
    february = _next_due_date(january, "monthly")
    assert february == datetime(2026, 2, 28, 9, 30, tzinfo=ZoneInfo("UTC"))
