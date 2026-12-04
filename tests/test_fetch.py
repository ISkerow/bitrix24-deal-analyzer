"""Тесты для данных, выгруженных через REST API (python analyze.py --fetch)."""

import pandas as pd

from src.prepare import field_coverage, prepare
from src.reports import report_money


def test_api_string_amounts_become_numbers(capsys):
    """API отдаёт суммы строками: prepare переводит их в числа, отчёты не падают."""
    raw = pd.DataFrame({
        "ID": ["1", "2", "3"],
        "STAGE_ID": ["C15:NEW", "C15:WON", "C15:WON"],
        "SOURCE_ID": "WEB",
        "DATE_CREATE": "2026-10-01T10:00:00+05:00",
        "DATE_MODIFY": "2026-10-20T10:00:00+05:00",
        "OPPORTUNITY": ["0.00", "150000.00", "250000.00"],
    })

    df = prepare(raw)
    field_coverage(df)
    report_money(df)

    assert pd.api.types.is_numeric_dtype(df["OPPORTUNITY"])
    assert "Средний чек: 200,000" in capsys.readouterr().out
