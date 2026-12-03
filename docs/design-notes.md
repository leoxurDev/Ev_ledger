# Design Notes

## Pure Calculation Boundary

All session energy/cost math, `Decimal` rounding (`ROUND_HALF_UP`), Indian rupee digit grouping (`format_inr`), DC streak detection (`compute_dc_streak`), and spreadsheet-safe CSV cell sanitization live in `charging/calculations.py` with zero Django imports. This allows standalone verification via `python -m unittest charging.test_calculations`.

## Grouped Dashboard Queries

Dashboard and car-detail summaries in `charging/queries.py` avoid per-car N+1 queries by executing:
1. One query for the user's `OwnedCar` records.
2. One grouped `values("car_id", "charger_type").annotate(...)` query for session counts, energy, and spend.
3. One grouped `TruncMonth("charged_at", tzinfo=IST)` query for the trailing 6 IST calendar months.
4. One batched session query ordered by `("car_id", "-charged_at", "-id")` capped in memory at 51 rows per car for recent sessions, battery-range bars, and DC streak detection.

## Security & PWA Cache Isolation

- `DEBUG` defaults to `False`, and `config/settings.py` raises `ImproperlyConfigured` if `SECRET_KEY` is missing or left as the placeholder when `DEBUG=False`.
- `PrivateNoStoreMiddleware` attaches `Cache-Control: private, no-store, no-cache, must-revalidate, max-age=0` to dynamic/authenticated responses.
- The service worker (`/sw.js`) caches only `/static/...`, `/manifest.webmanifest`, and `/offline/`. Navigation requests while offline fall back to `/offline/`, which explicitly states offline charge entry is unsupported.
- Staff-only SQLite backups use Python's `sqlite3.Connection.backup()` to an isolated temporary file cleaned up immediately after streaming; non-staff requests receive HTTP `403`.
