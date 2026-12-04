"""Тесты для данных, выгруженных через REST API (python analyze.py --fetch)."""

from unittest.mock import MagicMock

import pandas as pd
import pytest

from src.fetch import fetch_deals
from src.prepare import field_coverage, prepare
from src.reports import report_money

# Выдуманный адрес: в тестах настоящий Битрикс24 не вызывается.
WEBHOOK = "https://example.bitrix24.kz/rest/1/test_token"


def answer(json=None, status=200):
    """Заготовка ответа сервера: JSON и HTTP-код. json=None — ответ не в JSON."""
    r = MagicMock(status_code=status, ok=status < 400)
    if json is None:
        r.json.side_effect = ValueError("not JSON")
    else:
        r.json.return_value = json
    return r


@pytest.fixture
def api(monkeypatch, tmp_path):
    """Подменяет requests.get: отдаёт заготовленные ответы и запоминает адреса.

    Возвращает функцию: run(ответы, вебхук) -> (DataFrame, список адресов).
    """
    monkeypatch.setattr("src.fetch.PAGE_DELAY", 0)
    monkeypatch.setattr("src.fetch.RATE_LIMIT_DELAY", 0)

    def run(answers, webhook=WEBHOOK):
        monkeypatch.setenv("BITRIX_WEBHOOK", webhook)
        urls = []

        def fake_get(url, params, timeout):
            urls.append(url)
            return answers.pop(0)

        monkeypatch.setattr("requests.get", fake_get)
        return fetch_deals(str(tmp_path / "deals.xlsx")), urls

    return run


@pytest.mark.parametrize("webhook", [WEBHOOK, WEBHOOK + "/", " " + WEBHOOK + "/\n"])
def test_webhook_with_or_without_slash(api, webhook):
    """Слэш в конце адреса и случайные пробелы не ломают адрес метода."""
    df, urls = api([answer({"result": [{"ID": "1"}]})], webhook)
    assert urls == [WEBHOOK + "/crm.deal.list"]
    assert len(df) == 1


def test_rate_limit_is_retried_once(api):
    """QUERY_LIMIT_EXCEEDED — пауза и повтор той же страницы, а не выход."""
    df, urls = api([
        answer({"error": "QUERY_LIMIT_EXCEEDED"}, status=503),
        answer({"result": [{"ID": "1"}]}),
    ])
    assert len(urls) == 2
    assert len(df) == 1


@pytest.mark.parametrize("answers, message", [
    ([answer(None, status=502)], "HTTP 502"),
    ([answer({"error": "INVALID_CREDENTIALS", "error_description": "Неверный токен"},
             status=401)], "Неверный токен"),
    ([answer({"error": "QUERY_LIMIT_EXCEEDED"}, status=503)] * 2, "QUERY_LIMIT_EXCEEDED"),
])
def test_errors_stop_with_clear_message(api, answers, message):
    """Ошибка сервера — понятное сообщение и выход, без токена в тексте."""
    with pytest.raises(SystemExit, match=message) as e:
        api(list(answers))
    assert "test_token" not in str(e.value)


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
