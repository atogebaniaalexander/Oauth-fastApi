# Oauth-fastApi

FastAPI OAuth API using OAuth2 password flow, JWT access tokens, and a PostgreSQL user store.

## Features

- PostgreSQL-backed user storage using SQLAlchemy ORM
- User registration endpoint (`POST /auth/register`)
- Token endpoint (`POST /auth/token`) using `OAuth2PasswordRequestForm`
- Protected endpoint (`GET /auth/me`) using bearer JWT
- OAuth 2.0 authorization code flow with Google and GitHub
- Ready-to-import Postman collection and environment

## Project structure

```
app/
	api/routes/auth.py
	core/config.py
	core/security.py
	db/base.py
	db/session.py
	models/user.py
	schemas/user.py
	main.py
migrations/
	env.py
	versions/
alembic.ini
postman/
	Oauth-fastApi.postman_collection.json
	Oauth-fastApi.postman_environment.json
```

## Prerequisites

- Python 3.11+
- Docker (recommended for local Postgres)

## Quick start

1. Install dependencies:

```bash
pip install -r requirements.txt
```

2. Start PostgreSQL:

```bash
docker compose up -d postgres
```

3. Copy environment file and keep default DB URL (works with docker-compose):

```bash
cp .env.example .env
```

4. Run migrations:

```bash
alembic upgrade head
```

5. Run the app:

```bash
uvicorn app.main:app --reload
```

## Migration commands

- Create revision: `alembic revision -m "your message"`
- Auto-generate from model changes: `alembic revision --autogenerate -m "describe change"`
- Apply latest migrations: `alembic upgrade head`
- Roll back one step: `alembic downgrade -1`

## API endpoints

- `GET /health` — service health check
- `POST /auth/register` — register new user
- `POST /auth/token` — get JWT token (`username`, `password` as form fields)
- `GET /auth/me` — get current user from bearer token
- `GET /auth/oauth/providers` — list supported third-party providers
- `GET /auth/oauth/{provider}/login` — start authorization code flow
- `GET /auth/oauth/{provider}/callback` — OAuth callback + local API token issue

## Third-party OAuth setup

Configure provider credentials in `.env`:

- `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`
- `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET`
- `APP_BASE_URL` (must match your running API host)

### Provider callback URLs

- Google: `http://127.0.0.1:8000/auth/oauth/google/callback`
- GitHub: `http://127.0.0.1:8000/auth/oauth/github/callback`

### Flow

1. Open `/auth/oauth/google/login` or `/auth/oauth/github/login` in a browser.
2. Authenticate and approve provider consent.
3. Provider redirects to callback endpoint.
4. API exchanges `code` for provider access token, fetches profile, creates/updates local user, and returns local bearer JWT.

### Register example

```bash
curl -X POST "http://127.0.0.1:8000/auth/register" \
	-H "Content-Type: application/json" \
	-d '{"username":"alice","password":"secret123","full_name":"Alice Example"}'
```

### Login + protected endpoint example

```bash
TOKEN=$(curl -s -X POST "http://127.0.0.1:8000/auth/token" \
	-H "Content-Type: application/x-www-form-urlencoded" \
	-d "username=alice&password=secret123" \
	| python3 -c "import sys, json; print(json.load(sys.stdin)['access_token'])")

curl -s "http://127.0.0.1:8000/auth/me" \
	-H "Authorization: Bearer $TOKEN"
```

## Postman

Import both files from `postman/`:

- `Oauth-fastApi.postman_collection.json`
- `Oauth-fastApi.postman_environment.json`

Run requests in this order:

1. `Health Check`
2. `Register User`
3. `Get Token` (automatically saves `accessToken` into environment)
4. `Get Current User`

## Detailed implementation guide

See `docs/IMPLEMENTATION.md` for architecture, data model, auth flow, and implementation details.

## Notes

- This project uses Alembic for schema versioning.
- For production, add stronger secret management and refresh token strategy.