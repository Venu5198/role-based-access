# Secure Role-Based Student Management Backend — Implementation Plan

## Technology Stack Decision

| Concern | Choice | Rationale |
|---|---|---|
| Language | **Python 3.12** | Mature async ecosystem, type safety, rich libraries |
| Framework | **FastAPI** | Native async, OpenAPI auto-generation, Pydantic v2, Dependency Injection |
| ORM | **SQLAlchemy 2.0 (async)** | Full async support, migration tooling, type-safe queries |
| Migrations | **Alembic** | Best-in-class for SQLAlchemy; transactional DDL |
| Database | **PostgreSQL 16** | ACID, row-level security, JSONB, pgcrypto |
| Password Hashing | **Argon2id (argon2-cffi)** | Memory-hard, PHC winner, OWASP recommended |
| JWT | **python-jose + cryptography** | RS256 asymmetric signing; private key stays server-side |
| Rate Limiting | **slowapi (Redis-backed)** | Pluggable, per-endpoint limits |
| Caching / Token Revocation | **Redis 7** | Fast TTL-based token blacklist |
| Validation | **Pydantic v2** | Strict mode, no extra fields, field-level redaction |
| Background Tasks | **FastAPI BackgroundTasks** (→ Celery for email) | Audit log writes, email dispatch |
| Testing | **pytest-asyncio + httpx** | Async test client, isolation per transaction |
| Container | **Docker + docker-compose** | Reproducible environment |
| Secrets | **.env + python-decouple** | 12-Factor App compliance |

---

## 1. Functional Requirements

### 1.1 Authentication
- FR-01: Users can register with name, email, password, confirm_password
- FR-02: Email must be unique; password policy enforced (≥12 chars, uppercase, digit, symbol)
- FR-03: Passwords stored as Argon2id hashes; plaintext never persisted
- FR-04: Login issues a short-lived Access Token (5 min) and a long-lived Refresh Token (60 min)
- FR-05: Refresh Token endpoint issues new Access Token without re-login
- FR-06: Logout invalidates the active Refresh Token
- FR-07: Account locked for 15 minutes after 5 consecutive failed logins
- FR-08: Email verification required before account activation
- FR-09: Password Reset flow via secure time-limited token sent to email
- FR-10: Password Change flow for authenticated users
- FR-11: `/v1/me` returns current user profile

### 1.2 Authorization
- FR-12: Every protected endpoint validates JWT before any business logic executes
- FR-13: RBAC enforced — role determines base access permissions
- FR-14: Field-level authorization — response fields filtered per role
- FR-15: Subject-level authorization — professors only see their own subject's data
- FR-16: Exception/Override access — admin can grant time-limited cross-subject access
- FR-17: Exception access has an expiry date; expired overrides are ignored

### 1.3 Student Management
- FR-18: CRUD operations on students
- FR-19: List students with pagination, filtering, sorting, search
- FR-20: Soft delete (students marked deleted, not physically removed)
- FR-21: Each role receives only the fields they are authorized to see

### 1.4 User & Role Management
- FR-22: Admin can assign roles to users
- FR-23: Admin can grant/revoke permissions on a per-user basis
- FR-24: Admin can list all roles and permissions

### 1.5 Access Overrides
- FR-25: Admin can create an override granting a professor access to a specific student
- FR-26: Override stores: professor_id, student_id, reason, expiry_date, granted_by
- FR-27: Admin can list and delete overrides

### 1.6 Audit Logging
- FR-28: Every protected API call generates an audit log record
- FR-29: Audit log stores: user_id, role, endpoint, method, student_id, timestamp, ip, status, response_code, request_id

---

## 2. Non-Functional Requirements

| ID | Category | Requirement |
|---|---|---|
| NFR-01 | Security | JWT RS256 signed; keys rotatable without downtime |
| NFR-02 | Security | All sensitive fields masked in logs and error responses |
| NFR-03 | Security | Rate limiting: 10 req/min login, 100 req/min API |
| NFR-04 | Security | Secure HTTP headers (HSTS, X-Frame-Options, CSP, X-Content-Type-Options) |
| NFR-05 | Security | CORS configured to allowed origins only |
| NFR-06 | Performance | p95 latency < 200ms for student reads |
| NFR-07 | Performance | Async I/O throughout; no blocking calls in event loop |
| NFR-08 | Reliability | Database connection pooling with health checks |
| NFR-09 | Maintainability | Clean Architecture; no business logic in controllers |
| NFR-10 | Observability | Structured JSON logging with correlation IDs |
| NFR-11 | Scalability | Stateless application; horizontal scaling ready |
| NFR-12 | Compliance | Audit logs immutable; no DELETE on audit_logs table |
| NFR-13 | Testing | ≥ 85% code coverage |
| NFR-14 | Documentation | Full OpenAPI/Swagger spec auto-generated |
| NFR-15 | Versioning | All endpoints under `/v1/`; version in URL |

---

## 3. Use Cases

```
UC-01: Register new user
UC-02: Verify email
UC-03: Login and receive tokens
UC-04: Refresh access token
UC-05: Logout
UC-06: Change password (authenticated)
UC-07: Reset forgotten password
UC-08: View own profile (/me)
UC-09: Admin assigns role to user
UC-10: Admin grants permission override to user
UC-11: Professor views student (own subject only)
UC-12: Principal/HOD views student academic record
UC-13: Dean views cross-department academic records
UC-14: Chairman views all except highly sensitive fields
UC-15: Admin views complete student record
UC-16: Admin creates access override
UC-17: Admin expires/deletes access override
UC-18: Professor with override views student outside their subject
UC-19: Create student record
UC-20: Update student record
UC-21: Soft-delete student record
UC-22: List/search/filter/paginate students
UC-23: View audit logs (Admin only)
```

---

## 4. RBAC Matrix

### 4.1 Field-Level Access Matrix

| Field | Professor | Asst. Prof | Principal | HOD | Dean | Chairman | Admin |
|---|---|---|---|---|---|---|---|
| id | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| name | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| gender | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ |
| blood_group | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| course | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ |
| subjects (own only) | ✅ own | ✅ own | ✅ all | ✅ all | ✅ all | ✅ all | ✅ all |
| marks | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ |
| pass_fail | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| bank_account | ❌ | ❌ | ❌* | ❌* | ❌ | ❌* | ✅ |
| fee | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |
| discount | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ | ✅ |
| year | ❌ | ❌ | ✅ | ✅ | ✅ | ✅ | ✅ |

> *  = Can be unlocked via explicit `bank_account` permission granted by Admin

### 4.2 API-Level Access Matrix

| Endpoint | Professor | Asst.Prof | Principal | HOD | Dean | Chairman | Admin |
|---|---|---|---|---|---|---|---|
| GET /v1/student | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ |
| GET /v1/student/{id} | ✅* | ✅* | ✅ | ✅ | ✅ | ✅ | ✅ |
| POST /v1/student | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| PUT /v1/student/{id} | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| DELETE /v1/student/{id} | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| POST /v1/access-overrides | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| GET /v1/access-overrides | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| DELETE /v1/access-overrides/{id} | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| POST /v1/users/{id}/role | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |
| GET /v1/roles | ❌ | ❌ | ❌ | ❌ | ❌ | ❌ | ✅ |

> * = Subject-matching required, or active override must exist

---

## 5. Authorization Flow

```
Incoming Request
       │
       ▼
┌─────────────────────┐
│  JWT Middleware      │  ← Extracts Bearer token from Authorization header
│  1. Token present?  │
│  2. Signature valid?│  ← RS256 public key verification
│  3. Not expired?    │
│  4. Not blacklisted?│  ← Redis TTL check (for logout/revocation)
└────────┬────────────┘
         │ Valid Token
         ▼
┌─────────────────────┐
│  User Context       │  ← user_id, email, role, department, permissions
│  Extraction         │  from JWT claims (no DB hit needed)
└────────┬────────────┘
         │
         ▼
┌─────────────────────┐
│  Role Check         │  ← Is role permitted for this endpoint?
│  (API-Level RBAC)   │
└────────┬────────────┘
         │ Role allowed
         ▼
┌─────────────────────┐      ┌──────────────────────┐
│  Subject Check      │─NO──▶│  Override Check       │
│  (Professor/        │      │  DB: access_overrides │
│   Asst.Prof only)   │      │  Active + not expired?│
└────────┬────────────┘      └────────┬─────────────┘
         │ Subject matches             │ Override found
         ▼                             ▼
┌──────────────────────────────────────────────────┐
│  Field-Level Filtering (Pydantic response schema) │
│  Filter fields based on role permissions          │
└────────────────────────┬─────────────────────────┘
                         │
                         ▼
                  Return Response + Write Audit Log
```

---

## 6. JWT Authentication Flow

```
Client                    FastAPI Backend                    PostgreSQL / Redis
  │                             │                                    │
  │─── POST /v1/login ─────────▶│                                    │
  │    {email, password}        │─── SELECT user WHERE email ───────▶│
  │                             │◀── user record ────────────────────│
  │                             │                                    │
  │                             │  argon2.verify(password, hash)     │
  │                             │  [asyncio.to_thread]               │
  │                             │                                    │
  │                             │─── INSERT login_history ──────────▶│
  │                             │─── INSERT refresh_tokens ─────────▶│
  │                             │                                    │
  │◀── 200 OK ─────────────────│                                    │
  │    {access_token (5m),      │                                    │
  │     refresh_token (60m),    │                                    │
  │     token_type: "bearer"}   │                                    │
```

### JWT Payload Structure
```json
{
  "sub": "user_uuid",
  "email": "user@example.com",
  "role": "Professor",
  "department": "Maths",
  "permissions": ["view_students", "view_own_subject"],
  "jti": "unique_token_id",
  "iat": 1700000000,
  "exp": 1700000300,
  "token_type": "access"
}
```

---

## 7. Refresh Token Flow

```
Client                         FastAPI
  │                               │
  │  (Access token expires)       │
  │◀─── 401 Unauthorized ────────│
  │                               │
  │─── POST /v1/token/refresh ──▶│
  │    {refresh_token}            │
  │                               │  1. Validate refresh token signature
  │                               │  2. Check not expired
  │                               │  3. Lookup in DB: refresh_tokens table
  │                               │     (not revoked, not expired)
  │                               │  4. Issue new access token (new jti)
  │                               │  5. Optionally rotate refresh token
  │◀── 200 {new_access_token} ───│
  │                               │
  │─── Retry original request ──▶│
```

---

## 8. Exception Access Flow

```
Professor (Social Dept)
         │
         │ GET /v1/student/42
         ▼
   JWT Valid? ─── No ──▶ 401
         │
      Yes ▼
   Role = Professor? ─── No ──▶ 403
         │
      Yes ▼
   Student 42 subjects ∩ Professor's dept = ∅?
         │
      Yes ▼ (no match — would normally deny)
         │
   Check access_overrides WHERE:
     professor_id = current_user.id
     AND student_id = 42
     AND expiry_date > NOW()
     AND is_active = true
         │
   Found? ─── No ──▶ 403 {
         │           "message": "You are not authorized to view
         │            student id 42. Contact admin to get access."
         │          }
      Yes ▼
   Allow access with Professor-level field filtering
   Audit log: access_type = "OVERRIDE"
```

---

## 9. Database Schema

### 9.1 Tables

#### `users`
```sql
CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            VARCHAR(255) NOT NULL,
    email           VARCHAR(255) UNIQUE NOT NULL,
    password_hash   TEXT NOT NULL,
    is_active       BOOLEAN DEFAULT FALSE,   -- activated after email verification
    is_locked       BOOLEAN DEFAULT FALSE,
    lock_until      TIMESTAMPTZ,
    failed_attempts INTEGER DEFAULT 0,
    email_verified  BOOLEAN DEFAULT FALSE,
    is_deleted      BOOLEAN DEFAULT FALSE,
    created_at      TIMESTAMPTZ DEFAULT NOW(),
    updated_at      TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_users_email ON users(email);
```

#### `roles`
```sql
CREATE TABLE roles (
    id          SERIAL PRIMARY KEY,
    name        VARCHAR(100) UNIQUE NOT NULL,  -- Professor, HOD, Dean, etc.
    description TEXT,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);
```

#### `permissions`
```sql
CREATE TABLE permissions (
    id          SERIAL PRIMARY KEY,
    code        VARCHAR(100) UNIQUE NOT NULL,  -- view_bank_account, view_marks, etc.
    description TEXT,
    created_at  TIMESTAMPTZ DEFAULT NOW()
);
```

#### `role_permissions`
```sql
CREATE TABLE role_permissions (
    role_id       INTEGER REFERENCES roles(id) ON DELETE CASCADE,
    permission_id INTEGER REFERENCES permissions(id) ON DELETE CASCADE,
    PRIMARY KEY (role_id, permission_id)
);
```

#### `user_roles`
```sql
CREATE TABLE user_roles (
    user_id    UUID REFERENCES users(id) ON DELETE CASCADE,
    role_id    INTEGER REFERENCES roles(id) ON DELETE CASCADE,
    assigned_by UUID REFERENCES users(id),
    assigned_at TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (user_id, role_id)
);
```

#### `user_permissions` (per-user exceptions)
```sql
CREATE TABLE user_permissions (
    user_id       UUID REFERENCES users(id) ON DELETE CASCADE,
    permission_id INTEGER REFERENCES permissions(id) ON DELETE CASCADE,
    granted_by    UUID REFERENCES users(id),
    granted_at    TIMESTAMPTZ DEFAULT NOW(),
    PRIMARY KEY (user_id, permission_id)
);
```

#### `departments`
```sql
CREATE TABLE departments (
    id    SERIAL PRIMARY KEY,
    name  VARCHAR(100) UNIQUE NOT NULL,
    code  VARCHAR(20) UNIQUE NOT NULL
);
```

#### `user_departments`
```sql
CREATE TABLE user_departments (
    user_id       UUID REFERENCES users(id) ON DELETE CASCADE,
    department_id INTEGER REFERENCES departments(id) ON DELETE CASCADE,
    PRIMARY KEY (user_id, department_id)
);
```

#### `students`
```sql
CREATE TABLE students (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    student_code VARCHAR(50) UNIQUE NOT NULL,
    name         VARCHAR(255) NOT NULL,
    gender       VARCHAR(20),
    blood_group  VARCHAR(10),
    course       VARCHAR(100),
    year         INTEGER,
    pass_fail    VARCHAR(10),
    bank_account TEXT,          -- encrypted at rest (pgcrypto / app-level AES)
    fee          NUMERIC(12,2),
    discount     NUMERIC(5,2),
    is_deleted   BOOLEAN DEFAULT FALSE,
    created_at   TIMESTAMPTZ DEFAULT NOW(),
    updated_at   TIMESTAMPTZ DEFAULT NOW(),
    created_by   UUID REFERENCES users(id)
);
CREATE INDEX idx_students_course ON students(course);
CREATE INDEX idx_students_year ON students(year);
```

#### `subjects`
```sql
CREATE TABLE subjects (
    id            SERIAL PRIMARY KEY,
    name          VARCHAR(100) NOT NULL,
    department_id INTEGER REFERENCES departments(id),
    UNIQUE(name, department_id)
);
```

#### `student_subjects`
```sql
CREATE TABLE student_subjects (
    student_id UUID REFERENCES students(id) ON DELETE CASCADE,
    subject_id INTEGER REFERENCES subjects(id) ON DELETE CASCADE,
    marks      NUMERIC(5,2),
    PRIMARY KEY (student_id, subject_id)
);
```

#### `refresh_tokens`
```sql
CREATE TABLE refresh_tokens (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id     UUID REFERENCES users(id) ON DELETE CASCADE,
    token_hash  TEXT NOT NULL,         -- SHA-256 hash of the actual token
    jti         UUID UNIQUE NOT NULL,  -- JWT ID to match claim
    issued_at   TIMESTAMPTZ DEFAULT NOW(),
    expires_at  TIMESTAMPTZ NOT NULL,
    revoked     BOOLEAN DEFAULT FALSE,
    revoked_at  TIMESTAMPTZ,
    user_agent  TEXT,
    ip_address  INET
);
CREATE INDEX idx_refresh_tokens_jti ON refresh_tokens(jti);
CREATE INDEX idx_refresh_tokens_user ON refresh_tokens(user_id);
```

#### `access_overrides`
```sql
CREATE TABLE access_overrides (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    professor_id UUID REFERENCES users(id) ON DELETE CASCADE,
    student_id   UUID REFERENCES students(id) ON DELETE CASCADE,
    reason       TEXT NOT NULL,
    granted_by   UUID REFERENCES users(id),
    granted_at   TIMESTAMPTZ DEFAULT NOW(),
    expiry_date  TIMESTAMPTZ NOT NULL,
    is_active    BOOLEAN DEFAULT TRUE,
    UNIQUE(professor_id, student_id)
);
CREATE INDEX idx_overrides_professor ON access_overrides(professor_id, student_id, expiry_date);
```

#### `audit_logs`
```sql
CREATE TABLE audit_logs (
    id           BIGSERIAL PRIMARY KEY,
    request_id   UUID NOT NULL,
    user_id      UUID,
    role         VARCHAR(100),
    endpoint     TEXT NOT NULL,
    method       VARCHAR(10) NOT NULL,
    student_id   UUID,
    ip_address   INET,
    status       VARCHAR(20),    -- SUCCESS, DENIED, ERROR
    response_code INTEGER,
    access_type  VARCHAR(30),    -- NORMAL, OVERRIDE, ANONYMOUS
    created_at   TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_audit_user ON audit_logs(user_id, created_at DESC);
CREATE INDEX idx_audit_student ON audit_logs(student_id, created_at DESC);
CREATE INDEX idx_audit_created ON audit_logs(created_at DESC);
-- Prevent tampering:
REVOKE DELETE ON audit_logs FROM PUBLIC;
```

#### `login_history`
```sql
CREATE TABLE login_history (
    id         BIGSERIAL PRIMARY KEY,
    user_id    UUID REFERENCES users(id),
    ip_address INET,
    user_agent TEXT,
    success    BOOLEAN,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX idx_login_history_user ON login_history(user_id, created_at DESC);
```

#### `email_verification_tokens`
```sql
CREATE TABLE email_verification_tokens (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    UUID REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    used       BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

#### `password_reset_tokens`
```sql
CREATE TABLE password_reset_tokens (
    id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id    UUID REFERENCES users(id) ON DELETE CASCADE,
    token_hash TEXT NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    used       BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
```

---

## 10. ER Diagram

```
┌──────────┐     ┌───────────────┐     ┌──────────┐
│  users   │────<│  user_roles   │>────│  roles   │
│──────────│     └───────────────┘     │──────────│
│ id (PK)  │                           │ id (PK)  │
│ name     │     ┌─────────────────┐   │ name     │
│ email    │────<│user_permissions │   └────┬─────┘
│ password │     └─────────────────┘        │
│ is_active│                           ┌────▼──────────────┐
│ is_locked│     ┌───────────────┐     │  role_permissions │
└────┬─────┘     │user_departments│    │──────────────────┤
     │           └───────────────┘    │  role_id (FK)    │
     │                                │  permission_id(FK)│
     │           ┌──────────────┐     └──────────────────┘
     │           │  departments │          │
     │           └──────┬───────┘     ┌───▼──────────┐
     │                  │             │  permissions  │
     │           ┌──────▼───────┐     │──────────────│
     │           │   subjects   │     │ id (PK)      │
     │           └──────┬───────┘     │ code         │
     │                  │             └──────────────┘
     │           ┌──────▼──────────┐
     │           │ student_subjects │
     │           └──────┬──────────┘
     │                  │
     │           ┌──────▼───────┐     ┌─────────────────┐
     │           │   students   │────<│  access_overrides│
     │           │──────────────│     └─────────────────┘
     │           │ id (PK)      │
     │           │ name         │     ┌─────────────────┐
     │           │ bank_account │     │  refresh_tokens  │
     │           │ fee / disc.  │────<│─────────────────│
     │           └──────────────┘     │ user_id (FK)    │
     │                                └─────────────────┘
     │
     ├──────────────────────────────▶ audit_logs
     ├──────────────────────────────▶ login_history
     ├──────────────────────────────▶ email_verification_tokens
     └──────────────────────────────▶ password_reset_tokens
```

---

## 11. API Specifications

### Auth APIs
| Method | Endpoint | Description | Auth |
|---|---|---|---|
| POST | `/v1/register` | Register new user | Public |
| POST | `/v1/login` | Login, get tokens | Public |
| POST | `/v1/logout` | Revoke refresh token | JWT |
| POST | `/v1/token/refresh` | Get new access token | Refresh token |
| GET | `/v1/me` | Get own profile | JWT |
| POST | `/v1/verify-email` | Confirm email token | Public |
| POST | `/v1/forgot-password` | Initiate reset | Public |
| POST | `/v1/reset-password` | Set new password | Reset token |
| POST | `/v1/change-password` | Change password (auth) | JWT |

### Student APIs
| Method | Endpoint | Description | Min Role |
|---|---|---|---|
| GET | `/v1/students` | List students (paginated) | Professor |
| GET | `/v1/students/{id}` | Get student by ID | Professor |
| POST | `/v1/students` | Create student | Admin |
| PUT | `/v1/students/{id}` | Update student | Admin |
| DELETE | `/v1/students/{id}` | Soft-delete student | Admin |

### Override APIs (Admin only)
| Method | Endpoint | Description |
|---|---|---|
| POST | `/v1/access-overrides` | Create override |
| GET | `/v1/access-overrides` | List overrides |
| DELETE | `/v1/access-overrides/{id}` | Delete override |

### Role/Permission APIs (Admin only)
| Method | Endpoint | Description |
|---|---|---|
| GET | `/v1/roles` | List all roles |
| GET | `/v1/permissions` | List all permissions |
| POST | `/v1/users/{id}/role` | Assign role to user |
| POST | `/v1/users/{id}/permissions` | Grant/revoke permissions |

---

## 12. Request/Response Models (Selected)

### POST /v1/login
**Request:**
```json
{ "email": "john@example.com", "password": "SecurePass123!" }
```
**Response 200:**
```json
{
  "access_token": "eyJ...",
  "refresh_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 300
}
```
**Response 401:**
```json
{ "error": "INVALID_CREDENTIALS", "message": "Invalid email or password." }
```

### GET /v1/students/1 (as Professor - Maths dept)
**Response 200:**
```json
{
  "id": "uuid",
  "name": "Raju",
  "subject": "Maths",
  "result": "Pass"
}
```

### GET /v1/students/1 (Social Professor, no override)
**Response 403:**
```json
{
  "error": "SUBJECT_ACCESS_DENIED",
  "message": "You are not authorized to view student id 1. Contact admin to get access."
}
```

---

## 13. Folder Structure

```
c:\devops\Role-based\
├── app/
│   ├── main.py                    # FastAPI app factory
│   ├── config.py                  # Settings (pydantic-settings)
│   ├── database.py                # Async SQLAlchemy engine + session
│   │
│   ├── domain/                    # Enterprise Business Rules
│   │   ├── models/                # SQLAlchemy ORM models
│   │   │   ├── user.py
│   │   │   ├── student.py
│   │   │   ├── role.py
│   │   │   ├── permission.py
│   │   │   ├── refresh_token.py
│   │   │   ├── access_override.py
│   │   │   ├── audit_log.py
│   │   │   └── ...
│   │   └── enums.py               # Role names, permission codes, etc.
│   │
│   ├── application/               # Application Business Rules
│   │   ├── schemas/               # Pydantic request/response models
│   │   │   ├── auth.py
│   │   │   ├── student.py
│   │   │   ├── user.py
│   │   │   └── ...
│   │   ├── services/              # Business logic
│   │   │   ├── auth_service.py
│   │   │   ├── student_service.py
│   │   │   ├── user_service.py
│   │   │   ├── override_service.py
│   │   │   └── audit_service.py
│   │   └── use_cases/             # Orchestration layer (optional)
│   │
│   ├── infrastructure/            # Frameworks & Drivers
│   │   ├── repositories/
│   │   │   ├── user_repository.py
│   │   │   ├── student_repository.py
│   │   │   ├── token_repository.py
│   │   │   ├── override_repository.py
│   │   │   └── audit_repository.py
│   │   ├── security/
│   │   │   ├── jwt_handler.py     # RS256 encode/decode
│   │   │   ├── password_handler.py # Argon2id hash/verify
│   │   │   └── token_blacklist.py # Redis integration
│   │   ├── email/
│   │   │   └── email_service.py   # SMTP / Mailtrap
│   │   └── cache/
│   │       └── redis_client.py
│   │
│   ├── presentation/              # Interface Adapters
│   │   ├── api/
│   │   │   ├── v1/
│   │   │   │   ├── auth.py
│   │   │   │   ├── students.py
│   │   │   │   ├── users.py
│   │   │   │   ├── overrides.py
│   │   │   │   └── roles.py
│   │   │   └── router.py          # Aggregates all v1 routers
│   │   └── middleware/
│   │       ├── auth_middleware.py
│   │       ├── audit_middleware.py
│   │       ├── rate_limit.py
│   │       ├── security_headers.py
│   │       └── request_id.py
│   │
│   └── core/
│       ├── exceptions.py          # Custom exceptions
│       ├── error_handlers.py      # Global exception handlers
│       ├── dependencies.py        # FastAPI Depends factories
│       ├── field_filter.py        # Field-level authorization engine
│       └── logging_config.py     # Structured JSON logging
│
├── migrations/                    # Alembic
│   ├── env.py
│   └── versions/
│
├── tests/
│   ├── conftest.py
│   ├── unit/
│   │   ├── test_jwt.py
│   │   ├── test_password.py
│   │   ├── test_field_filter.py
│   │   └── test_services.py
│   ├── integration/
│   │   ├── test_auth_api.py
│   │   ├── test_student_api.py
│   │   ├── test_overrides_api.py
│   │   └── test_rbac.py
│   └── security/
│       ├── test_jwt_security.py
│       └── test_authorization.py
│
├── keys/
│   ├── private.pem               # RS256 signing key (never committed)
│   └── public.pem
│
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── requirements-dev.txt
├── .env.example
├── alembic.ini
└── README.md
```

---

## 14. Clean Architecture Design

```
┌────────────────────────────────────────────────────────────┐
│  Presentation Layer (FastAPI Routers)                      │
│  - Validates HTTP requests via Pydantic schemas            │
│  - Calls service layer only                                │
│  - Returns filtered response via role-specific schema      │
└───────────────────────────┬────────────────────────────────┘
                            │ calls
┌───────────────────────────▼────────────────────────────────┐
│  Application Layer (Services + Use Cases)                  │
│  - Business logic lives here                               │
│  - Calls repositories for data                             │
│  - Applies field-level filtering                           │
│  - Issues authorization decisions                          │
└───────────────────────────┬────────────────────────────────┘
                            │ calls
┌───────────────────────────▼────────────────────────────────┐
│  Domain Layer (ORM Models, Enums, Entities)                │
│  - Pure Python; no framework dependencies                  │
│  - Business entities and rules                             │
└───────────────────────────┬────────────────────────────────┘
                            │ implemented by
┌───────────────────────────▼────────────────────────────────┐
│  Infrastructure Layer (Repositories, Email, Redis, JWT)    │
│  - SQLAlchemy queries                                      │
│  - Redis token blacklist                                   │
│  - Email dispatch                                          │
└────────────────────────────────────────────────────────────┘
```

**Dependency Rule**: Outer layers depend on inner layers. Inner layers know nothing about outer layers.

---

## 15. Security Design

### Threat Model Mitigations

| Threat | Mitigation |
|---|---|
| Broken Authentication | Argon2id + Account lockout + Secure JWT |
| Broken Object Level Auth | Row-level owner checks in repository |
| Broken Object Property Level Auth | Pydantic field-level schema per role |
| Broken Function Level Auth | `Depends(require_role(...))` on every route |
| JWT Algorithm Confusion | Algorithm pinned to RS256; `alg` header validated |
| Token replay after logout | Redis blacklist checked on every request |
| SQL Injection | SQLAlchemy ORM parameterized queries only |
| Mass Assignment | Pydantic strict models; no `**kwargs` from request |
| Sensitive Data Exposure | Bank account encrypted at app level; masked in logs |
| SSRF / Header Injection | Pydantic validators on all inputs |
| Brute Force | Rate limiting on /login; account lockout |
| CORS Misconfiguration | Explicit origin whitelist from env config |
| Information Leakage | Generic error messages externally; details in logs only |

### Security Headers (via middleware)
```
Strict-Transport-Security: max-age=31536000; includeSubDomains
X-Frame-Options: DENY
X-Content-Type-Options: nosniff
Content-Security-Policy: default-src 'none'
Referrer-Policy: no-referrer
Permissions-Policy: geolocation=(), microphone=()
```

---

## 16. Sequence Diagrams

### Login Sequence
```
Client → POST /v1/login
       → AuthRouter (validates schema)
       → AuthService.login()
         → UserRepository.get_by_email()
         → PasswordHandler.verify() [asyncio.to_thread]
         → Check account lock / failed attempts
         → JWTHandler.create_access_token()
         → JWTHandler.create_refresh_token()
         → TokenRepository.store_refresh_token()
         → LoginHistoryRepository.record()
       ← 200 {access_token, refresh_token}
```

### Protected Student Request Sequence
```
Client → GET /v1/students/42 [Bearer: access_token]
       → AuthMiddleware
         → JWTHandler.decode() [verify sig + exp]
         → Redis.exists(jti) [blacklist check]
         → Extract UserContext
       → RoleChecker.check(required_role=["Professor", ...])
       → StudentRouter → StudentService.get_student(42, user_ctx)
         → SubjectAuthChecker.can_access(user, student)
           → OverrideRepository.check(user.id, 42) [if denied]
         → StudentRepository.get_by_id(42)
         → FieldFilter.apply(student, user.role, user.permissions)
       ← Filtered response + AuditLog.write() [BackgroundTask]
```

---

## 17. Class Diagrams

```
UserContext
 ├── user_id: UUID
 ├── email: str
 ├── role: RoleEnum
 ├── department: str
 ├── permissions: List[str]
 └── jti: str

FieldFilter
 ├── ROLE_FIELDS: Dict[RoleEnum, Set[str]]
 └── apply(student: Student, role: RoleEnum, extra_perms: List[str]) → dict

SubjectAuthorizer
 ├── is_subject_role(role: RoleEnum) → bool
 └── can_access(user: UserContext, student: Student, overrides: List) → bool

JWTHandler
 ├── create_access_token(payload: dict) → str
 ├── create_refresh_token(user_id: UUID) → Tuple[str, UUID]
 └── decode(token: str) → dict

PasswordHandler
 ├── hash(password: str) → str
 ├── verify(hash: str, password: str) → bool
 └── needs_rehash(hash: str) → bool
```

---

## 18. Middleware Design

```
Request Pipeline (order matters):

1. RequestIDMiddleware      → Attach X-Request-ID (UUID) to every request
2. SecurityHeadersMiddleware→ Add security headers to every response
3. CORSMiddleware           → Handle preflight; enforce allowed origins
4. RateLimitMiddleware      → Check per-endpoint rate limits via Redis
5. AuthMiddleware           → Extract + validate JWT; populate request.state.user
6. AuditMiddleware          → Intercept response; write audit log as background task

Route Handler executes here

7. Global ExceptionHandler  → Catch all unhandled errors; return sanitized response
```

---

## 19. Error Handling Strategy

All errors follow a consistent envelope:
```json
{
  "error": "ERROR_CODE",
  "message": "Human readable message",
  "details": [...],         // only validation errors
  "request_id": "uuid"
}
```

| HTTP Code | Error Code | Scenario |
|---|---|---|
| 400 | VALIDATION_ERROR | Request body/query param fails Pydantic |
| 401 | TOKEN_EXPIRED | JWT has expired |
| 401 | INVALID_TOKEN | JWT signature invalid |
| 401 | INVALID_CREDENTIALS | Wrong email/password |
| 403 | INSUFFICIENT_ROLE | Role not allowed for endpoint |
| 403 | SUBJECT_ACCESS_DENIED | Professor subject mismatch, no override |
| 404 | STUDENT_NOT_FOUND | Student ID not found |
| 409 | EMAIL_ALREADY_EXISTS | Duplicate registration |
| 422 | UNPROCESSABLE_ENTITY | Business rule violation |
| 423 | ACCOUNT_LOCKED | Too many failed logins |
| 429 | RATE_LIMIT_EXCEEDED | Too many requests |
| 500 | INTERNAL_ERROR | Unexpected server error |

**No stack traces in production responses.** Internal details written to structured logs only.

---

## 20. Audit Logging Strategy

- **When**: After every protected request (success AND failure)
- **How**: FastAPI `BackgroundTask` — non-blocking; does not affect response latency
- **Storage**: `audit_logs` table in PostgreSQL (append-only)
- **Database DELETE revoked**: `REVOKE DELETE ON audit_logs FROM app_user;`
- **Sensitive fields**: IP and user agent stored; bank_account NEVER logged
- **Request ID**: Propagated via `X-Request-ID` header, tied every log entry to a trace
- **Retention policy**: Index on `created_at DESC`; archive to cold storage after 90 days

---

## 21. Testing Strategy

### Unit Tests (pytest)
- `test_jwt.py` — encode/decode, expiry, algorithm pinning, tampered signature
- `test_password.py` — hash, verify, rehash detection
- `test_field_filter.py` — each role receives correct fields, no leakage
- `test_subject_authorizer.py` — subject match, mismatch, override scenarios
- `test_services.py` — business logic without DB (mocked repositories)

### Integration Tests (pytest-asyncio + httpx + test DB)
- `test_auth_api.py` — register, login, logout, refresh, full flow
- `test_student_api.py` — CRUD with different roles
- `test_rbac.py` — each role gets expected fields, forbidden fields absent
- `test_overrides_api.py` — create override → professor accesses → delete → denied again

### Security Tests
- JWT with forged signature → 401
- JWT with wrong algorithm (HS256) → 401
- Expired JWT → 401
- Blacklisted JWT (after logout) → 401
- Role escalation attempt → 403
- SQL injection in query params → 400
- Professor accessing another subject → 403
- Rate limit exceeded → 429

---

## 22. Future Enhancements

1. **OpenTelemetry tracing** — distributed traces across services
2. **Cerbos / OPA** — externalize authorization policies for dynamic updates without redeployment
3. **Multi-tenancy** — add `institution_id` to support multiple schools
4. **GraphQL API** — field-level authorization fits naturally with GraphQL resolvers
5. **Event Sourcing** — replace audit triggers with domain events for full history replay
6. **gRPC API** — internal microservices communication
7. **Zero-Knowledge Proofs** — for privacy-preserving grade verification
8. **WebAuthn / Passkeys** — replace password-based auth
9. **API Gateway integration** — Kong / AWS API GW for rate limiting at edge
10. **Kubernetes deployment** — Helm chart for production cluster

---

## Open Questions

> [!IMPORTANT]
> **Q1 — Email backend**: Should email verification and password reset use a real SMTP server, or is a mock/log-only implementation acceptable for initial delivery? (Mailtrap is recommended for dev)

> [!IMPORTANT]
> **Q2 — Database**: Should PostgreSQL run as a local Docker container, or is there an existing DB instance? The plan includes a `docker-compose.yml` for local development.

> [!IMPORTANT]
> **Q3 — bank_account encryption**: The spec marks `bank_account` as highly sensitive. Should it be encrypted at the **application level** (AES-256 via Python `cryptography` lib) in addition to field-level access control, or is RBAC access control sufficient?

> [!NOTE]
> **Q4 — Dean access scope**: The spec says "Dean can access academic information across departments" but does not define if Dean can see `fee`/`discount`/`bank_account`. The plan treats Dean as having access to the same fields as Principal/HOD (no financial/bank data) unless you specify otherwise.

> [!NOTE]
> **Q5 — Chairman bank_account**: The spec says Chairman has access to "almost everything except Highly Sensitive" but elsewhere says `bank_account` should remain protected "unless business rules explicitly allow." The plan treats Chairman as NOT having bank_account access by default (matches Chairman row in matrix). Please confirm.

---

## Execution Phases

| Phase | Deliverables | Est. Effort |
|---|---|---|
| **Phase 1** | Project scaffold, Docker, DB schema, Alembic migrations | Foundation |
| **Phase 2** | Domain models, infrastructure (JWT, Argon2, Redis) | Security core |
| **Phase 3** | Auth APIs: register, login, logout, refresh, me | Auth complete |
| **Phase 4** | RBAC middleware, field filter engine, subject authorizer | Authorization |
| **Phase 5** | Student CRUD APIs with field-level filtering | Business feature |
| **Phase 6** | Override APIs, Permission APIs, Role APIs | Admin features |
| **Phase 7** | Audit logging middleware, security headers | Observability |
| **Phase 8** | Unit + Integration + Security tests | Quality |
| **Phase 9** | OpenAPI docs polish, README, docker-compose validation | Documentation |
