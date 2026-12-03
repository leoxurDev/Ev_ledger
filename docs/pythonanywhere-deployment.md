# PythonAnywhere WSGI Deployment Guide

> Note: PythonAnywhere live hosting has not been executed in this local verification environment; verify each command on your PythonAnywhere Bash console during deployment.

## 1. Environment & Virtualenv

1. Clone or upload the project into e.g. `/home/<username>/Ev_project`.
2. Create a Python 3.12 virtualenv and install pinned runtime dependencies (Playwright is dev-only and does not need to be installed on PythonAnywhere):
   ```bash
   mkvirtualenv --python=/usr/bin/python3.12 evlog
   pip install -r requirements.txt
   ```
3. Create `/home/<username>/Ev_project/.env` with production values:
   ```ini
   DEBUG=False
   SECRET_KEY=<long-random-production-secret>
   ALLOWED_HOSTS=<username>.pythonanywhere.com
   CSRF_TRUSTED_ORIGINS=https://<username>.pythonanywhere.com
   SQLITE_DB_PATH=/home/<username>/Ev_project/db.sqlite3
   SESSION_COOKIE_SECURE=True
   CSRF_COOKIE_SECURE=True
   SECURE_SSL_REDIRECT=False
   ```
   (On PythonAnywhere, HTTPS termination happens at the front-end proxy and can be enforced in the Web tab via **Force HTTPS**.)

## 2. Database Migrations, Catalogue, and Static Files

```bash
cd /home/<username>/Ev_project
python manage.py check
python manage.py migrate
python manage.py load_cars
python manage.py collectstatic --noinput
python manage.py createsuperuser
```

## 3. WSGI Configuration

In the PythonAnywhere **Web** tab, configure the WSGI file (`/var/www/<username>_pythonanywhere_com_wsgi.py`):

```python
import os
import sys
from pathlib import Path

project_home = Path("/home/<username>/Ev_project")
if str(project_home) not in sys.path:
    sys.path.insert(0, str(project_home))

from dotenv import load_dotenv
load_dotenv(project_home / ".env")

os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings"

from django.core.wsgi import get_wsgi_application
application = get_wsgi_application()
```

WhiteNoise serves `/static/` directly from `STATIC_ROOT` (`staticfiles/`), or you can additionally map `/static/` to `/home/<username>/Ev_project/staticfiles` in the PythonAnywhere Web tab.

## 4. HTTPS & Staff-Only Backups

- Enable **Force HTTPS** in the PythonAnywhere Web tab so `SESSION_COOKIE_SECURE=True`, `CSRF_COOKIE_SECURE=True`, Service Worker registration, and Web Push requirements are met.
- Staff users (`is_staff=True`) can download consistent SQLite snapshots from **Settings -> Download SQLite backup** (`/accounts/settings/backup/`). Never copy `db.sqlite3` into `static/` or `staticfiles/`.

## 5. Web Push Limitations on PythonAnywhere

- Standard PythonAnywhere free-tier accounts restrict outbound HTTP/HTTPS connections to an allowlist; outbound Web Push delivery to FCM (`fcm.googleapis.com`), Mozilla autopush, or Apple Push endpoints may fail or be blocked on free accounts unless using a paid account with unrestricted outbound internet access.
- Even when push endpoints are unreachable or keys are unset, session logging continues normally without losing data, and the in-app DC streak reminder still appears on the dashboard and car detail page.
- Generate VAPID keys with `python manage.py generate_vapid_keys` and add `VAPID_PUBLIC_KEY`, `VAPID_PRIVATE_KEY`, and `VAPID_SUBJECT` to `.env`.
