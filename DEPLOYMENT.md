# RawihGrading — Production Deployment & Cloud Architecture Guide

This document provides step-by-step instructions for deploying the **RawihGrading** Islamic Hadith narrator research platform (`FastAPI` + `PostgreSQL` + `Google Cloud Storage` + `Android APK`).

---

## 1. Required Environment Variables

Configure the following variables via **Google Cloud Secret Manager** in production or a local `.env` file in development (never commit `.env` to version control):

| Variable | Required | Description | Example |
| :--- | :--- | :--- | :--- |
| `ENVIRONMENT` | Yes | Runtime mode (`development`, `staging`, `production`) | `production` |
| `DATABASE_URL` | Yes | SQLAlchemy PostgreSQL connection URI | `postgresql+psycopg2://rawih_app:<PASS>@/rawihgrading?host=/cloudsql/<PROJECT>:<REGION>:<INSTANCE>` |
| `SECRET_KEY` | Yes | High-entropy 32+ byte secret for session & BYOK key encryption | `openssl rand -hex 32` |
| `GCP_PROJECT_ID` | Prod | Google Cloud Project ID | `rawihgrading-prod` |
| `GCS_BUCKET_NAME` | Prod | Cloud Storage bucket for classical Arabic PDF volumes | `rawihgrading-books-prod` |
| `RAWIH_USE_GCS` | Optional | Set to `true` to force GCS SDK storage (`false` uses local filesystem in dev) | `true` |
| `PORT` | Optional | HTTP listen port (injected automatically by Cloud Run) | `8080` |

> **Gemini BYOK Security Note:** Do **not** configure a shared Gemini API key on the server. Each researcher connects their own personal Gemini API key at runtime via `/api/v1/gemini/connect`, which is encrypted in memory per authenticated user session and transmitted exclusively in the `x-goog-api-key` header.

---

## 2. Cost Disclosure & Free Local Development Alternative

### Paid Cloud Services Warning
1. **Google Cloud SQL for PostgreSQL**:
   - **Estimated Cost**: ~$9–$15/month for a shared-core `db-f1-micro` instance, or ~$45–$65/month for a dedicated `db-custom-1-3840` instance with automated backups.
   - **Development Alternative**: Use the included `docker-compose.yml` (`postgres:16-alpine` container) at **$0 cost** on your development workstation.
2. **Google Cloud Run**:
   - **Estimated Cost**: Scales to zero (`--min-instances=0`) within the generous Google Cloud Run free tier (first 2 million requests/month free); billed per vCPU-second and GB-second only while actively handling requests.
3. **Google Cloud Storage**:
   - **Estimated Cost**: ~$0.020 per GB/month for Standard storage (first 5 GB/month free in eligible regions).
   - **Development Alternative**: When `RAWIH_USE_GCS=false` (default in local development), `StorageService` automatically stores uploaded PDFs in `/tmp/rawih_local_storage` at **$0 cost**.

---

## 3. Local Development Setup (`docker-compose`)

```bash
# 1. Create a local .env file with strong development credentials
cat <<EOF > .env
ENVIRONMENT=development
POSTGRES_USER=rawih_user
POSTGRES_PASSWORD=$(openssl rand -hex 16)
POSTGRES_DB=rawihgrading_db
SECRET_KEY=$(openssl rand -hex 32)
RAWIH_USE_GCS=false
EOF

# 2. Start PostgreSQL 16 and the FastAPI backend
docker compose up --build -d

# 3. Apply Alembic database migrations
docker compose exec backend alembic upgrade head

# 4. Verify health and readiness
curl http://localhost:8000/health
curl http://localhost:8000/ready
```

---

## 4. Database Migrations (Alembic)

The schema includes two sequential revisions in `backend/alembic/versions/`:
- `001_initial_schema.py`: Core tables (`users`, `books`, `book_volumes`, `book_pages`, `narrators`, `narrator_aliases`, `narrator_relationships`, `scholarly_statements`, `citations`, `index_jobs`, `bookmarks`, `search_history`, `api_usage`).
- `002_production_schema_repair.py`: Adds `books.editor`, `books.publication_year`, `books.copyright_info`, creates the `scholars` table, and links `scholarly_statements.scholar_id`.

To apply migrations against any PostgreSQL instance:
```bash
export DATABASE_URL="postgresql+psycopg2://USER:PASS@HOST:5432/rawihgrading_db"
alembic upgrade head
```

---

## 5. Google Cloud Production Provisioning

### A. Least-Privilege Service Account & IAM
```bash
export PROJECT_ID="your-gcp-project-id"
export REGION="asia-east1"
export SA_NAME="rawihgrading-api-sa"

gcloud iam service-accounts create $SA_NAME \
  --display-name="RawihGrading Cloud Run Service Account" \
  --project=$PROJECT_ID

# Grant least-privilege roles only (never grant roles/owner or roles/editor)
gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/cloudsql.client"

gcloud projects add-iam-policy-binding $PROJECT_ID \
  --member="serviceAccount:${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/secretmanager.secretAccessor"
```

### B. Cloud Storage Bucket for Classical PDF Volumes
```bash
export BUCKET_NAME="${PROJECT_ID}-rawih-books"

gcloud storage buckets create gs://${BUCKET_NAME} \
  --project=${PROJECT_ID} \
  --location=${REGION} \
  --uniform-bucket-level-access \
  --public-access-prevention

gcloud storage buckets add-iam-policy-binding gs://${BUCKET_NAME} \
  --member="serviceAccount:${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com" \
  --role="roles/storage.objectAdmin"
```

### C. Secret Manager Configuration
```bash
openssl rand -hex 32 | gcloud secrets create rawih-secret-key --data-file=- --project=$PROJECT_ID
printf "postgresql+psycopg2://..." | gcloud secrets create rawih-database-url --data-file=- --project=$PROJECT_ID
```

### D. Build & Deploy to Google Cloud Run
```bash
gcloud builds submit --tag gcr.io/${PROJECT_ID}/rawihgrading-api:v1 .

gcloud run deploy rawihgrading-api \
  --image gcr.io/${PROJECT_ID}/rawihgrading-api:v1 \
  --region ${REGION} \
  --platform managed \
  --service-account "${SA_NAME}@${PROJECT_ID}.iam.gserviceaccount.com" \
  --set-env-vars "ENVIRONMENT=production,GCP_PROJECT_ID=${PROJECT_ID},GCS_BUCKET_NAME=${BUCKET_NAME},RAWIH_USE_GCS=true" \
  --set-secrets "DATABASE_URL=rawih-database-url:latest,SECRET_KEY=rawih-secret-key:latest" \
  --min-instances 0 \
  --max-instances 5 \
  --memory 1Gi \
  --cpu 1 \
  --allow-unauthenticated
```

---

## 6. Android Application Build & Release Configuration

- **Production Base URL**: `ApiClient.PRODUCTION_BASE_URL` defaults to `https://api.rawihgrading.org/` and enforces HTTPS while rejecting `localhost` and `10.0.2.2` in release builds. Users can also configure their deployed Cloud Run HTTPS URL (`https://rawihgrading-api-<hash>.a.run.app/`) at runtime via the **Settings -> Backend Server Configuration** screen.
- **Local Build Commands**:
  - Debug APK: `gradle assembleDebug` -> `app/build/outputs/apk/debug/app-debug.apk`
  - Release APK: `gradle assembleRelease` -> `app/build/outputs/apk/release/app-release.apk`
- **GitHub Actions Automated Release**:
  - Pushing a version tag (`git tag v1.0.0 && git push origin v1.0.0`) or triggering the **Build and Release Android APK** workflow in `.github/workflows/build-and-release-apk.yml` automatically compiles, signs, and publishes both Debug and Release APKs to GitHub Releases.
