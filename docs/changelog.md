# Changelog

## 1.0.0

- Initial release of EV Charge Log on Python 3.12 + Django 5.2 LTS + SQLite.
- Added username/password accounts (10-character minimum), auto-seeded example tariffs, and staff-only consistent SQLite backup download.
- Added idempotent `load_cars` command (with clearly labelled starter fallback when `indian_evs.json` is absent), garage management, and manual manufacturer cycle-reading CSV import.
- Added pure Python `charging/calculations.py`, percent/kWh session modes, rate snapshotting, grouped IST dashboard queries, inline SVG charts, Indian rupee formatting, DC streak reminders, and spreadsheet-safe CSV export.
- Added installable PWA manifest, root-scoped service worker, offline fallback, `generate_vapid_keys`, and best-effort Web Push alerts for crossing the 3-DC streak threshold.
- Added responsive layout across 200x200 glance view, mobile, tablet, desktop, 1280x480 high-contrast Dashboard mode, 4K, and 8K viewports with pre-paint light/dark theme persistence.
