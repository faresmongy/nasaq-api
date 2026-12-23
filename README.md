# Nasaq API

A REST API for a private tutoring centre: students, teaching groups, sessions, attendance, subscriptions and payments. Built with Django, Django REST Framework and PostgreSQL.

[![CI](https://github.com/faresmongy/nasaq-api/actions/workflows/ci.yml/badge.svg)](https://github.com/faresmongy/nasaq-api/actions/workflows/ci.yml)

**Live API: <https://nasaq-api-eight.vercel.app>** - the bare domain redirects to [Swagger](https://nasaq-api-eight.vercel.app/api/docs/); health is at [/api/health/](https://nasaq-api-eight.vercel.app/api/health/).

Log in with `mona@nasaq.test` / `NasaqDemo!2026` (teacher) or `admin@nasaq.test` (admin).

![Swagger UI of the Nasaq API](docs/swagger-ui.png)

## What problem it solves

A small tutoring centre runs on paper and WhatsApp: who is enrolled in which group, who turned up on Saturday, who still owes for the month. The questions the owner actually asks are narrow and repetitive:

- Which students are in this group, and which of them attended the last session?
- How much has this student paid against this month's subscription, and what is left?
- Can this teacher see another teacher's students? (No.)

This API answers those questions over HTTP, with one hard rule underneath: **a teacher only ever sees their own centre's data**. Everything else is a login, a page of results, and a validation error that says which field is wrong.

It is an independent, open-source API implementation of the same problem domain as my desktop product Nasaq. It was written from scratch for this repository and is not Nasaq's source code.

## Features

- **JWT authentication** with `djangorestframework-simplejwt`: register, login, refresh, logout. Refresh tokens rotate, and the old one is blacklisted on rotation and on logout.
- **Two roles**, admin and teacher. Teachers are scoped to their centre in the queryset, so another centre's object is a 404 rather than a 403 that confirms it exists. Object-level permissions sit behind that as a second check.
- **PostgreSQL in production**, SQLite for a quick local run. Everything is configured from environment variables.
- **Pagination** on every list endpoint. `?page_size=` is honoured up to a hard cap of 100.
- **Filtering, search and ordering** with `django-filter` and DRF's filter backends, at least on students and payments.
- **Rate limiting**: a scoped throttle on login and registration, plus global anonymous and per-user rates, all set by environment variable. The client identity comes from the header a trusted proxy sets, so rotating `X-Forwarded-For` does not buy a fresh bucket (see [Rate limiting and client identity](#rate-limiting-and-client-identity)).
- **Validation at the boundary** with readable error bodies: `{"detail": "Validation failed.", "errors": {"amount": ["Payment of 500.00 exceeds the remaining balance of 300.00 on this subscription."]}}`.
- **Caching** for the dashboard summary and the four heaviest list endpoints, through Django's cache framework: Redis when `REDIS_URL` is set, the in-process cache otherwise, with version-based invalidation on every write.
- **Background jobs** with Celery: a task that flags subscriptions as overdue, a task that emails a payment reminder, and a daily beat schedule that runs both. With no broker configured the tasks run inline, so a local run needs nothing extra.
- **OpenAPI 3 schema** at `/api/schema/`, Swagger UI at `/api/docs/`, ReDoc at `/api/redoc/`.
- **106 tests** covering auth, permission isolation, validation, pagination, filtering and the money and attendance rules.
- **Docker** (Postgres + web), **GitHub Actions** (ruff + the suite against PostgreSQL), and a live deployment on Vercel with Neon PostgreSQL, both free tiers that need no card.

## Endpoints

| Method | Path | What it does |
| --- | --- | --- |
| POST | `/api/auth/register/` | Create a centre and its first admin. Returns tokens. |
| POST | `/api/auth/login/` | Email + password, returns access, refresh and the profile. |
| POST | `/api/auth/refresh/` | Exchange a refresh token for a new access token. |
| POST | `/api/auth/logout/` | Blacklist a refresh token. |
| GET, PATCH | `/api/auth/me/` | The signed-in user's profile. |
| GET, POST | `/api/students/` | List and create students. `?search=`, `?grade=`, `?is_active=`, `?ordering=`. |
| GET, PUT, PATCH, DELETE | `/api/students/{id}/` | One student. |
| GET, POST | `/api/groups/` | Teaching groups with teacher and student count. |
| GET, POST | `/api/sessions/` | Sessions. `?date=`, `?status=`, `?group=`. |
| GET | `/api/sessions/{id}/attendance/` | Attendance recorded for that session. |
| GET, POST | `/api/attendance/` | Attendance rows. A student can appear once per session. |
| GET, POST | `/api/subscriptions/` | Subscriptions with `total_paid` and `balance`. |
| GET, POST | `/api/payments/` | Payments. `?method=`, `?paid_after=`, `?paid_before=`, `?student=`, `?search=`. |
| GET, POST | `/api/teachers/` | Staff management. Admin only. |
| GET | `/api/reports/summary/` | Dashboard aggregates: active students and groups, attendance rate, outstanding balance, overdue subscriptions. Cached. |
| GET | `/api/health/` | Liveness plus a database check. |
| GET | `/api/schema/` | OpenAPI 3 schema (YAML). |

Every list endpoint accepts `?page=`, `?page_size=` (max 100), `?search=`, `?ordering=` and its own filters.

## Requirements

Python 3.11 or newer; CI and the live deployment run 3.12. The pins are exact and live in two files that are kept in step: `requirements.txt` for Docker and CI, `pyproject.toml` for the Vercel build.

| Package | Version | Notes |
| --- | --- | --- |
| Django | 5.2.20 | Current LTS, supported to April 2028. The previous pin, 5.0.6, was past end of life and carried 105 of the 126 open Dependabot alerts on this repository. |
| djangorestframework | 3.18.3 | |
| djangorestframework-simplejwt | 5.5.1 | |
| django-filter | 26.1 | |
| drf-spectacular | 0.30.0 | |
| psycopg[binary] | 3.3.11 | PostgreSQL driver. |
| celery[redis] | 5.4.0 | Background jobs. |
| redis | 5.0.8 | Cache and broker client. |
| gunicorn | 22.0.0 | Production server for Docker and container hosts. |
| whitenoise | 6.6.0 | Static files from the bundle. |

The upgrade to Django 5.2 was a version bump and nothing else: no deprecated API was in use, `manage.py check --deploy` is clean, `makemigrations --check` reports no changes, and the suite runs green on both SQLite and PostgreSQL.

## Quick start (SQLite, no Docker)

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

python manage.py migrate
python manage.py seed_demo
python manage.py runserver
```

Open <http://127.0.0.1:8000/api/docs/>.

### Demo logins

`seed_demo` creates two centres so the isolation rule is visible in the browser. The password is the same for all of them: `NasaqDemo!2026`.

| Account | Role | Sees |
| --- | --- | --- |
| `admin@nasaq.test` | admin | every centre |
| `mona@nasaq.test` | teacher | Nasaq Demo Centre |
| `nadia@nasaq.test` | teacher | Second Demo Centre |

Every name in the seed data is invented, and the addresses use the reserved `.test` domain.

## Authentication in practice

```bash
# 1. Get a token pair
curl -s -X POST http://127.0.0.1:8000/api/auth/login/ \
  -H 'Content-Type: application/json' \
  -d '{"email": "mona@nasaq.test", "password": "NasaqDemo!2026"}'

# 2. Use the access token
curl -s http://127.0.0.1:8000/api/students/ \
  -H "Authorization: Bearer $ACCESS"

# 3. Log out: the refresh token goes on the blacklist
curl -s -X POST http://127.0.0.1:8000/api/auth/logout/ \
  -H "Authorization: Bearer $ACCESS" \
  -H 'Content-Type: application/json' \
  -d "{\"refresh\": \"$REFRESH\"}"
```

## Docker

```bash
docker compose up --build
```

That starts PostgreSQL 16, runs the migrations, seeds the demo data and serves the API with gunicorn on <http://127.0.0.1:8000>. Compose sets `DJANGO_SECURE_SSL_REDIRECT=false` so the local container answers over plain HTTP.

> The machine this project was built on had no Docker daemon, so the compose stack is the one part of this repository I could not execute end to end. Everything it runs (migrations, seed, `collectstatic`, gunicorn with the production settings) was run directly against a real PostgreSQL 16 server, and the compose file is valid YAML with the same commands.

## Tests

```bash
python manage.py test          # SQLite
DATABASE_URL=postgres://nasaq:nasaq@localhost:5432/nasaq python manage.py test   # PostgreSQL
ruff check . && ruff format --check .
```

100 tests, all passing on SQLite and on PostgreSQL 16.2. They cover:

- registration, login, refresh, logout and refresh blacklisting;
- permission isolation between two centres, for list, retrieve, update, delete and writable foreign keys;
- attendance duplication, cross-centre students, session slot clashes;
- payment limits (equal to the balance is fine, one piastre over is not), cancelled subscriptions, duplicate active subscriptions;
- pagination defaults, the client-set page size, and the cap;
- filtering, search, ordering, and unknown ordering fields;
- the schema, the docs pages, the health endpoint and the root redirect;
- the cache: a page served from it, invalidation after an API write, keys kept per centre and per filter;
- the tasks: overdue marking with a grace period, reminders that email the guardian and record the time, the daily run, and eager mode when there is no broker.

## How the pieces fit together

```
browser / phone
      |
      v
Django REST API  (gunicorn in Docker, a Python function on Vercel)
   |          |
   |          +--> Redis: cached pages and the Celery broker
   +--> PostgreSQL

worker (celery)  --> mark overdue subscriptions, email payment reminders
beat   (celery)  --> queues the daily billing run at 06:00 UTC
```

## Running the worker locally

The API runs without Redis or a worker: the cache falls back to the process's own memory and the tasks run inline. To run them the way production does:

```bash
redis-server &
export REDIS_URL=redis://localhost:6379/0
export CELERY_BROKER_URL=redis://localhost:6379/1

celery -A config.celery:app worker --loglevel=info      # terminal 1
celery -A config.celery:app beat --loglevel=info        # terminal 2

# or run one task now, no worker needed
python manage.py shell -c "from billing.tasks import daily_billing_run; print(daily_billing_run())"
```

`docker compose up` starts the API, PostgreSQL, Redis, the worker and beat together.

## Technical decisions

**JWT instead of sessions.** The clients are a phone app and a browser, and a tutoring centre's staff work from both. Access tokens live 30 minutes, refresh tokens rotate on every use, and a rotated token is blacklisted, so a stolen refresh token is useful once at most. Logout is a blacklist entry rather than a server-side session store, which means the API stays stateless under gunicorn workers.

**Permissions in the queryset, not only in the serializer.** Every viewset inherits a mixin that filters `get_queryset()` by `request.user.centre_id`. A teacher asking for another centre's student gets a 404, because the row is not in the queryset at all: the API never confirms that the object exists. `IsSameCentre` is a second, object-level check for rows that reach a view by another path. Writable foreign keys are scoped too (`core/serializers.py`), otherwise a teacher could post a session pointing at another centre's group and create an invisible row.

**PostgreSQL in production, SQLite for a quick run.** Same migrations, one `DATABASE_URL` switch. PostgreSQL is what the deployment uses because of the constraints below, real concurrent writes, and a database that a host can back up.

**Money as `Decimal`, checked three times.** The serializer rejects an overpayment with a message that names the remaining balance, the model's `clean()` repeats the rule for the admin and shell, and the database has `CHECK` constraints for the invariants that must never be violated. A unique index on `(student, group)` where `status = 'active'` makes "one active subscription per group" a database fact rather than a convention.

**Caching on the read paths that cost the most, and nowhere else.** The dashboard summary runs five aggregate queries across four tables; the students, groups, subscriptions and payments lists are the pages a centre actually opens all day. Those are cached for `CACHE_TTL_SECONDS` (60 by default). Every write bumps a version counter for its model, and every cache key embeds that version, so a change retires the old entries instead of leaving a reader on stale data: the invalidation is not a best-effort delete, it is a different key. The counter approach works identically on Redis and on the local in-memory cache, which matters because the two must behave the same in a test run. The key also carries the requester's centre and the full query string, so caching cannot cross the permission boundary or mix a filtered page with an unfiltered one.

**Aggregates in the query, not in the serializer.** The subscription list sums payments once in the queryset (`annotate(Sum(...))`) instead of running two aggregates per row, which took the page from two queries per subscription to three queries in total at any size. The tests compare query counts at two dataset sizes with `CaptureQueriesContext` rather than pinning a number, so a regression reads as "queries grew with the row count" and the test does not break whenever an unrelated query is added.

**A payment balance that cannot be raced.** `validate()` rejects an overpayment early with a readable message, but the authoritative check runs inside a transaction with `select_for_update()` on the subscription: the second of two simultaneous payments waits for the first to commit, then sees the reduced balance and is rejected. The tests assert the `FOR UPDATE` statement is actually issued on PostgreSQL, and that a second payment after the first commits is refused.

**Celery with a real job, and a way to run without it.** The tasks are ordinary functions decorated with `@shared_task`: a worker can run them, and a test or a shell can call them directly, which is how the suite exercises them. When no broker is configured the app switches to eager mode, so `docker compose`-free local runs and CI still behave sensibly instead of failing to connect. The beat schedule is a single daily job that marks overdue subscriptions and then reminds whoever still owes, rather than a scatter of cron entries.

**A schema that is part of the build.** `drf-spectacular` generates the OpenAPI document from the code, so the Swagger page and the README cannot drift from the serializers, and the test suite asserts the schema is served.

**Strict ordering.** DRF's `OrderingFilter` silently ignores a field it does not know, which turns a typo into a quietly unsorted page. This project's filter returns a 400 naming the field.

**Settings fail closed.** The production settings module raises at import if `DJANGO_SECRET_KEY` or `DJANGO_ALLOWED_HOSTS` is missing, rather than booting with a development default.

## Rate limiting and client identity

A throttle needs two things to hold: a low rate, and an identity the client cannot choose. The rate was there from the start (`auth` scope, 10/min). The identity was not.

DRF's stock `AnonRateThrottle` builds its key from the whole `X-Forwarded-For` header when `NUM_PROXIES` is 0, which is the default. So `curl -H "X-Forwarded-For: 203.0.113.$i"` got a fresh bucket on every request. Measured against the production settings with no proxy in front, 25 login attempts with a rotating header: **25 x 401, zero 429**. The same 25 attempts without the header: 10 x 401, then 429 from the 11th.

`core/throttling.py` now decides the identity in one place, and the login, register, anonymous and per-user throttles all use it:

- `THROTTLE_NUM_PROXIES=0` (default, directly exposed): forwarded headers are ignored entirely and the socket peer address is the identity.
- `THROTTLE_NUM_PROXIES=1` behind one proxy: the identity is the Nth address counted **from the right** of the chain, so anything the client appends to the left cannot change it. It prefers the header the platform sets itself, listed in `THROTTLE_TRUSTED_HEADERS` (default `x-vercel-forwarded-for,x-forwarded-for`).

After the change the same rotating sequence gives 10 x 401 then 429 locally (both with no proxy and with `THROTTLE_NUM_PROXIES=1` and a fixed platform header), and 9 x 401 then 429 on the live instance.

Vercel overwrites `X-Forwarded-For` at its edge and sets `X-Vercel-Forwarded-For`, which is why the live instance was already immune before the fix. The fix stops the code depending on that accident, which is what matters for the container behind someone else's proxy.

**Where the live demo is still weaker than the code.** The counters live in Django's cache, and the live instance has no Redis attached, so each serverless instance counts in its own memory. Sequentially the limit is exact (429 on the 10th attempt, measured). Under enough concurrency to land on several warm instances at once the effective limit multiplies by the number of instances. Setting `REDIS_URL` to a shared Redis makes the counters shared and the limit exact across instances; the free deployment does not do that, and this paragraph is here instead of a claim that it does.

## Difficulties I hit

1. **`related_name="groups"` on `Group.teacher` collided with Django's `User.groups`.** `makemigrations` refused to start with E302/E303. Renamed the reverse accessor to `taught_groups` and kept the field name `teacher`.
2. **DRF generated its own uniqueness validator that hid my message.** A `UniqueConstraint` in `Meta.constraints` made DRF add a `UniqueTogetherValidator`, so a duplicate attendance row came back as `non_field_errors: ["The fields session, student must make a unique set."]` before my `validate()` ever ran. Setting `validators = []` on the serializer and keeping the database constraint as the last line of defence gives the message I wanted, and `IntegrityError` is still translated into a field error for a race between two requests.
3. **`permission_classes = [IsSameCentre]` silently dropped `IsAuthenticated`.** The permission class only implemented `has_object_permission`, so every list endpoint answered 200 to anonymous callers. The isolation test caught it; every viewset now declares `[IsAuthenticated, IsSameCentre]` explicitly.
4. **Annotated fields broke create responses.** `student_count` and `attendance_count` are `Count()` annotations that only exist on queryset rows, so `serializer.data` raised `AttributeError` right after a POST. They are `SerializerMethodField`s with a `getattr(..., 0)` default now.
5. **The HTTPS redirect blocked the health check.** `SECURE_REDIRECT_EXEMPT` is matched against the request path with the leading slash already stripped, so `^/api/health/$` never matched and the host's health probe got a 301. Found by running gunicorn with the production settings and curling it; the pattern is `^api/health/$`.
6. **Money rendered as `200`, not `200.00`.** `Sum()` over a `Decimal` column comes back with no decimal places, so the balance field disagreed with the price field in the same response. Quantizing to two places in the model fixed it everywhere at once.
7. **The login was case sensitive.** `authenticate()` compares the email exactly. The login serializer lowercases the address before it reaches the auth backend.
8. **The throttle I shipped could be walked around with one header.** A reviewer sent 25 login attempts with a different `X-Forwarded-For` each time and got 25 tries instead of 10, because DRF counts the header itself as the client when `NUM_PROXIES` is 0. The fix is above; the lesson is that a rate limit is only as good as the identity it counts, and I had tested the rate but not the identity.

## Deployment

It runs on Vercel as a Python function against a Neon PostgreSQL database from the Vercel Marketplace, both on free tiers that need no card. Vercel detects `manage.py`, reads `WSGI_APPLICATION` and serves `config/wsgi.py:application`; `vercel.json` runs `collectstatic`, the migrations and the seed at build time, so a fresh database is never empty.

The settings module reads `DATABASE_URL` from the integration, derives `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` from the domain Vercel injects, and exempts `/api/health/` from the HTTPS redirect in code. On serverless the signing key has to be stable across instances, so `DJANGO_SECRET_KEY` is set explicitly there rather than generated per container.

**What the live deployment does and does not run.** It runs the API and the cache, with the cache in the process's own memory (Vercel has no Redis attached to this project), so each instance caches its own pages for the 60-second TTL and each instance keeps its own throttle counters. The rate limits hold per instance, not globally; [Rate limiting and client identity](#rate-limiting-and-client-identity) says exactly what that costs. It does **not** run a Celery worker or beat: a serverless function has no long-lived process to host them. Background jobs are therefore a local and Docker feature, not part of the live demo; the code, the tasks and their tests are the same either way, and `docker compose up` runs them for real.

Measured on the live instance: cold `GET /api/health/` 0.20 s, `/api/docs/` 0.27 s, a login 0.57 s. [DEPLOYMENT.md](DEPLOYMENT.md) has the exact commands, what serverless changes, and the hosts that were ruled out (Railway's trial gate, and the free tiers that ask for a card).

## Project layout

```
config/       settings (base / dev / prod), URLs, WSGI, env helpers
core/         pagination, permissions, centre-scoping mixins, error shape, health
accounts/     Centre, User, roles, JWT endpoints, staff management
academics/    Student, Group, Session, Attendance
billing/      Subscription, Payment, the money rules
docs/         screenshots used by this README
```

## License

MIT. See [LICENSE](LICENSE).
