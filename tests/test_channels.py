"""Тесты определения канала по источнику (SOURCE_ID)."""

import pandas as pd

from src.prepare import prepare


def test_channels_by_default():
    """«Другое» по умолчанию — «Прочее», а не WhatsApp; WhatsApp — по шаблону."""
    df = prepare(pd.DataFrame({
        "SOURCE_ID": ["Другое", "WhatsApp", "WZ1234abcd", "Звонок", "WEB"],
    }))

    assert df["channel"].tolist() == ["Прочее", "WhatsApp", "WhatsApp", "Звонок", "Прочее"]
