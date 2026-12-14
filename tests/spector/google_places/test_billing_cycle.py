"""Tests for SPECTOR-GP-06: America/Los_Angeles billing cycle and DST transitions."""

from __future__ import annotations

from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from backend.spector.billing.google_places.billing_cycle import BillingCycleManager


def test_billing_cycle_uses_pacific_time_not_brazil_local_time() -> None:
    mgr = BillingCycleManager("America/Los_Angeles")

    # 2027-01-01 01:00:00 in Sao Paulo (-03:00) is STILL 2026-12-31 20:00:00 in Los Angeles (-08:00)!
    sp_new_year = datetime(2027, 1, 1, 1, 0, 0, tzinfo=ZoneInfo("America/Sao_Paulo"))
    win = mgr.current_window(sp_new_year)
    assert win.billing_period == "2026-12"
    assert win.billing_day == "2026-12-31"
    assert win.days_remaining == 1

    # 2027-01-01 08:10:00 UTC is 2027-01-01 00:10:00 PST (past transition guard -> 2027-01)
    pt_after_guard = datetime(2027, 1, 1, 8, 10, 0, tzinfo=timezone.utc)
    win_jan = mgr.current_window(pt_after_guard)
    assert win_jan.billing_period == "2027-01"
    assert win_jan.billing_day == "2027-01-01"
    assert win_jan.days_remaining == 31


def test_transition_guard_and_dst_spring_fall() -> None:
    mgr = BillingCycleManager("America/Los_Angeles")

    # 2027-01-01 00:02:00 PST -> inside 5-min transition window, conservatively stays in 2026-12
    just_after_midnight = datetime(2027, 1, 1, 0, 2, 0, tzinfo=ZoneInfo("America/Los_Angeles"))
    w_guard = mgr.current_window(just_after_midnight)
    assert w_guard.in_transition_window is True
    assert w_guard.billing_period == "2026-12"

    # DST spring forward (March) & fall back (November) remain exact in America/Los_Angeles
    dst_spring = datetime(2026, 3, 8, 12, 0, 0, tzinfo=ZoneInfo("America/Los_Angeles"))
    dst_fall = datetime(2026, 11, 1, 12, 0, 0, tzinfo=ZoneInfo("America/Los_Angeles"))
    assert mgr.current_window(dst_spring).billing_period == "2026-03"
    assert mgr.current_window(dst_fall).billing_period == "2026-11"
