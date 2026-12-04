"""Подготовка данных: производные поля и проверка заполненности."""

import os

import numpy as np
import pandas as pd

from .config import (
    CALL_SOURCES,
    CLIENT_TZ,
    CSV_COLUMNS,
    KEEP_COLUMNS,
    MANAGERS_MAP_FILE,
    NEW_PIPELINE,
    STUCK_MIN_HOURS,
    STUCK_STAGES,
    WHATSAPP_PATTERNS,
    WHATSAPP_SOURCES,
    WON_STAGES,
)

# Стандартные названия стадий в выгрузке из интерфейса Битрикс24 (русский язык).
UI_STAGE_NAMES = {"NEW": "Новая", "WON": "Сделка успешна"}


def resolve_stages(stage: pd.Series, configured: list[str], suffix: str) -> list[str]:
    """Возвращает стадии из config, а если список пуст — найденные автоматически.

    Автоматически берётся стадия, равная suffix ("NEW"), оканчивающаяся
    на ":" + suffix ("C15:NEW") или со стандартным названием из интерфейса
    («Новая»). Пользовательские стадии вроде UC_RENEW не подходят, хотя тоже
    заканчиваются на NEW.
    Если список задан, но ни одной его стадии в данных нет — печатает
    предупреждение: скорее всего, config остался от другого портала.
    """
    found = sorted(
        s for s in stage.unique()
        if s == suffix or s.endswith(":" + suffix) or s == UI_STAGE_NAMES.get(suffix)
    )
    if not configured:
        return found
    if not stage.isin(configured).any():
        print(f"\nВНИМАНИЕ: в данных нет ни одной стадии из config ({', '.join(configured)}).")
        print(f"Похожие стадии в данных: {', '.join(found) or 'нет'}. "
              "Проверь списки стадий в src/config.py.")
    return list(configured)


def _read_csv(path: str) -> pd.DataFrame:
    """Читает CSV в UTF-8 или Windows-1251, с разделителем "," или ";".

    Разделитель определяется по строке заголовков: какого символа там больше.
    """
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            with open(path, encoding=encoding) as f:
                header = f.readline()
            sep = ";" if header.count(";") > header.count(",") else ","
            return pd.read_csv(path, sep=sep, encoding=encoding)
        except UnicodeDecodeError:
            continue
    raise ValueError(f"{path}: кодировка не UTF-8 и не Windows-1251")


def _to_number(s: pd.Series) -> pd.Series:
    """Превращает суммы вида "1 500 000,50" в числа; нечисловое — в NaN."""
    if pd.api.types.is_numeric_dtype(s):
        return s
    cleaned = s.astype(str).str.replace(r"\s", "", regex=True).str.replace(",", ".")
    return pd.to_numeric(cleaned, errors="coerce")


def _anonymize_managers(s: pd.Series) -> tuple[pd.Series, pd.DataFrame | None]:
    """Если в колонке имена, а не числовые ID, заменяет их на «Менеджер 1», «Менеджер 2»…

    Номер выдаётся по порядку первого появления в файле. Возвращает пару:
    новую колонку и таблицу соответствия «менеджер → имя». Если в колонке
    числовые ID, колонка не меняется, а вместо таблицы — None.
    """
    if pd.to_numeric(s, errors="coerce").notna().sum() == s.notna().sum():
        return s, None
    codes, names = pd.factorize(s)
    labels = [f"Менеджер {i + 1}" for i in range(len(names))]
    anon = pd.Series([labels[c] if c >= 0 else None for c in codes], index=s.index)
    return anon, pd.DataFrame({"менеджер": labels, "имя": names})


def load(path: str, save_managers_map: bool = True) -> pd.DataFrame:
    """Читает выгрузку (csv или xlsx) и приводит её к единому виду.

    Русские названия колонок из интерфейса Битрикс24 переименовываются
    в коды API (см. CSV_COLUMNS), имена ответственных — в «Менеджер N». Соответствие «Менеджер N → имя»
    сохраняется в MANAGERS_MAP_FILE рядом с выгрузкой (только если были имена).
    save_managers_map=False — не сохранять соответствие: так запускается пример,
    чтобы он не затёр файл от настоящей выгрузки в той же папке.
    Колонки не из KEEP_COLUMNS (комментарии, контакты и т. п.) удаляются сразу.
    """
    df = _read_csv(path) if path.endswith(".csv") else pd.read_excel(path)
    df.columns = [str(c).strip() for c in df.columns]
    df = df.rename(columns=CSV_COLUMNS)
    # Белый список: остаются только нужные анализу колонки (см. KEEP_COLUMNS).
    df = df[[c for c in KEEP_COLUMNS if c in df]]
    if "ASSIGNED_BY_ID" in df:
        anon, mapping = _anonymize_managers(df["ASSIGNED_BY_ID"])
        df["ASSIGNED_BY_ID"] = anon
        if mapping is not None and save_managers_map:
            map_path = os.path.join(os.path.dirname(path), MANAGERS_MAP_FILE)
            mapping.to_csv(map_path, index=False, encoding="utf-8-sig")
            print(f"Соответствие менеджеров сохранено: {map_path} (не публиковать)")
    return df


def _to_datetime(s: pd.Series) -> pd.Series:
    """Даты из API ("2024-05-01T10:00:00+03:00") и из интерфейса ("01.05.2024 10:00:00").

    Дата без часового пояса — и из интерфейса, и ISO вроде "2024-05-01 10:00:00" —
    считается временем клиента (CLIENT_TZ). Результат всегда в UTC.
    """
    try:
        parsed = pd.to_datetime(s, format="ISO8601", utc=True)
    except ValueError:
        return _client_time_to_utc(pd.to_datetime(s, dayfirst=True))
    # utc=True принял ISO-даты без пояса за UTC — пересчитываем их как время клиента.
    # Пояс записан в конце строки: "Z", "+05:00" или "+0500".
    naive = ~s.astype(str).str.contains(r"(?:Z|[+-]\d{2}:?\d{2})$", regex=True)
    if naive.any():
        parsed[naive] = _client_time_to_utc(parsed[naive].dt.tz_localize(None))
    return parsed


def _client_time_to_utc(local: pd.Series) -> pd.Series:
    """Даты без пояса считает временем клиента (CLIENT_TZ) и переводит в UTC."""
    # nonexistent/ambiguous — на случай часа перевода часов (летнее время).
    local = local.dt.tz_localize(CLIENT_TZ, nonexistent="shift_forward", ambiguous="NaT")
    return local.dt.tz_convert("UTC")


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """Добавляет производные колонки: канал, воронку, флаги стадий, лаг.

    Возвращает копию исходного DataFrame с колонками:
    created, modified, lag_hours, channel, pipeline, is_old_enough, is_stuck, is_won.
    is_old_enough — с создания до среза прошло больше STUCK_MIN_HOURS;
    застрявшей считается только такая заявка, и только такие входят в доли.
    Колонка не создаётся, если в данных нет исходной колонки для неё.
    Суммы OPPORTUNITY приводятся к числам.
    """
    df = df.copy()
    # Суммы — в числа здесь, а не в load(): выгрузка через --fetch идёт мимо
    # load(), а REST API отдаёт суммы строками ("150000.00").
    if "OPPORTUNITY" in df:
        df["OPPORTUNITY"] = _to_number(df["OPPORTUNITY"])
    if "DATE_CREATE" in df:
        df["created"] = _to_datetime(df["DATE_CREATE"])
    if "DATE_MODIFY" in df:
        df["modified"] = _to_datetime(df["DATE_MODIFY"])

    if "created" in df and "modified" in df:
        # ВАЖНО: это НЕ время ответа. DATE_MODIFY — последнее изменение,
        # а не первое касание. Значение годится только как верхняя оценка.
        df["lag_hours"] = (df["modified"] - df["created"]).dt.total_seconds() / 3600

    if "SOURCE_ID" in df:
        src = df["SOURCE_ID"].astype(str)
        df["channel"] = np.select(
            [src.str.contains(WHATSAPP_PATTERNS, case=False, na=False, regex=True)
             | df["SOURCE_ID"].isin(WHATSAPP_SOURCES),
             df["SOURCE_ID"].isin(CALL_SOURCES)],
            ["WhatsApp", "Звонок"],
            default="Прочее",
        )

    if "STAGE_ID" in df:
        stage = df["STAGE_ID"].astype(str)
        if "PIPELINE_NAME" in df:
            # В CSV из интерфейса воронка уже подписана названием.
            df["pipeline"] = df["PIPELINE_NAME"].fillna("—").astype(str)
        else:
            df["pipeline"] = np.where(
                stage.str.startswith(f"{NEW_PIPELINE}:"), f"новая ({NEW_PIPELINE})", "старая"
            )
        if "created" in df and "modified" in df:
            # Срез — самая поздняя дата изменения в данных (как в отчётах).
            age = df["modified"].max() - df["created"]
            df["is_old_enough"] = age > pd.Timedelta(hours=STUCK_MIN_HOURS)
        else:
            df["is_old_enough"] = True  # без дат возраст не узнать — учитываем все
        on_stuck_stage = stage.isin(resolve_stages(stage, STUCK_STAGES, "NEW"))
        df["is_stuck"] = on_stuck_stage & df["is_old_enough"]
        df["is_won"] = stage.isin(resolve_stages(stage, WON_STAGES, "WON"))
    return df


def field_coverage(df: pd.DataFrame) -> None:
    """Печатает заполненность полей. Проверять ДО того, как строить на поле выводы."""
    print("\n" + "=" * 60)
    print("ЗАПОЛНЕННОСТЬ ПОЛЕЙ")
    print("=" * 60)
    for col in ("SOURCE_ID", "OPPORTUNITY", "ASSIGNED_BY_ID"):
        if col not in df:
            continue
        filled = df[col].notna()
        if col == "OPPORTUNITY":
            filled &= df[col].fillna(0) > 0
        print(f"{col:<18} {filled.sum():>6} / {len(df)}  ({filled.mean() * 100:.1f}%)")
    print("\nЕсли заполненность ниже ~50% — на поле нельзя строить выводы.")
