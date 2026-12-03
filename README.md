# EV Charge Log

Private, self-hosted Django 5.2 LTS + SQLite web application and installable PWA for tracking Indian EV charging sessions, tariffs, battery equivalent cycles, manufacturer cycle-reading CSV imports, and consecutive DC charging reminders.

## Stack & Architecture

- **Runtime**: Python 3.12+, Django 5.2 LTS (`Django==5.2.20`), SQLite
- **Static & Config**: WhiteNoise (`CompressedStaticFilesStorage`), `python-dotenv`
- **Optional Web Push**: `pywebpush` (VAPID)
- **Frontend**: Server-rendered Django templates, hand-written CSS (`static/css/app.css`), vanilla JS (`static/js/app.js`, `static/js/push.js`), inline SVG charts, self-hosted Inter fonts (`static/fonts/`) with Helvetica Neue preferred
- **Apps**:
  - `config/`: settings, root URLs, security/cache middleware, WSGI/ASGI, version constants
  - `accounts/`: signup, login, POST logout, password change, user settings, staff-only SQLite backup
  - `garage/`: Indian EV catalogue (`load_cars`), owned cars, manufacturer cycle-reading CSV imports
  - `charging/`: tariffs, charging sessions, pure Python `calculations.py` (no Django imports), grouped `queries.py`, SVG `charts.py`, CSV `exports.py`, dev-only `seed_demo`
  - `notifications/`: Web App Manifest, root-scoped service worker, offline fallback, VAPID keygen & Web Push

## Local Setup (macOS / Linux)

```zsh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
# Edit .env: set DEBUG=True and a random SECRET_KEY for local dev
python manage.py migrate
python manage.py load_cars
python manage.py collectstatic --noinput
python manage.py runserver
```

## Local Setup (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
Copy-Item .env.example .env
# Edit .env: set DEBUG=True and a random SECRET_KEY for local development
python manage.py migrate
python manage.py load_cars
python manage.py collectstatic --noinput
python manage.py runserver
```

Optional development demo data (only runs when `DEBUG=True`):

```powershell
python manage.py seed_demo
```

Optional Web Push VAPID key generation:

```powershell
python manage.py generate_vapid_keys
```

## Catalogue Note

If the 63-entry reference `indian_evs.json` file is placed in the project root, `python manage.py load_cars` loads and updates all entries idempotently by `(brand, model, variant)`. When `indian_evs.json` is absent, `load_cars` loads the clearly labelled 10-entry starter catalogue in [indian_evs_starter.json](file:///Users/hariprasathm/Desktop/Ev_project/garage/data/indian_evs_starter.json), marking gross pack capacities honestly and leaving unverified specs unknown.

## Documentation

- [User Guide](file:///Users/hariprasathm/Desktop/Ev_project/docs/user-guide.md)
- [Design Notes](file:///Users/hariprasathm/Desktop/Ev_project/docs/design-notes.md)
- [PythonAnywhere WSGI Deployment Guide](file:///Users/hariprasathm/Desktop/Ev_project/docs/pythonanywhere-deployment.md)
- [Changelog](file:///Users/hariprasathm/Desktop/Ev_project/docs/changelog.md)
