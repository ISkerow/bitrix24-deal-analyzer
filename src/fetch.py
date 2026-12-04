"""Выгрузка сделок из Bitrix24 REST API.

Токен берётся только из переменной окружения BITRIX_WEBHOOK —
в коде и в репозитории его быть не должно.
"""

import os
import sys
import time

import pandas as pd

from .config import RAW_XLSX

FIELDS = [
    "ID", "SOURCE_ID", "STAGE_ID", "CATEGORY_ID",
    "DATE_CREATE", "DATE_MODIFY",
    "ASSIGNED_BY_ID", "OPPORTUNITY", "CLOSED",
]

# Bitrix24 пропускает примерно 2 запроса в секунду, поэтому пауза между страницами 0,5 с.
PAGE_DELAY = 0.5
# Если лимит всё же превышен (QUERY_LIMIT_EXCEEDED) — подождать и повторить один раз.
RATE_LIMIT_DELAY = 2.0


def fetch_deals(out_path: str = RAW_XLSX) -> pd.DataFrame:
    """Постранично выгружает все сделки портала и сохраняет их в xlsx.

    Возвращает выгрузку как DataFrame. Завершает процесс с ошибкой,
    если не задан BITRIX_WEBHOOK или API вернул ошибку.
    """
    base = os.environ.get("BITRIX_WEBHOOK", "").strip()  # без случайных пробелов
    if not base:
        sys.exit("Не задана переменная окружения BITRIX_WEBHOOK")

    import requests

    # Адрес вебхука работает и со слэшем в конце, и без него.
    url = base.rstrip("/") + "/crm.deal.list"
    params = {f"select[{i}]": f for i, f in enumerate(FIELDS)}

    rows, start, page = [], 0, 1
    retried = False
    while True:
        params["start"] = start
        r = requests.get(url, params=params, timeout=30)
        # Адрес вебхука в сообщения не попадает: в нём токен.
        try:
            data = r.json()
        except ValueError:  # вместо JSON пришла, например, HTML-страница ошибки
            sys.exit(f"Ошибка API: HTTP {r.status_code}, ответ не в формате JSON")
        if data.get("error") == "QUERY_LIMIT_EXCEEDED" and not retried:
            retried = True
            time.sleep(RATE_LIMIT_DELAY)
            continue
        retried = False
        if "error" in data:
            sys.exit(f"Ошибка API: {data.get('error_description') or data['error']}")
        if not r.ok:
            sys.exit(f"Ошибка API: HTTP {r.status_code}")

        rows.extend(data.get("result", []))
        print(f"страница {page}: всего {len(rows)}")
        page += 1

        if "next" not in data:
            break
        start = data["next"]
        time.sleep(PAGE_DELAY)

    df = pd.DataFrame(rows)
    df.to_excel(out_path, index=False)
    print(f"сохранено: {out_path}  ({len(df)} строк)")
    return df
