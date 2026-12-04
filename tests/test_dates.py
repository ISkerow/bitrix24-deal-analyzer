"""Тесты разбора дат: с часовым поясом и без него."""

import pandas as pd

from src.prepare import _to_datetime

# 26 октября 2026, 14:30 по Алматы (UTC+5) = 09:30 UTC.
EXPECTED = pd.Timestamp("2026-10-26 09:30", tz="UTC")


def test_iso_without_timezone_is_client_time():
    """ISO-дата без пояса — время клиента, а не UTC (раньше сдвигалась на +5 ч)."""
    assert _to_datetime(pd.Series(["2026-10-26 14:30:00"])).iloc[0] == EXPECTED


def test_all_formats_give_the_same_moment():
    """Один и тот же момент в разных записях даёт одно и то же время."""
    s = pd.Series([
        "2026-10-26 14:30:00",        # ISO без пояса — время клиента
        "2026-10-26T14:30:00+05:00",  # API, пояс Алматы
        "2026-10-26T12:30:00+03:00",  # API портала с московским временем
        "2026-10-26T09:30:00Z",       # UTC
    ])
    assert (_to_datetime(s) == EXPECTED).all()


def test_interface_format_is_client_time():
    """Дата из интерфейса Битрикс24 (ДД.ММ.ГГГГ) — время клиента."""
    assert _to_datetime(pd.Series(["26.10.2026 14:30:00"])).iloc[0] == EXPECTED
