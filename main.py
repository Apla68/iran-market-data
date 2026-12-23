
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# Correct repository root: main.py is in the repository root.
ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data"
RAW = DATA / "raw"

TEHRAN = ZoneInfo("Asia/Tehran")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/131.0 Safari/537.36",
    "Accept": "application/json,text/plain,*/*",
    "Referer": "https://www.tsetmc.com/",
}


def session():
    s = requests.Session()
    s.headers.update(HEADERS)

    retry = Retry(
        total=3,
        connect=3,
        read=3,
        backoff_factor=1,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET"],
    )

    s.mount("https://", HTTPAdapter(max_retries=retry))
    s.mount("http://", HTTPAdapter(max_retries=retry))
    return s


def fetch_json(s, name, url):
    started = time.monotonic()
    r = s.get(url, timeout=(10, 35))
    r.raise_for_status()

    data = r.json()

    if not isinstance(data, (dict, list)) or not data:
        raise ValueError(f"{name}: empty or unexpected JSON")

    (RAW / f"{name}.json").write_text(
        json.dumps(data, ensure_ascii=False),
        encoding="utf-8",
    )

    payload = (
        next(iter(data.values()))
        if isinstance(data, dict) and len(data) == 1
        else data
    )

    count = len(payload) if isinstance(payload, (list, dict)) else None

    return {
        "status": "ok",
        "http_status": r.status_code,
        "records": count,
        "elapsed_seconds": round(time.monotonic() - started, 2),
        "url": url,
    }


def fetch_text(s, name, url):
    started = time.monotonic()
    r = s.get(url, timeout=(10, 35))
    r.raise_for_status()

    body = r.text

    if not body.strip():
        raise ValueError(f"{name}: empty response")

    (RAW / f"{name}.txt").write_text(body, encoding="utf-8")

    return {
        "status": "ok",
        "http_status": r.status_code,
        "bytes": len(r.content),
        "elapsed_seconds": round(time.monotonic() - started, 2),
        "url": url,
    }


def main():
    RAW.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)

    now_utc = datetime.now(timezone.utc)

    result = {
        "schema_version": 1,
        "received_at_utc": now_utc.isoformat(),
        "received_at_tehran": now_utc.astimezone(TEHRAN).isoformat(),
        "sources": {},
        "errors": [],
    }

    s = session()

    market_url = (
        "https://cdn.tsetmc.com/api/ClosingPrice/GetMarketWatch?market=0&industrialGroup="
        "&paperTypes%5B0%5D=1&paperTypes%5B1%5D=2&paperTypes%5B2%5D=3&paperTypes%5B3%5D=4"
        "&paperTypes%5B4%5D=5&paperTypes%5B5%5D=6&paperTypes%5B6%5D=7&paperTypes%5B7%5D=8"
        "&paperTypes%5B8%5D=9&showTraded=false&withBestLimits=true&hEven=0&RefID=0"
    )

    try:
        result["sources"]["tsetmc_market_watch"] = fetch_json(
            s, "tsetmc_market_watch", market_url
        )

        if result["sources"]["tsetmc_market_watch"].get("records") == 0:
            raise ValueError("TSETMC market watch returned zero records")

    except Exception as e:
        result["errors"].append({
            "source": "tsetmc_market_watch",
            "error": str(e),
        })

        try:
            fallback = (
                "https://old.tsetmc.com/tsev2/data/MarketWatchInit.aspx?h=0&r=0"
            )

            result["sources"]["tsetmc_legacy_market_watch"] = fetch_text(
                s, "tsetmc_legacy_market_watch", fallback
            )

        except Exception as e2:
            result["errors"].append({
                "source": "tsetmc_legacy_market_watch",
                "error": str(e2),
            })

    codal_url = (
        "https://search.codal.ir/api/search/v2/q?PageNumber=1&PageSize=20"
    )

    try:
        result["sources"]["codal_recent"] = fetch_json(
            s, "codal_recent", codal_url
        )

    except Exception as e:
        result["errors"].append({
            "source": "codal_recent",
            "error": str(e),
        })

    # FIPIRAN availability check only; NAV extraction is not implemented yet.
    try:
        result["sources"]["fipiran_site"] = fetch_text(
            s, "fipiran_site", "https://www.fipiran.ir/"
        )

    except Exception as e:
        result["errors"].append({
            "source": "fipiran_site",
            "error": str(e),
        })

    good_market = any(
        result["sources"].get(k, {}).get("status") == "ok"
        for k in (
            "tsetmc_market_watch",
            "tsetmc_legacy_market_watch",
        )
    )

    result["overall_status"] = "success" if good_market else "failed"

    result["note"] = (
        "FIPIRAN is availability-only; "
        "no NAV extraction is implemented in this first version."
    )

    (DATA / "latest.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    with (DATA / "history.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(result, ensure_ascii=False) + "\n")

    print(json.dumps(result, ensure_ascii=False, indent=2))

    if not good_market:
        sys.exit(1)


if __name__ == "__main__":
    main()
  
