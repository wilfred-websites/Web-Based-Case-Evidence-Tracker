# Web-Based Case Evidence Tracker

A Flask app for logging case evidence, keeping items organized by case, and finding them later with search, filters, and sorting.

Each signed-in user works with their own records. An evidence item can be a photo, a document, or a text note, with an optional file attached.

## Features

- Register, log in, and log out
- Dashboard with totals by type, the 10 most recent items, and a count per case number
- Add, edit, and delete evidence
- Search across name, description, and case number
- Filter by evidence type and case number
- Sort by collection date (newest or oldest), name, or case number
- File uploads for `png`, `jpg`, `jpeg`, `gif`, `pdf`, `txt`, `doc`, and `docx` (16 MB max)
- Auto-generated evidence IDs in the form `EV-YYYY-XXXXX`
- Classification (`CLASSIFIED`, `CONFIDENTIAL`, `UNCLASSIFIED`) and status (`ACTIVE`, `ARCHIVED`, `PENDING`)
- JSON stats for dashboard charts (`/api/stats`)

Evidence list, edit, and delete routes only return items created by the current user.

## Routes

| Method | Path | Description |
| --- | --- | --- |
| GET | `/` | Redirects to the dashboard if logged in, otherwise to login |
| GET, POST | `/login` | Sign in |
| GET, POST | `/register` | Create an account |
| GET | `/logout` | Sign out |
| GET | `/dashboard` | Summary counts, recent evidence, and cases |
| GET | `/evidence` | List evidence; supports `search`, `type`, `case`, and `sort` query params |
| GET, POST | `/evidence/add` | Create an evidence item and optional file |
| GET, POST | `/evidence/<id>/edit` | Update an evidence item and optional file |
| POST | `/evidence/<id>/delete` | Delete an evidence item and its file |
| GET | `/uploads/<filename>` | Serve an uploaded file (login required) |
| GET | `/api/stats` | Evidence counts by type and by case |

Sort values on `/evidence`: `date_desc` (default), `date_asc`, `name`, `case`.

## Tech stack

- Python
- Flask
- Flask-SQLAlchemy with SQLite (`evidence_tracker.db`)
- Flask-Login for sessions
- Werkzeug for password hashing and safe upload filenames
- Jinja templates (called from the routes; the template files are not in this repo yet)

`app.py` holds the Flask app, the `User` and `Evidence` models, auth, CRUD routes, file handling, and the stats API. On startup it creates tables if needed and can add missing `evidence` columns on older SQLite databases.

Uploaded files go in an `uploads/` folder, which the app creates if it does not exist.

## Setup

```bash
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install flask flask-sqlalchemy flask-login
python app.py
```

The development server runs at [http://127.0.0.1:5000](http://127.0.0.1:5000).

On first run, if there are no users yet, the app creates a default account: username `admin`, password `admin`. Change that password before using the app for anything real. The secret key in `app.py` is a placeholder and should be replaced for production.

## Current status

The backend in `app.py` is in this repository. The HTML templates it renders (`login.html`, `register.html`, `dashboard.html`, `evidence_list.html`, `add_evidence.html`, `edit_evidence.html`) and any static CSS or JavaScript are not included yet. Until those files are added under `templates/` (and `static/` if needed), pages that call `render_template` will not load.
