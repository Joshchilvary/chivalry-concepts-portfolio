# Chivalry Concepts Portfolio

A Django-powered portfolio for **Chivalry Concepts**, showcasing work in
**Graphic Design** and **Web Development**. It combines public project pages
with an admin-managed content system for maintaining portfolio work.

The application is configured for local development and production deployment
on Render, using Neon PostgreSQL for production data and Cloudinary for
uploaded media. Deployment is not automatic: production environment variables
and any required data and media migration must be configured separately.

## Overview

The application is a server-rendered Django site with:

- A homepage highlighting up to six published projects marked as featured.
- A works listing, search and filters for published projects.
- Project detail pages with image galleries, a lightbox, tags, technologies
  and optional case-study details.
- An about and contact page with an optional resume download.
- A Django admin CMS for managing categories, project types, tags, technologies,
  projects, and gallery images.

Projects are classified by a required category and project type, can have tags
and technologies, and use a draft/published workflow. The homepage only
highlights published projects marked as featured; draft projects are not shown
on public listings or detail pages. Gallery images are managed inline with
captions, alt text and display order. Optional case-study fields include the
challenge, role, solution, features, outcome, date, client and duration.

In local development, data uses SQLite and uploaded media uses the filesystem.
Production settings use the configured PostgreSQL database and Cloudinary.

## Content Management

- The Django Admin CMS manages portfolio content without editing templates.
- **Categories** group work into areas such as Graphic Design and Web
  Development.
- **Project types** classify work within a category, such as Branding, Flyer
  Design, Website, or Web Application.
- **Tags** and **technologies** provide optional cross-project metadata.
- **Projects** include a title, slug, summary, description, cover image,
  case-study content, optional live and GitHub links, a featured flag and
  draft/published status.
- **Gallery images** are managed inline on each project with caption, alt text
  and display order.

Public pages only display projects with **Published** status; drafts return 404
on project detail routes and are excluded from the homepage and works listing.
The homepage selects featured projects from the published set.

## Portfolio Browsing and Case Studies

The public site supports browsing, searching and filtering the published work:

- **Canonical project detail URLs** use the slug at `/works/<slug>/`. The old
  numeric route `/project/<id>/` is preserved and permanently redirects (301)
  to the canonical slug URL.
- **Works listing and search** live at `/works/`. The search box matches project
  title, summary, description, design process, tags and technologies.
- **Taxonomy routes** provide focused listings at `/categories/<slug>/`,
  `/categories/<category>/<project-type>/` and `/tags/<slug>/`. Previous
  taxonomy paths redirect to the new canonical routes.
- **Combined filters** can be mixed on the works listing and taxonomy pages
  using `q`, `category`, `project_type` and `tag` query parameters.
- **Pagination** shows nine projects per page on every listing route. Page
  navigation preserves the active search and filters, and invalid page values
  fall back safely instead of erroring.
- **Project details** present the cover image, optional gallery/lightbox, tags,
  technologies, links and any case-study fields supplied through the CMS.

## Technologies

- **Python** 3.11
- **Django** 5.2.13
- **Pillow** 12.2.0 (image handling for `ImageField`)
- **SQLite** (local development database)
- **PostgreSQL** (production database via Neon)
- **Cloudinary** (production uploaded media)
- **WhiteNoise** and **Gunicorn** (production static files and WSGI server)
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

Local development uses SQLite (`db.sqlite3`) by default. To apply migrations
locally:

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
- In production, WhiteNoise serves collected static files and Cloudinary stores
  uploaded media.
- Uploaded media, the local database and collected static output are excluded
  from version control. Moving existing records and media to production requires
  a separate database and media migration; deploying the code does not transfer
  those files or records.

## Production Deployment (Render)

The Render Blueprint in `render.yaml` configures a Python 3.11 web service. Its
build command installs dependencies, collects static files and applies pending
Django migrations; Gunicorn starts `portfolio.wsgi:application`. The blueprint
does not create a database: configure the existing Neon PostgreSQL database.

Render commands:

```text
Build: pip install -r requirements.txt && python manage.py collectstatic --no-input && python manage.py migrate --noinput
Start: gunicorn portfolio.wsgi:application --bind 0.0.0.0:$PORT
```

Set these environment variables for the Render web service:

| Variable | Required | Value |
| --- | --- | --- |
| `SECRET_KEY` | Yes | A unique Django secret. Render generates one from the Blueprint. |
| `DEBUG` | Yes | `False`. |
| `DATABASE_URL` | Yes | The connection string for the existing Neon database. Use its pooled connection string if advised by Neon; retain `sslmode=require`. |
| `CLOUDINARY_URL` | Yes | `cloudinary://<api_key>:<api_secret>@<cloud_name>` using the Cloudinary account credentials. |
| `ALLOWED_HOSTS` | Only for a custom domain | Comma-separated hostnames, without scheme. Render's service hostname is added automatically. |
| `CSRF_TRUSTED_ORIGINS` | Only for a custom domain | Comma-separated complete origins, including `https://`. Render's service origin is added automatically. |

Add custom domains to both `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` in the
Render service's environment settings. Keep all real values in Render's
environment configuration, never in `.env.example` or committed files. New uploads made
through Django Admin are sent to Cloudinary. Existing local database records
and uploaded media are not transferred by the deployment commands and must be
migrated separately if they are needed in production.

After committing and pushing the project to the intended GitHub repository,
create a Render Web Service using the repository and `render.yaml`. Provide the
existing Neon `DATABASE_URL` and Cloudinary `CLOUDINARY_URL` when prompted, then
deploy. Create the Django admin superuser after the first deployment with
Render's Shell (`python manage.py createsuperuser`) if no admin account already
exists in Neon.
