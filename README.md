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
- **Validation at the boundary** with readable error bodies: `{"detail": "Validation failed.", "errors": {"amount": ["Payment of 500.00 exceeds the remaining balance of 300.00 on this subscription."]}}`.
- **OpenAPI 3 schema** at `/api/schema/`, Swagger UI at `/api/docs/`, ReDoc at `/api/redoc/`.
- **70 tests** covering auth, permission isolation, validation, pagination, filtering and the money and attendance rules.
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
| GET | `/api/health/` | Liveness plus a database check. |
| GET | `/api/schema/` | OpenAPI 3 schema (YAML). |

Every list endpoint accepts `?page=`, `?page_size=` (max 100), `?search=`, `?ordering=` and its own filters.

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

70 tests, all passing on SQLite and on PostgreSQL 16.2. They cover:

- registration, login, refresh, logout and refresh blacklisting;
- permission isolation between two centres, for list, retrieve, update, delete and writable foreign keys;
- attendance duplication, cross-centre students, session slot clashes;
- payment limits (equal to the balance is fine, one piastre over is not), cancelled subscriptions, duplicate active subscriptions;
- pagination defaults, the client-set page size, and the cap;
- filtering, search, ordering, and unknown ordering fields;
- the schema, the docs pages and the health endpoint.

## Technical decisions

**JWT instead of sessions.** The clients are a phone app and a browser, and a tutoring centre's staff work from both. Access tokens live 30 minutes, refresh tokens rotate on every use, and a rotated token is blacklisted, so a stolen refresh token is useful once at most. Logout is a blacklist entry rather than a server-side session store, which means the API stays stateless under gunicorn workers.

**Permissions in the queryset, not only in the serializer.** Every viewset inherits a mixin that filters `get_queryset()` by `request.user.centre_id`. A teacher asking for another centre's student gets a 404, because the row is not in the queryset at all: the API never confirms that the object exists. `IsSameCentre` is a second, object-level check for rows that reach a view by another path. Writable foreign keys are scoped too (`core/serializers.py`), otherwise a teacher could post a session pointing at another centre's group and create an invisible row.

**PostgreSQL in production, SQLite for a quick run.** Same migrations, one `DATABASE_URL` switch. PostgreSQL is what the deployment uses because of the constraints below, real concurrent writes, and a database that a host can back up.

**Money as `Decimal`, checked three times.** The serializer rejects an overpayment with a message that names the remaining balance, the model's `clean()` repeats the rule for the admin and shell, and the database has `CHECK` constraints for the invariants that must never be violated. A unique index on `(student, group)` where `status = 'active'` makes "one active subscription per group" a database fact rather than a convention.

**A schema that is part of the build.** `drf-spectacular` generates the OpenAPI document from the code, so the Swagger page and the README cannot drift from the serializers, and the test suite asserts the schema is served.

**Strict ordering.** DRF's `OrderingFilter` silently ignores a field it does not know, which turns a typo into a quietly unsorted page. This project's filter returns a 400 naming the field.

**Settings fail closed.** The production settings module raises at import if `DJANGO_SECRET_KEY` or `DJANGO_ALLOWED_HOSTS` is missing, rather than booting with a development default.

## Difficulties I hit

1. **`related_name="groups"` on `Group.teacher` collided with Django's `User.groups`.** `makemigrations` refused to start with E302/E303. Renamed the reverse accessor to `taught_groups` and kept the field name `teacher`.
2. **DRF generated its own uniqueness validator that hid my message.** A `UniqueConstraint` in `Meta.constraints` made DRF add a `UniqueTogetherValidator`, so a duplicate attendance row came back as `non_field_errors: ["The fields session, student must make a unique set."]` before my `validate()` ever ran. Setting `validators = []` on the serializer and keeping the database constraint as the last line of defence gives the message I wanted, and `IntegrityError` is still translated into a field error for a race between two requests.
3. **`permission_classes = [IsSameCentre]` silently dropped `IsAuthenticated`.** The permission class only implemented `has_object_permission`, so every list endpoint answered 200 to anonymous callers. The isolation test caught it; every viewset now declares `[IsAuthenticated, IsSameCentre]` explicitly.
4. **Annotated fields broke create responses.** `student_count` and `attendance_count` are `Count()` annotations that only exist on queryset rows, so `serializer.data` raised `AttributeError` right after a POST. They are `SerializerMethodField`s with a `getattr(..., 0)` default now.
5. **The HTTPS redirect blocked the health check.** `SECURE_REDIRECT_EXEMPT` is matched against the request path with the leading slash already stripped, so `^/api/health/$` never matched and the host's health probe got a 301. Found by running gunicorn with the production settings and curling it; the pattern is `^api/health/$`.
6. **Money rendered as `200`, not `200.00`.** `Sum()` over a `Decimal` column comes back with no decimal places, so the balance field disagreed with the price field in the same response. Quantizing to two places in the model fixed it everywhere at once.
7. **The login was case sensitive.** `authenticate()` compares the email exactly. The login serializer lowercases the address before it reaches the auth backend.

## Deployment

It runs on Vercel as a Python function against a Neon PostgreSQL database from the Vercel Marketplace, both on free tiers that need no card. Vercel detects `manage.py`, reads `WSGI_APPLICATION` and serves `config/wsgi.py:application`; `vercel.json` runs `collectstatic`, the migrations and the seed at build time, so a fresh database is never empty.

The settings module reads `DATABASE_URL` from the integration, derives `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` from the domain Vercel injects, and exempts `/api/health/` from the HTTPS redirect in code. On serverless the signing key has to be stable across instances, so `DJANGO_SECRET_KEY` is set explicitly there rather than generated per container.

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
