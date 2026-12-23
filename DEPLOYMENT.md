# Deployment

The app is a standard gunicorn + PostgreSQL service, so it runs anywhere a container runs. The repository ships a `railway.json` for Railway, which is the host this project targets: it is the only free tier I found that needs no credit card and gives a public URL plus a managed PostgreSQL.

## Railway (free, no card)

Railway's Free plan is $0/month with $5 of usage included, no credit card, 0.5 GB RAM and 1 vCPU per service, and services sleep when idle and wake on the next request. Two services (web + PostgreSQL) fit inside the included usage for a demo API like this.

### What has to be created

1. **Sign in.** <https://railway.com> → *Login* → *Continue with GitHub* → authorise Railway. This is the only step that needs the account owner.
2. **New project → Deploy from GitHub repo →** `faresmongy/nasaq-api`. Railway finds the `Dockerfile` and `railway.json` and builds it.
3. **Add the database.** In the same project: *Create → Database → Add PostgreSQL*.
4. **Set the variables** on the web service (*Variables → Raw editor*):

   ```
   DJANGO_SETTINGS_MODULE=config.settings.prod
   DJANGO_SECRET_KEY=<50+ random characters>
   DJANGO_ALLOWED_HOSTS=.up.railway.app
   DJANGO_CSRF_TRUSTED_ORIGINS=https://*.up.railway.app
   DJANGO_SECURE_REDIRECT_EXEMPT=^api/health/$
   DATABASE_URL=${{Postgres.DATABASE_URL}}
   ```

   `${{Postgres.DATABASE_URL}}` is Railway's reference syntax: it resolves to the database service's connection string at deploy time.
5. **Generate a domain.** *Settings → Networking → Generate Domain*. The app is then at `https://<name>.up.railway.app`, with Swagger at `/api/docs/` and the health check at `/api/health/`.

`railway.json` runs the migrations and `seed_demo` before gunicorn starts, so the first deploy already has the demo data and logins.

### Custom domain

Add the domain under *Networking*, then add it to `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` (with `https://`). No code change.

### Turning the demo into a real deployment

Remove `python manage.py seed_demo` from `startCommand` in `railway.json`, and create the first admin with `python manage.py createsuperuser` from the Railway shell.

## Environment variables

| Variable | Required | Notes |
| --- | --- | --- |
| `DJANGO_SETTINGS_MODULE` | yes | `config.settings.prod` |
| `DJANGO_SECRET_KEY` | yes | The settings module refuses to start without it. |
| `DJANGO_ALLOWED_HOSTS` | yes | Comma separated. Railway: `.up.railway.app`. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | yes for the admin | Comma separated, with scheme. |
| `DATABASE_URL` | yes | `postgres://user:password@host:5432/dbname`. Falls back to SQLite when empty, which is only meant for local runs. |
| `PORT` | set by the host | gunicorn binds to it. Railway injects it. |
| `DJANGO_SECURE_REDIRECT_EXEMPT` | no | Defaults to `api/health/`, so the host's health probe is not redirected to HTTPS. |
| `DJANGO_SECURE_SSL_REDIRECT` | no | Defaults to `true`. Set to `false` only for a local Docker run. |
| `JWT_ACCESS_MINUTES` / `JWT_REFRESH_DAYS` | no | Token lifetimes, 30 minutes and 1 day by default. |

Generate a secret with:

```bash
python -c "from django.core.management.utils import get_random_secret_key as k; print(k())"
```

## Any other host

The image is `python:3.12-slim` plus gunicorn, and the app only needs `DATABASE_URL`, `DJANGO_SECRET_KEY` and `DJANGO_ALLOWED_HOSTS` to boot:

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

Hosts that need a card at sign-up (Render, Fly.io, Northflank) work with exactly this configuration, but they were ruled out here.

## Before going live

- [ ] `DJANGO_DEBUG` unset (defaults to false).
- [ ] `DJANGO_SECRET_KEY` is a fresh 50-character value.
- [ ] `DJANGO_ALLOWED_HOSTS` lists only your real hostnames.
- [ ] `python manage.py check --deploy` is clean.
- [ ] The demo data and demo logins are removed.
