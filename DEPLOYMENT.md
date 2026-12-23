# Deployment

The repository ships a Render blueprint (`render.yaml`) and a Docker image. Both run the same production settings module, `config.settings.prod`.

## Environment variables

| Variable | Required | Notes |
| --- | --- | --- |
| `DJANGO_SETTINGS_MODULE` | yes | `config.settings.prod` |
| `DJANGO_SECRET_KEY` | yes | The settings module refuses to start without it. `render.yaml` generates one. |
| `DJANGO_ALLOWED_HOSTS` | yes | Comma separated. `render.yaml` uses `.onrender.com`. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | yes for the admin | Comma separated, with scheme: `https://*.onrender.com`. |
| `DATABASE_URL` | yes | `postgres://user:password@host:5432/dbname`. Falls back to SQLite when empty, which is only meant for local runs. |
| `DJANGO_SECURE_REDIRECT_EXEMPT` | no | Defaults to `api/health/` so the host's health probe is not redirected to HTTPS. |
| `DJANGO_SECURE_SSL_REDIRECT` | no | Defaults to `true`. Set to `false` only for a local Docker run. |
| `JWT_ACCESS_MINUTES` / `JWT_REFRESH_DAYS` | no | Token lifetimes, 30 minutes and 1 day by default. |

Generate a secret with:

```bash
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
```

## Render (one click)

1. Push this repository to GitHub.
2. In Render: **New → Blueprint**, pick the repository, apply. Render reads `render.yaml`, creates the database and the web service, and runs:

   ```bash
   pip install -r requirements.txt
   python manage.py collectstatic --noinput
   python manage.py migrate --noinput
   python manage.py seed_demo
   gunicorn config.wsgi:application --bind 0.0.0.0:$PORT --workers 2
   ```

3. The service comes up at `https://<name>.onrender.com`, with Swagger at `/api/docs/` and the health check at `/api/health/`.

The free database plan expires after 30 days; change `plan` in `render.yaml` before that matters.

### Custom domain

Add the domain in Render, then set `DJANGO_ALLOWED_HOSTS` to include it (`nasaq.example.com`) and add `https://nasaq.example.com` to `DJANGO_CSRF_TRUSTED_ORIGINS`. No code change is needed.

### Demo data in production

`seed_demo` runs on every deploy. It is idempotent (`get_or_create` throughout), but it does create the demo logins. Remove that line from `render.yaml` before using the deployment for real data, and create the first admin with `python manage.py createsuperuser`.

## Any other host

The image is a plain `python:3.12-slim` with gunicorn:

```bash
docker build -t nasaq-api .
docker run -p 8000:8000 \
  -e DJANGO_SETTINGS_MODULE=config.settings.prod \
  -e DJANGO_SECRET_KEY=... \
  -e DJANGO_ALLOWED_HOSTS=api.example.com \
  -e DJANGO_CSRF_TRUSTED_ORIGINS=https://api.example.com \
  -e DATABASE_URL=postgres://... \
  nasaq-api
```

Requirements for any host: a PostgreSQL 14+ database, the variables above, and TLS terminated in front of gunicorn with `X-Forwarded-Proto` passed through (the settings already trust that header for HTTPS detection).

## Before going live

- [ ] `DJANGO_DEBUG` unset (defaults to false).
- [ ] `DJANGO_SECRET_KEY` is a fresh 50-character value, not the one in `render.yaml`'s `generateValue` output if you copied it around.
- [ ] `DJANGO_ALLOWED_HOSTS` lists only your real hostnames.
- [ ] `python manage.py check --deploy` is clean.
- [ ] The demo data and demo logins are removed.
