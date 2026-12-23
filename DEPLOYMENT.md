# Deployment

**Live instance: https://nasaq-api-eight.vercel.app** - the root redirects to `/api/docs/`; health at `/api/health/`.

It runs as a Vercel Python function against a Neon PostgreSQL database provisioned through the Vercel Marketplace. Both are free tiers with no credit card.

## How it is put together

| Piece | What it does |
| --- | --- |
| `vercel.json` | Sets the build command (`collectstatic`, `migrate`, `seed_demo`) and the function limits. |
| Vercel Python runtime | Finds `manage.py`, reads `WSGI_APPLICATION` from the settings and serves `config/wsgi.py:application` as a function. No Dockerfile involved. |
| Neon (Vercel Marketplace) | Provides `DATABASE_URL` to the project; the settings module already reads it. |
| `pyproject.toml` | The dependency list Vercel installs from. `requirements.txt` stays for Docker and CI. |
| Environment variables | `DJANGO_SETTINGS_MODULE=config.settings.prod` and `DJANGO_SECRET_KEY` (a secret). Everything else is derived. |

The build command runs the migrations and the seed against Neon on every deploy, so a fresh database is never empty. `seed_demo` is idempotent.

## Deploying it yourself

```bash
npx vercel login
npx vercel link --project nasaq-api
npx vercel integration accept-terms neon --yes
npx vercel integration add neon --name nasaq-db --json
printf '%s' "$(python -c 'from django.core.management.utils import get_random_secret_key as k; print(k())')" \
  | npx vercel env add DJANGO_SECRET_KEY production
printf '%s' config.settings.prod | npx vercel env add DJANGO_SETTINGS_MODULE production
# Vercel sits in front of the function and overwrites X-Forwarded-For, so the
# app must read the client address from the header Vercel sets, not the socket
# peer it would otherwise see for every request.
printf '%s' 1 | npx vercel env add THROTTLE_NUM_PROXIES production
npx vercel --prod
```

That is the sequence that produced the live instance.

## What serverless changes, honestly

- **No long-lived process.** Each request can land on a fresh function instance. That is why `DJANGO_SECRET_KEY` is set explicitly here instead of using the per-container generated key: with several instances, a generated key would invalidate tokens at random. Cold starts measured on the live instance: `GET /api/health/` 0.20 s, `GET /api/docs/` 0.27 s, a login 0.57 s.
- **No writable disk.** Nothing writes to disk at request time: static files are collected at build and served by WhiteNoise from the bundle, and the database is external. Media uploads would need object storage.
- **Function duration.** Queries are small and indexed; `maxDuration` is 60 s in `vercel.json`, far above what any endpoint needs.
- **Throttle counters are per instance.** The rate limits are kept in Django's cache. With no `REDIS_URL` attached, each instance keeps its own counters, so the limits are exact within an instance and multiply by the number of instances under concurrency. Attaching a shared Redis (`REDIS_URL`) makes them global. The live demo runs without one, and the README says so rather than implying otherwise.
- **Everything the reviewer asked for still runs in-process:** JWT auth with refresh blacklisting, role and centre permissions, pagination, filtering, search, ordering, the OpenAPI schema and the Swagger page.

## Environment variables

| Variable | Required | Notes |
| --- | --- | --- |
| `DJANGO_SETTINGS_MODULE` | yes on Vercel | `config.settings.prod`. The Docker image sets it itself. |
| `DJANGO_SECRET_KEY` | yes on serverless | A per-instance generated key would break tokens across instances. |
| `DATABASE_URL` | yes | Injected by the Neon integration. `PGHOST`/`PGUSER`/`PGPASSWORD`/`PGDATABASE` also work. Empty means SQLite, for local runs only. |
| `DJANGO_ALLOWED_HOSTS` | no | Derived from `VERCEL_PROJECT_PRODUCTION_URL` / `VERCEL_URL`, or `RAILWAY_PUBLIC_DOMAIN` on Railway. |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | no | Derived as `https://<public domain>`. |
| `DJANGO_SECURE_REDIRECT_EXEMPT` | no | Defaults to `api/health/`. |
| `DJANGO_SECURE_SSL_REDIRECT` | no | Defaults to `true`; `false` only for a local Docker run. |
| `JWT_ACCESS_MINUTES` / `JWT_REFRESH_DAYS` | no | 30 minutes and 1 day. |
| `REDIS_URL` | no on Vercel | Sets both the cache backend and the Celery broker. Without it the cache is per-process memory and tasks run inline. |
| `CACHE_TTL_SECONDS` | no | 60 by default. |
| `CELERY_BROKER_URL` | no | Defaults to `REDIS_URL`; without either, tasks run eagerly. |
| `BILLING_REMINDER_EMAIL` | no | Where payment reminders go until a real mailbox is connected. |
| `THROTTLE_AUTH` / `THROTTLE_ANON` / `THROTTLE_USER` | no | Rate limits, default `10/min`, `60/min` and `1000/hour`. |
| `THROTTLE_NUM_PROXIES` | yes behind a proxy | `0` (default) means no proxy: forwarded headers are ignored and the socket peer is the client. `1` behind one proxy such as Vercel's edge, `2` behind two. Getting this wrong is the difference between a working throttle and one a client can dodge with a header. |
| `THROTTLE_TRUSTED_HEADERS` | no | Headers to read the client address from when `THROTTLE_NUM_PROXIES` is not 0, in order of preference. Default `x-vercel-forwarded-for,x-forwarded-for`. |

## Background jobs and caching on Vercel

The live instance runs the API and its cache only. Vercel has no long-lived process, so there is no Celery worker and no beat scheduler there, and no Redis attached to the project: each function instance keeps its own cache for the 60-second TTL. Background jobs are a local and Docker feature (see the worker and beat services in `docker-compose.yml`), not part of the live demo.

To run them in production, deploy the same image to a container host and start `celery -A config.celery:app worker` and `celery -A config.celery:app beat` alongside it, pointing both at the same `REDIS_URL`.

## Turning the demo into a real deployment

Remove `python manage.py seed_demo` from `buildCommand` in `vercel.json`, create the first admin with `python manage.py createsuperuser` against the production database, and set `DJANGO_ALLOWED_HOSTS` if you attach a custom domain.

## Other hosts

The repository is still a normal Django project with a Dockerfile, gunicorn and WhiteNoise, so it runs on any container host:

```bash
docker build -t nasaq-api .
docker run -p 8000:8000 -e DATABASE_URL=postgres://... -e DJANGO_SECRET_KEY=... -e DJANGO_ALLOWED_HOSTS=localhost -e PORT=8000 nasaq-api
```

Railway was tried first and ruled out: its Free plan exists, but an account whose one-time trial has expired cannot create projects without choosing a plan, and the downgrade to Free fails for accounts in that state (Railway's own community forum has a run of reports). Render, Fly.io and Northflank were ruled out because their free tiers require a card at sign-up.

## Before going live

- [ ] `DJANGO_SECRET_KEY` is a fresh 50-character value, not the one in this deployment.
- [ ] `DJANGO_ALLOWED_HOSTS` covers your real hostnames if you add a custom domain.
- [ ] `python manage.py check --deploy` is clean.
- [ ] The demo data and demo logins are removed.
