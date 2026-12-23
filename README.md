# Iran Market Data Collector

A first-stage GitHub Actions collector for TSETMC market-watch snapshots, recent Codal search results, and a FIPIRAN availability check.

## Install

Copy the contents of this folder into the root of `Apla68/iran-market-data`, preserving `.github/workflows/market-data.yml`. Commit the files to the `main` branch.

## Run

Open **Actions → Iran Market Data Collector → Run workflow**. The first run may take a few minutes. A successful run should create/update `data/latest.json`, append `data/history.jsonl`, preserve raw responses in `data/raw/`, and upload an artifact.

## Schedule

Scheduled runs are configured for 09:15, 11:30, 12:45, and 21:30 Tehran time, Saturday through Wednesday. GitHub scheduled workflows are not guaranteed to start at the exact minute and public holidays are not excluded.

## Important limitations

- TSETMC's public CDN API is undocumented and may change or block requests. A legacy endpoint is attempted as a fallback.
- Codal is a recent-search feed, not a complete disclosure archive.
- FIPIRAN is currently checked for reachability only. NAV and fund data are NOT extracted yet.
- This is data collection, not an investment signal engine. No live monitoring is claimed until real workflow runs are verified.
