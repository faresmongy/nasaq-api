# Deployment

The app runs on Railway. Its Free plan is $0/month, includes $5 of usage, needs no credit card, and gives a public URL plus a managed PostgreSQL. Nothing has to be typed into a settings screen: the settings module reads what Railway injects.

## Deploying it

Five clicks, no pasted values:

1. <https://railway.com> -> **Login** -> **Continue with GitHub** -> **Authorize**. This is the only step that needs the account owner.
2. **New Project** -> **Deploy from GitHub repo** -> `faresmongy/nasaq-api`. Railway finds the `Dockerfile` and `railway.json` and builds the image.
3. In the project: **Create** -> **Database** -> **Add PostgreSQL**.
4. Open the web service -> **Variables** -> **Add Reference** -> the PostgreSQL service -> `DATABASE_URL`. (Railway's database service exposes `DATABASE_URL`; a service in the same project has to reference it, and this is the click that does it.)
5. Web service -> **Settings** -> **Networking** -> **Generate Domain**.

The API is then at `https://<name>.up.railway.app`, Swagger at `/api/docs/`, the health check at `/api/health/`.

On the first boot `railway.json` runs the migrations and `seed_demo` before gunicorn starts, so the demo logins work immediately: `admin@nasaq.test`, `mona@nasaq.test` and `nadia@nasaq.test`, password `NasaqDemo!2026`.

The Free plan sleeps an idle service. The first request after a quiet spell takes 10-20 seconds while the container wakes; that is the plan, not a fault.

## What configures itself, and what does not

| Setting | Where it comes from |
| --- | --- |
| `DATABASE_URL` | The reference added in step 4. `config/settings/base.py` also accepts the discrete `PGHOST`/`PGUSER`/`PGPASSWORD`/`PGDATABASE` variables, so either style of database connection works. With neither, it falls back to SQLite for a local run. |
| `ALLOWED_HOSTS` | Built from `RAILWAY_PUBLIC_DOMAIN`, which Railway injects into the service. `localhost` and `127.0.0.1` are always included. |
| `CSRF_TRUSTED_ORIGINS` | Built as `https://$RAILWAY_PUBLIC_DOMAIN`. |
| `SECRET_KEY` | If `DJANGO_SECRET_KEY` is absent, one is generated once per container, written to `/tmp/nasaq-api-secret-key` with mode `0600` and shared by every gunicorn worker (gunicorn also runs with `--preload`). A warning is logged at boot. |
| Health-check exemption | `SECURE_REDIRECT_EXEMPT` defaults to `api/health/` in the settings module, so the host's probe is not redirected to HTTPS. |
| `PORT` | Injected by Railway; gunicorn binds to it. |
| `DJANGO_SETTINGS_MODULE` | Baked into the image (`config.settings.prod`). |

### The secret key trade, stated plainly

A generated key means the signing key changes whenever the container is replaced, so every issued token stops working and users sign in again. For a demo API with a documented login that is a fair trade for removing a required secret from the deploy flow. It is not the right trade for anything real: set `DJANGO_SECRET_KEY` (50+ random characters) in the service variables, and the generated key is never used. The settings module never falls back to a hardcoded key.

### Custom domain

Add the domain under **Networking**, then set `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` (with `https://`) to include it, because the automatic values only cover the Railway domain.

### Turning the demo into a real deployment

Remove `python manage.py seed_demo` from `startCommand` in `railway.json`, add a real `DJANGO_SECRET_KEY`, and create the first admin with `python manage.py createsuperuser` from the Railway shell.

## Environment variables

| Variable | Required | Notes |
| --- | --- | --- |
| `DJANGO_SETTINGS_MODULE` | no | Defaults to `config.settings.prod` in the image. |
| `DJANGO_SECRET_KEY` | no | Recommended for anything real. Generated per container when absent. |
| `DJANGO_ALLOWED_HOSTS` | no | Defaults to `localhost`, `127.0.0.1` and `RAILWAY_PUBLIC_DOMAIN`. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | no | Defaults to `https://$RAILWAY_PUBLIC_DOMAIN`. |
| `DATABASE_URL` or `PG*` | yes for PostgreSQL | SQLite is the fallback, meant for local runs only. |
| `DJANGO_SECURE_REDIRECT_EXEMPT` | no | Defaults to `api/health/`. |
| `DJANGO_SECURE_SSL_REDIRECT` | no | Defaults to `true`; set `false` only for a local Docker run. |
| `JWT_ACCESS_MINUTES` / `JWT_REFRESH_DAYS` | no | 30 minutes and 1 day. |

## Any other host

The image is `python:3.12-slim` plus gunicorn, and the app needs only `DATABASE_URL` to boot:

```bash
docker build -t nasaq-api .
docker run -p 8000:8000 -e DATABASE_URL=postgres://... -e PORT=8000 nasaq-api
```

Hosts that require a card at sign-up (Render, Fly.io, Northflank) run the same image; they were ruled out here because the free tiers ask for one.

## Before going live

- [ ] `DJANGO_SECRET_KEY` set to a fresh 50-character value.
- [ ] `DJANGO_ALLOWED_HOSTS` covers your real hostnames.
- [ ] `python manage.py check --deploy` is clean.
- [ ] The demo data and demo logins are removed.
