# Dependencies

## Backend Runtime (`requirements.txt`)

| Package | Purpose |
|---------|---------|
| sqlalchemy ≥2.0 | ORM |
| psycopg | PostgreSQL driver |
| bcrypt | Password hashing |
| reportlab | PDF invoices |
| openpyxl, python-docx, python-pptx | Document export |
| boto3 | S3/MinIO storage |
| redis | Rate limiting, cache |
| Pillow | Image processing |
| httpx | HTTP client |
| python-multipart | File uploads |

## Backend API (`backend/requirements.txt`)

| Package | Purpose |
|---------|---------|
| fastapi | REST framework |
| uvicorn | ASGI server |
| python-jose | JWT |
| pydantic-settings | Config |
| email-validator | EmailStr |

## Frontend (`frontend/package.json`)

| Package | Purpose |
|---------|---------|
| react 18 | UI framework |
| @mui/material 6 | Component library |
| @tanstack/react-query 5 | Server state |
| zustand 4 | Client auth state |
| axios | HTTP client |
| react-router-dom 6 | Routing |
| vite 5 | Build tool |
| typescript 5 | Type safety |

## Infrastructure (Docker Compose)

| Service | Image |
|---------|-------|
| db | postgres:16-alpine |
| redis | redis:7-alpine |
| minio | minio/minio |
| backend | Dockerfile.backend |
| frontend | Dockerfile.frontend (nginx) |
| worker | Dockerfile.backend |

## Removed (Legacy)

| Package | Was used for |
|---------|--------------|
| flet 0.84.0 | Desktop/web UI — now in `requirements-legacy.txt` only |

## Dev Tools

- pytest — Python tests
- `scripts/validate_system.py` — local health
- `scripts/verify_security.py` — 35+ security checks
