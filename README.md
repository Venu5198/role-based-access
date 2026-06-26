# Secure Role-Based Student Management Backend

An enterprise-grade, secure backend for student management with JWT authentication,
Role-Based Access Control (RBAC), field-level authorization, and immutable audit logging.

## Technology Stack

| Component | Technology |
|---|---|
| Framework | FastAPI 0.115 (async) |
| Database | PostgreSQL 16 |
| ORM | SQLAlchemy 2.0 (async) |
| Migrations | Alembic |
| Password Hashing | Argon2id (`argon2-cffi`) |
| JWT Signing | RS256 asymmetric (`python-jose`) |
| Token Revocation | Redis 7 |
| Rate Limiting | slowapi |
| Logging | structlog (JSON) |
| Containerization | Docker + docker-compose |

## Quick Start

### 1. Clone and configure

```bash
git clone <repo>
cd Role-based
cp .env.example .env
# Edit .env with your settings
```

### 2. Generate RSA Key Pair

```bash
pip install cryptography
python scripts/generate_keys.py
```

### 3. Generate Fernet Encryption Key (for bank_account field)

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
# Copy output → FIELD_ENCRYPTION_KEY in .env
```

### 4. Start infrastructure

```bash
docker-compose up -d postgres redis
```

### 5. Install dependencies

```bash
pip install -r requirements.txt
```

### 6. Run database migrations

```bash
alembic upgrade head
```

### 7. Seed initial data (roles, permissions, admin user)

```bash
python scripts/seed_data.py
```

**Default admin credentials:**
- Email: `admin@sms.local`
- Password: `Admin@SecurePass123`

### 8. Start the server

```bash
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

### 9. View API documentation

- Swagger UI: http://localhost:8000/docs
- ReDoc: http://localhost:8000/redoc

---

## Architecture

```
┌──────────────────────────────────────────────────────────┐
│  Presentation (FastAPI Routers + Middleware)              │
│  ↓ Validate request schema                               │
│  ↓ JWT middleware                                        │
│  ↓ Role check dependency                                 │
├──────────────────────────────────────────────────────────┤
│  Application (Services + Business Logic)                  │
│  ↓ Subject-level authorization                           │
│  ↓ Override check                                        │
│  ↓ Field-level filtering                                 │
│  ↓ Audit logging                                         │
├──────────────────────────────────────────────────────────┤
│  Domain (ORM Models + Enums + Business Rules)            │
├──────────────────────────────────────────────────────────┤
│  Infrastructure (Repos + JWT + Argon2 + Redis + Email)   │
└──────────────────────────────────────────────────────────┘
```

## Role-Based Access Matrix

| Field | Professor | Asst. Prof | Principal | HOD | Dean | Chairman | Admin |
|---|---|---|---|---|---|---|---|
| id, name | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| gender | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ |
| blood_group | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| course, year | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ |
| own subject | ✅ | ✅ | ✅ all | ✅ all | ✅ all | ✅ all | ✅ all |
| marks | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ |
| pass_fail | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| bank_account 🔒 | ❌ | ❌ | ❌* | ❌* | ❌ | ❌* | ✅ |
| fee, discount | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |

> * Can be unlocked by Admin granting individual `view_bank_account` permission

## Authorization Flow

```
Request → JWT Verification → Role Check → Subject Check → Override Check → Field Filter → Response
```

If a professor's department doesn't match any student subject:
1. Check `access_overrides` table for active, non-expired override
2. If found → Allow (log as OVERRIDE access)
3. If not → HTTP 403 "Contact admin to get access"

## API Endpoints

### Authentication
| Method | Endpoint | Auth |
|---|---|---|
| POST | `/v1/register` | Public |
| POST | `/v1/login` | Public |
| POST | `/v1/logout` | JWT |
| POST | `/v1/token/refresh` | Refresh Token |
| GET | `/v1/me` | JWT |
| POST | `/v1/verify-email` | Public |
| POST | `/v1/forgot-password` | Public |
| POST | `/v1/reset-password` | Public |
| POST | `/v1/change-password` | JWT |

### Students
| Method | Endpoint | Min Role |
|---|---|---|
| GET | `/v1/students` | All Staff |
| GET | `/v1/students/{id}` | All Staff |
| POST | `/v1/students` | Admin |
| PUT | `/v1/students/{id}` | Admin |
| DELETE | `/v1/students/{id}` | Admin |

### Admin
| Method | Endpoint | Role |
|---|---|---|
| POST | `/v1/access-overrides` | Admin |
| GET | `/v1/access-overrides` | Admin |
| DELETE | `/v1/access-overrides/{id}` | Admin |
| GET | `/v1/roles` | Admin |
| GET | `/v1/permissions` | Admin |
| POST | `/v1/users/{id}/role` | Admin |
| POST | `/v1/users/{id}/permissions` | Admin |

## Security Features

- ✅ JWT RS256 (asymmetric) — private key never leaves server
- ✅ Argon2id password hashing with pepper
- ✅ Token revocation via Redis blacklist
- ✅ Refresh token rotation on each use
- ✅ Account lockout after 5 failed logins
- ✅ AES-256 field encryption for `bank_account`
- ✅ Rate limiting (10/min login, 100/min API)
- ✅ Security headers (HSTS, X-Frame-Options, CSP, etc.)
- ✅ Immutable audit logs (DELETE revoked from app user)
- ✅ Soft delete for students and users
- ✅ Input validation via Pydantic strict mode
- ✅ SQL injection prevention (ORM parameterized queries)
- ✅ CORS with explicit origin whitelist

## Running Tests

```bash
pip install -r requirements-dev.txt
pytest
```

## Generating a New Migration

```bash
alembic revision --autogenerate -m "description"
alembic upgrade head
```
