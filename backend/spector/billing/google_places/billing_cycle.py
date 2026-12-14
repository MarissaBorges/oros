"""Billing cycle manager anchored strictly to America/Los_Angeles (Pacific Time)."""

from __future__ import annotations

import calendar
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from backend.contracts.common import BaseContract


class BillingCycleWindow(BaseContract):
    billing_period: str
    billing_day: str
    days_remaining: int
    next_reset_at: str
    in_transition_window: bool = False


class BillingCycleManager:
    """Compute monthly billing periods and adaptive remaining days in America/Los_Angeles."""

    def __init__(self, timezone_name: str = "America/Los_Angeles") -> None:
        self.tz = ZoneInfo(timezone_name)

    def current_window(
        self,
        now: datetime | None = None,
        *,
        transition_guard_minutes: int = 5,
    ) -> BillingCycleWindow:
        ref = now or datetime.now(timezone.utc)
        if ref.tzinfo is None:
            ref = ref.replace(tzinfo=timezone.utc)
        local_dt = ref.astimezone(self.tz)

        days_in_month = calendar.monthrange(local_dt.year, local_dt.month)[1]
        days_remaining = max(1, (days_in_month - local_dt.day) + 1)

        # Transition guard near midnight on the 1st of the month (or last minutes of previous month)
        is_first_early = local_dt.day == 1 and local_dt.hour == 0 and local_dt.minute < transition_guard_minutes
        is_last_late = (
            local_dt.day == days_in_month
            and local_dt.hour == 23
            and local_dt.minute >= (60 - transition_guard_minutes)
        )
        in_transition = is_first_early or is_last_late

        # Conservative period selection: during early 1st-of-month transition guard, stay on previous month
        if is_first_early:
            prev_day = local_dt.replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=1)
            billing_period = prev_day.strftime("%Y-%m")
        else:
            billing_period = local_dt.strftime("%Y-%m")

        if local_dt.month == 12:
            next_year, next_month = local_dt.year + 1, 1
        else:
            next_year, next_month = local_dt.year, local_dt.month + 1
        next_reset = datetime(next_year, next_month, 1, 0, 0, 0, tzinfo=self.tz)

        return BillingCycleWindow(
            billing_period=billing_period,
            billing_day=local_dt.strftime("%Y-%m-%d"),
            days_remaining=days_remaining,
            next_reset_at=next_reset.isoformat(),
            in_transition_window=in_transition,
        )
