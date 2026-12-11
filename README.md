# Chivalry Concepts Portfolio

A Django portfolio site for **Chivalry Concepts**, a creative studio currently
showcasing graphic design work. The project is being developed in controlled
phases toward a professional creative and technical portfolio covering both
**Graphic Design** and **Web Development**.

This repository has completed **Phase 1: Data Model and Admin CMS** and
**Phase 2: Public Browsing**. Existing pages, copy, layout and visual styling
remain an early prototype and are intentionally left unchanged until later
phases.

## Overview

The application is a server-rendered Django site with:

- A homepage highlighting featured projects.
- A works listing of all projects.
- A project detail page with a supporting image gallery.
- An about page.
- A Django admin CMS for managing disciplines, categories, tags, technologies,
  projects, and gallery images.

Project data is managed through the Django admin and stored locally (SQLite
database and local media files). Projects are classified by a required
discipline and category, can have tags and technologies, and use a
draft/published workflow for public visibility. Gallery images are managed
inline with captions, alt text and display order.

## Content Management (Phase 1)

Phase 1 adds a Django admin CMS for the portfolio content:

- **Disciplines** group work into areas such as Graphic Design and Web
  Development.
- **Categories** belong to a discipline and classify individual projects.
- **Tags** and **technologies** provide optional cross-project metadata.
- **Projects** include a title, slug, summary, description, cover image,
  design process, optional live and GitHub links, featured flag and
  draft/published status.
- **Gallery images** are managed inline on each project with caption, alt text
  and display order.

Public pages only display projects with **Published** status; drafts return 404
and are excluded from the homepage and works listing.

## Public Browsing (Phase 2)

The public site supports browsing, searching and filtering the published work:

- **Canonical project detail URLs** use the slug at `/works/<slug>/`. The old
  numeric route `/project/<id>/` is preserved and permanently redirects (301)
  to the canonical slug URL.
- **Works listing and search** live at `/works/`. The search box matches project
  title, summary, description, design process, tags and technologies.
- **Taxonomy routes** provide focused listings at `/disciplines/<slug>/`,
  `/disciplines/<discipline>/<category>/` and `/tags/<slug>/`.
- **Combined filters** can be mixed on the works listing and taxonomy pages
  using `q`, `discipline`, `category` and `tag` query parameters.
- **Pagination** shows nine projects per page on every listing route. Page
  navigation preserves the active search and filters, and invalid page values
  fall back safely instead of erroring.

## Technologies

- **Python** 3.11
- **Django** 5.2.13
- **Pillow** 12.2.0 (image handling for `ImageField`)
- **SQLite** (local development database)
- **HTML / CSS / JavaScript** via Django templates and static files

## Repository Layout

```
portfolio/
├── manage.py
├── requirements.txt
├── .env.example
├── core/                 # Portfolio app (models, views, urls, templates, static)
│   ├── templates/
│   ├── static/
│   └── migrations/
├── portfolio/            # Django project configuration
│   ├── settings.py
│   ├── urls.py
│   ├── wsgi.py
│   └── asgi.py
├── media/                # Local uploaded media (not committed)
└── db.sqlite3            # Local database (not committed)
```

## Local Installation

These instructions target Windows PowerShell. On macOS/Linux, use the equivalent
activation command for your shell.

### 1. Create and activate a virtual environment

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
```

If a virtual environment already exists for this workspace, activate it instead
of creating a new one.

### 2. Install dependencies

```powershell
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Dependencies are pinned in `requirements.txt` for reproducible installs.

## Environment Configuration

Environment-specific settings are read from environment variables. For local
development, copy the example file and fill in the values:

```powershell
Copy-Item .env.example .env
```

Then edit `.env`:

| Variable        | Purpose                                              | Example                     |
| --------------- | ---------------------------------------------------- | --------------------------- |
| `SECRET_KEY`    | Django cryptographic secret key. Required.           | a long random string        |
| `DEBUG`         | Enables Django debug mode. `True` for local dev.     | `True`                      |
| `ALLOWED_HOSTS` | Comma-separated hostnames. Empty for local dev.      | `localhost,127.0.0.1`       |

Generate a new secret key with:

```powershell
python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Notes:

- `.env` is **git-ignored** and must never be committed.
- `.env.example` contains placeholders only.
- Existing environment variables override values in `.env`.
- Inline comments after a value are not supported; place comments on their own
  lines.

## Database Migrations

The project uses SQLite (`db.sqlite3`). To apply migrations:

```powershell
python manage.py migrate
```

To inspect the migration state:

```powershell
python manage.py showmigrations
```

Do not delete or recreate an existing development database unless you intend to
reset local data.

## Create a Superuser

To access the Django admin at `/admin/`:

```powershell
python manage.py createsuperuser
```

## Run the Development Server

```powershell
python manage.py runserver
```

Then open <http://127.0.0.1:8000/>.

## Useful Commands

```powershell
python manage.py check            # Validate the project configuration
python manage.py showmigrations   # List migration state
python manage.py migrate          # Apply pending migrations
python manage.py runserver        # Start the development server
```

## Media and Static Files

- **Static files** (CSS and bundled images) live in `core/static/`.
- **Uploaded media** (project covers and gallery images) live in `media/` and are
  served by Django during local development.
- Uploaded media and the local database are intentionally excluded from version
  control for this phase.
