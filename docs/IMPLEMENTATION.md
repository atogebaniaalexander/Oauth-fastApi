# Implementation Documentation

This document explains how PostgreSQL support, authentication, and API workflows were implemented in this project.

## 1) Architecture overview

The application is structured into focused layers:

- `app/main.py`: FastAPI app setup and startup lifecycle.
- `app/core/config.py`: environment-driven settings.
- `app/core/security.py`: password hashing, JWT creation/validation, and authenticated user dependency.
- `app/core/oauth.py`: OAuth provider metadata + code/token/userinfo HTTP flows.
- `app/db/base.py`: SQLAlchemy declarative base.
- `app/db/session.py`: database engine and session dependency.
- `app/models/user.py`: ORM table mapping for users.
- `app/schemas/user.py`: request/response validation models.
- `app/api/routes/auth.py`: auth endpoints (register, token, me).

The runtime flow is:

1. App starts.
2. SQLAlchemy engine is created from `DATABASE_URL`.
3. Database schema is managed through Alembic migrations.
4. API requests use dependency-injected DB sessions.

## 2) PostgreSQL integration

### 2.1 Database connection

In `app/core/config.py`, `DATABASE_URL` is loaded from environment:

- Default: `postgresql+psycopg2://postgres:postgres@localhost:5432/oauth_fastapi`

In `app/db/session.py`:

- `create_engine(settings.database_url, pool_pre_ping=True)` creates the SQLAlchemy engine.
- `SessionLocal` is the session factory.
- `get_db()` yields a session per request and always closes it.

### 2.2 User model

In `app/models/user.py`, table `users` contains:

- `id` (primary key)
- `username` (unique, indexed)
- `full_name` (nullable)
- `hashed_password`
- `is_active`

### 2.3 Schema migrations with Alembic

Alembic files:

- `alembic.ini`: Alembic configuration entry point.
- `migrations/env.py`: migration runtime setup; reads `DATABASE_URL` from app settings.
- `migrations/versions/20260323_01_create_users_table.py`: initial schema revision.

Common commands:

- `alembic upgrade head`
- `alembic downgrade -1`
- `alembic revision --autogenerate -m "describe change"`

## 3) Authentication implementation

The codebase now supports two authentication paths:

- Local username/password OAuth2 password flow.
- Third-party OAuth2 authorization code flow (Google/GitHub) with local token issuance.

### 3.1 Password hashing

`app/core/security.py` uses Passlib bcrypt context:

- `get_password_hash(password)` for storing password hashes.
- `verify_password(plain, hashed)` for login checks.

### 3.2 JWT token generation

`create_access_token(data, expires_delta)`:

- Copies payload data.
- Adds `exp` claim using UTC time and configured expiration.
- Encodes with `SECRET_KEY` and `ALGORITHM`.

### 3.3 Authenticated user resolution

- `get_current_user()` extracts and validates JWT bearer token.
- It reads `sub` claim (username).
- `get_current_active_user()` resolves username to DB user and rejects missing/inactive users.

### 3.4 Third-party OAuth authorization code flow

Endpoints in `app/api/routes/auth.py`:

- `GET /auth/oauth/providers`
- `GET /auth/oauth/{provider}/login`
- `GET /auth/oauth/{provider}/callback`

Supported providers:

- `google`
- `github`

Flow details:

1. Client opens `/auth/oauth/{provider}/login`.
2. API builds provider authorization URL including `state`.
3. `state` is a signed JWT created by `create_oauth_state()` to prevent CSRF.
4. Provider redirects user to `/auth/oauth/{provider}/callback?code=...&state=...`.
5. API validates state with `verify_oauth_state()`.
6. API exchanges authorization code at provider token endpoint.
7. API fetches provider user profile from userinfo endpoint.
8. API maps provider identity to local username (`{provider}_{subject}`), creates user if needed.
9. API returns local API JWT bearer token.

Subject mapping:

- Google: `sub`
- GitHub: `id`

The returned token is the API's own JWT and is used with `Authorization: Bearer <token>` on protected API routes.

## 4) API endpoint behavior

### 4.1 `POST /auth/register`

Input schema: `UserCreate`

- Validates username/password lengths.
- Checks duplicate username.
- Stores hashed password, never plaintext.
- Returns `UserPublic`.

### 4.2 `POST /auth/token`

Input format: form data (`username`, `password`) via OAuth2PasswordRequestForm.

- Looks up user by username.
- Verifies password hash.
- Returns:

```json
{
  "access_token": "<jwt>",
  "token_type": "bearer"
}
```

### 4.3 `GET /auth/me`

Requires header:

`Authorization: Bearer <access_token>`

Returns current user profile (`UserPublic`) after token + DB verification.

## 5) Postman implementation

Two files are included in `postman/`:

- `Oauth-fastApi.postman_collection.json`
- `Oauth-fastApi.postman_environment.json`

Collection requests:

1. `Health Check`
2. `Register User`
3. `Get Token`
4. `Get Current User`

`Get Token` test script automatically saves token:

- Reads `access_token` from response JSON.
- Sets environment variable `accessToken`.

`Get Current User` uses `Bearer {{accessToken}}`.

## 6) Environment variables

Defined in `.env.example`:

- `APP_NAME`
- `APP_VERSION`
- `API_PREFIX`
- `APP_BASE_URL`
- `SECRET_KEY`
- `ALGORITHM`
- `ACCESS_TOKEN_EXPIRE_MINUTES`
- `OAUTH_STATE_EXPIRE_MINUTES`
- `DATABASE_URL`
- `GOOGLE_CLIENT_ID`
- `GOOGLE_CLIENT_SECRET`
- `GITHUB_CLIENT_ID`
- `GITHUB_CLIENT_SECRET`

## 7) Local development workflow

1. `docker compose up -d postgres`
2. `cp .env.example .env`
3. `pip install -r requirements.txt`
4. `alembic upgrade head`
5. `uvicorn app.main:app --reload`

## 8) Security and production hardening notes

- Replace default `SECRET_KEY` with a strong random value.
- Add rate limiting and account lockout for brute-force protection.
- Add refresh tokens + token revocation strategy.
- Use HTTPS and secure secret storage in production.
