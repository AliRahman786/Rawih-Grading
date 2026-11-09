# RawihGrading: Technical Architecture & Dependency Plan

RawihGrading is a professional Islamic Hadith narrator research and *Jarh wa Ta'dil* (narrator criticism and praise) platform. It provides scholars and researchers with reliable, evidence-backed access to classical Islamic biographical dictionaries and narrator gradings, ensuring all scholarly evidence is strictly derived from uploaded authentic books without invented references.

---

## 1. System Architecture Overview

```
┌────────────────────────────────────────────────────────┐
│               Android Native Client                    │
│   (Kotlin, Jetpack Compose, Material 3, Retrofit)     │
└───────────────┬────────────────────────┬───────────────┘
                │                        │
         [Search & Research]     [Admin Book Upload]
                │                        │
                ▼                        ▼
┌────────────────────────────────────────────────────────┐
│               Python FastAPI Backend                   │
│  - REST API Endpoints                                  │
│  - PyMuPDF PDF Text Extractor & Validator              │
│  - Hadith Narrator & Jarh wa Ta'dil Indexer            │
│  - Optional Gemini AI Translation & Explanation Service │
└───────────────┬────────────────────────┬───────────────┘
                │                        │
                ▼                        ▼
┌───────────────────────────┐  ┌─────────────────────────┐
│       PostgreSQL          │  │  Google Cloud Storage   │
│  - Narrators & Gradings   │  │  - Arabic PDF Library   │
│  - Book Index & Metadata  │  │  - Volume & Page Map    │
└───────────────────────────┘  └─────────────────────────┘
```

---

## 2. Core Components & Responsibilities

### A. Android Client (Frontend)
- **Language & UI**: Kotlin with Jetpack Compose following Material Design 3 guidelines.
- **Architecture**: MVVM with Kotlin Coroutines and Flows for reactive data loading.
- **Key Screens**:
  1. **Library & Book Browser**: Browse central shared Islamic book library (read-only for ordinary users).
  2. **Narrator Search & Research**: Fast search across classical biographical dictionaries (e.g., *Tahdhib al-Tahdhib*, *Mizan al-I'tidal*, *Lisan al-Mizan*).
  3. **Evidence Viewer**: Displays exact volume and page citations with verbatim Arabic text extracted from uploaded books.
  4. **Admin Dashboard**: Secure book upload interface (restricted to authorized admin accounts).
  5. **AI Assistant Panel (Optional)**: Optional Gemini-powered translations and summaries of scholarly evaluations, strictly grounded in retrieved book text.

### B. Python FastAPI Backend
- **Framework**: FastAPI (high-performance asynchronous Python API framework).
- **Core Modules**:
  1. **PDF Ingestion Pipeline**: Uses **PyMuPDF** (`fitz`) to extract text page-by-page from uploaded Arabic PDFs.
     - *Validation*: Rejects image-only (scanned raster) PDFs by checking text layer density.
     - *Metadata Extraction*: Preserves volume number, chapter, and page number for every extracted segment.
  2. **Search & Indexing Engine**: Full-text PostgreSQL search on narrator names, biographical tags, and *Jarh wa Ta'dil* terms.
  3. **Authentication & RBAC**: Role-based access control distinguishing between Read-Only Users and Admin Uploaders.
  4. **Gemini AI Integration (Optional)**: Optional calls to Gemini API for summarizing complex biographical notes or translating scholarly commentary, with strict prompt constraints prohibiting hallucinated references.

### C. Database & Storage (Google Cloud & PostgreSQL)
- **Primary Database**: **PostgreSQL** hosted on Google Cloud SQL (or managed PostgreSQL). Stores structured narrator records, book bibliographic data, page text indices, and user roles.
- **PDF Storage**: **Google Cloud Storage (GCS)** bucket storing raw uploaded Arabic PDFs securely.

---

## 3. Technology Stack & Dependencies

### Android Dependencies (`build.gradle.kts`)
- **UI**: Jetpack Compose (BOM), Material 3, Compose Navigation, Lifecycle Runtime Compose.
- **Networking**: Retrofit & OkHttp (Moshi converter for JSON serialization).
- **Image Loading**: Coil.
- **Coroutines**: `kotlinx-coroutines-android`.

### Backend Dependencies (`requirements.txt`)
- `fastapi` & `uvicorn[standard]` (API server)
- `pymupdf` (PDF text extraction and page preservation)
- `sqlalchemy` & `psycopg2-binary` (PostgreSQL ORM)
- `pydantic` & `pydantic-settings` (Data validation)
- `google-cloud-storage` (GCS PDF storage)
- `google-genai` (Optional Gemini API integration)

---

## 4. Key Design Decisions & Guiding Principles

1. **Strict Evidence Integrity**: Original scholarly evidence must always come from uploaded books. No invented references or hallucinated narrator gradings.
2. **Text-Based PDF Validation**: PyMuPDF inspection ensures only selectable Arabic text PDFs are ingested, maintaining citation accuracy.
3. **Decoupled Architecture**: Clean separation between the Native Android client and the Python FastAPI backend allows independent scaling and robust API maintenance.
4. **Optional AI**: Gemini API is strictly auxiliary for translation and explanation; core search and scholarly research function fully without requiring an AI key.
