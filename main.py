
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RAW = DATA / "raw"

TEHRAN = ZoneInfo("Asia/Tehran")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Accept": "application/json,text/plain,*/*",
    "Referer": "https://www.tsetmc.com/",
}

TIMEOUT = (5, 12)


def create_session():
    s = requests.Session()
    s.headers.update(HEADERS)

    retry = Retry(
        total=1,
        connect=1,
        read=0,
        status=1,
        backoff_factor=0.5,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
        raise_on_status=False,
    )

    adapter = HTTPAdapter(max_retries=retry)
    s.mount("https://", adapter)
    s.mount("http://", adapter)

    return s


def save_raw(name, content, extension):
    path = RAW / f"{name}.{extension}"

    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content, encoding="utf-8")

    return path


def fetch_json(s, name, url):
    started = time.monotonic()

    response = s.get(url, timeout=TIMEOUT)
    response.raise_for_status()

    data = response.json()

    if not isinstance(data, (dict, list)) or not data:
        raise ValueError("پاسخ JSON خالی یا نامعتبر است")

    save_raw(
        name,
        json.dumps(data, ensure_ascii=False, indent=2),
        "json",
    )

    if isinstance(data, list):
        count = len(data)
    else:
        count = len(data)

    return {
        "status": "ok",
        "http_status": response.status_code,
        "records": count,
        "elapsed_seconds": round(time.monotonic() - started, 2),
        "url": url,
    }


def fetch_text(s, name, url):
    started = time.monotonic()

    response = s.get(url, timeout=TIMEOUT)
    response.raise_for_status()

    body = response.text

    if not body.strip():
        raise ValueError("پاسخ خالی است")

    save_raw(name, body, "txt")

    return {
        "status": "ok",
        "http_status": response.status_code,
        "bytes": len(response.content),
        "elapsed_seconds": round(time.monotonic() - started, 2),
        "url": url,
    }


def record_error(result, source, error):
    message = str(error)

    result["sources"][source] = {
        "status": "error",
        "error": message,
    }

    result["errors"].append({
        "source": source,
        "error": message,
    })

    print(f"ERROR [{source}]: {message}")


def main():
    DATA.mkdir(parents=True, exist_ok=True)
    RAW.mkdir(parents=True, exist_ok=True)

    now = datetime.now(timezone.utc)

    result = {
        "schema_version": 2,
        "received_at_utc": now.isoformat(),
        "received_at_tehran": now.astimezone(TEHRAN).isoformat(),
        "sources": {},
        "errors": [],
    }

    s = create_session()

    market_url = (
        "https://cdn.tsetmc.com/api/ClosingPrice/GetMarketWatch"
        "?market=0&industrialGroup="
        "&paperTypes%5B0%5D=1&paperTypes%5B1%5D=2"
        "&paperTypes%5B2%5D=3&paperTypes%5B3%5D=4"
        "&paperTypes%5B4%5D=5&paperTypes%5B5%5D=6"
        "&paperTypes%5B6%5D=7&paperTypes%5B7%5D=8"
        "&paperTypes%5B8%5D=9&showTraded=false"
        "&withBestLimits=true&hEven=0&RefID=0"
    )

    legacy_url = (
        "https://old.tsetmc.com/tsev2/data/MarketWatchInit.aspx?h=0&r=0"
    )

    # 1. TSETMC اصلی
    market_ok = False

    try:
        info = fetch_json(s, "tsetmc_market_watch", market_url)

        if info["records"] == 0:
            raise ValueError("تعداد رکوردهای بازار صفر است")

        result["sources"]["tsetmc_market_watch"] = info
        market_ok = True

    except Exception as error:
        record_error(result, "tsetmc_market_watch", error)

    # 2. مسیر جایگزین TSETMC
    if not market_ok:
        try:
            info = fetch_text(s, "tsetmc_legacy_market_watch", legacy_url)

            result["sources"]["tsetmc_legacy_market_watch"] = info
            market_ok = True

        except Exception as error:
            record_error(result, "tsetmc_legacy_market_watch", error)

    # 3. کدال
    codal_url = (
        "https://search.codal.ir/api/search/v2/q"
        "?PageNumber=1&PageSize=20"
    )

    try:
        result["sources"]["codal_recent"] = fetch_json(
            s, "codal_recent", codal_url
        )

    except Exception as error:
        record_error(result, "codal_recent", error)

    # 4. فیپیران - فعلاً فقط بررسی دسترسی
    try:
        result["sources"]["fipiran_site"] = fetch_text(
            s,
            "fipiran_site",
            "https://www.fipiran.ir/",
        )

    except Exception as error:
        record_error(result, "fipiran_site", error)

    # وضعیت نهایی جمع‌آوری
    result["market_data_status"] = (
        "success" if market_ok else "failed"
    )

    result["overall_status"] = (
        "success" if market_ok else "failed"
    )

    result["note"] = (
        "TSETMC market data is the required market source. "
        "Codal is a recent-search endpoint. "
        "FIPIRAN is availability-only; NAV extraction "
        "is not implemented yet."
    )

    # ذخیره آخرین گزارش
    latest_path = DATA / "latest.json"

    latest_path.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    # افزودن گزارش به تاریخچه
    history_path = DATA / "history.jsonl"

    with history_path.open("a", encoding="utf-8") as file:
        file.write(
            json.dumps(result, ensure_ascii=False) + "\n"
        )

    print("\n========== COLLECTION RESULT ==========")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print("========================================")

    if market_ok:
        print("MARKET DATA COLLECTION: SUCCESS")
    else:
        print("MARKET DATA COLLECTION: FAILED")
        print("Diagnostic report was saved successfully.")

    s.close()


if __name__ == "__main__":
    main()
