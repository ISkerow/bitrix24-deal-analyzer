"""Тесты для resolve_stages: какие стадии считаются «новыми» и «выигранными»."""

import pandas as pd

from src.prepare import resolve_stages


def test_configured_list_is_returned_as_is():
    """Если список в config задан — возвращается он, данные не важны."""
    stage = pd.Series(["NEW", "C15:NEW", "WON"])

    result = resolve_stages(stage, ["C15:NEW"], "NEW")

    assert result == ["C15:NEW"]


def test_empty_list_finds_new_stages_automatically():
    """Пустой список — находим "NEW" и "<воронка>:NEW" в данных."""
    stage = pd.Series(["NEW", "C15:NEW", "C15:WON", "LOSE"])

    result = resolve_stages(stage, [], "NEW")

    assert result == ["C15:NEW", "NEW"]  # функция возвращает отсортированный список


def test_custom_stage_ending_with_new_is_not_new():
    """UC_RENEW заканчивается на NEW, но новой стадией не является."""
    stage = pd.Series(["NEW", "UC_RENEW", "C15:UC_RENEW"])

    result = resolve_stages(stage, [], "NEW")

    assert result == ["NEW"]


def test_interface_stage_names_are_found_automatically():
    """В CSV из интерфейса стадии подписаны словами: «Новая», «Сделка успешна»."""
    stage = pd.Series(["Новая", "Подготовка документов", "Сделка успешна"])

    assert resolve_stages(stage, [], "NEW") == ["Новая"]
    assert resolve_stages(stage, [], "WON") == ["Сделка успешна"]


def test_warning_when_configured_stages_are_not_in_data(capsys):
    """Список из config не совпал с данными — предупреждение с подсказкой."""
    stage = pd.Series(["NEW", "C2:NEW", "WON"])

    result = resolve_stages(stage, ["C15:NEW"], "NEW")

    assert result == ["C15:NEW"]  # список из config всё равно главный
    out = capsys.readouterr().out
    assert "ВНИМАНИЕ" in out
    assert "C2:NEW, NEW" in out  # подсказка: какие стадии есть в данных
