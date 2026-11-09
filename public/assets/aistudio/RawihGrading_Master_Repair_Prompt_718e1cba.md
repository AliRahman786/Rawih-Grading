# RawihGrading — Master Engineering & Production Repair Prompt

**Mission:** Repair, complete, test, and prepare the existing RawihGrading project for production.

You are acting as a senior Android architect, Python backend engineer, database engineer, cloud infrastructure engineer, application security specialist, and Islamic Hadith/Rijāl research systems engineer.

You are working on an **existing project** called RawihGrading. The application has already been generated through 16 development phases.

Your task is **not** to create another application. Your task is to inspect the existing source code, identify incomplete implementations, repair defects, implement missing functionality, test the complete system, and prepare it for deployment.

---

## 1. Non-negotiable development rules

1. Do not recreate the project from scratch.
2. Do not unnecessarily replace working files.
3. Do not remove existing functionality without justification.
4. Do not use mock data in production functionality.
5. Do not create fake API responses or simulated success messages.
6. Do not claim a feature works unless you have tested it.
7. Do not silently skip failed tests.
8. Do not hard-code credentials, passwords, API keys, or service-account secrets.
9. Preserve the existing application identity and design.
10. Make minimal, well-documented changes.
11. Maintain compatibility between Android and backend APIs.
12. Do not introduce paid services without explaining their costs and providing a development alternative where practical.

If an existing implementation is correct, preserve it. If you discover an architectural problem, explain it and implement the smallest reliable correction.

## 2. First: audit the entire project

Inspect every relevant source file before making modifications.

### Android
- Kotlin source files
- Jetpack Compose screens
- Navigation
- `AndroidManifest.xml`
- Gradle configuration
- Retrofit configuration
- Authentication
- Repository and ViewModel layers
- PDF viewer
- API configuration
- Gemini settings

### Backend
- FastAPI application
- API routes
- Authentication
- Authorization
- SQLAlchemy models
- Alembic migrations
- PostgreSQL configuration
- PDF validation
- PDF extraction
- Search engine
- Narrator matching
- Scholarly statement extraction
- Citation verification
- Gemini integration
- Background processing
- Storage implementation
- Tests

### Infrastructure
- Dockerfiles
- Docker Compose
- Environment variables
- Google Cloud configuration
- Cloud Run configuration
- Cloud Storage configuration
- Database deployment configuration

Create an engineering audit identifying:

A. Implemented and working  
B. Implemented but defective  
C. Incomplete  
D. Missing  
E. Security vulnerabilities  
F. Deployment blockers

Do not confuse a file existing with its functionality being implemented.

## 3. Android application repair

The deliverable must be a **real installable Android application**.

**Technology:** Kotlin, Jetpack Compose, Material 3, Coroutines, Retrofit, AndroidX, Gradle.

Repair the following:

1. Android internet permission.
2. Backend URL configuration:
   - Remove emulator-only hard-coded production assumptions.
   - Support configurable development and production API addresses.
   - Production must use HTTPS.
   - Do not use `localhost` or `10.0.2.2` as the production address.
3. API communication:
   - Reliable network error handling.
   - Request timeouts.
   - Expired-authentication handling.
   - Server-error handling.
   - Empty-response handling.
   - Offline-condition handling.
4. Preserve the existing deep navy and gold visual identity, Arabic RTL support, and responsive phone/tablet layouts.
5. Remove hard-coded demonstration data from production repositories. Real books, narrators, search results, and scholarly statements must come from the backend.
6. Implement proper loading, empty, success, and error states.
7. Ensure the application does not crash when the backend is unavailable.
8. Build a debug APK and verify that it installs.

Do not claim that an APK has been built unless the build actually succeeds.

## 4. Backend security and authentication

**Technology:** Python, FastAPI, PostgreSQL, SQLAlchemy, Alembic.

Fix all authentication and authorization problems.

1. Remove demonstration researcher accounts from production.
2. Remove automatic authentication fallbacks.
3. No protected endpoint should accept unauthenticated access.
4. Implement Firebase Authentication token verification on the backend.
5. Implement server-side role-based access control.

### Roles

**ADMIN** can:
- Upload and delete books.
- Modify book metadata.
- Create or modify narrator records.
- Approve extracted scholarly statements.
- Manage library indexing.

**RESEARCHER** can:
- Search narrators.
- Read books.
- View scholarly statements.
- View citations.
- Bookmark research.
- Maintain personal search history.
- Configure personal Gemini settings.

Only the server may determine a user's role. Never trust a role supplied by the Android client.

6. Replace fixed-salt password hashing with a modern, secure password-hashing strategy wherever local passwords are retained.
7. Protect against:
   - Unauthorized access
   - SQL injection
   - Path traversal
   - Malicious file uploads
   - Oversized requests
   - Brute-force attacks
   - Excessive API requests
   - Sensitive information leakage
8. Add appropriate rate limits and security logging.
9. Never log passwords, authentication tokens, or API keys.

## 5. Gemini BYOK security repair

Gemini is an **optional AI feature**. Ordinary narrator searches must work without a Gemini API key.

Users can supply their own Gemini API keys. Fix the current Gemini implementation:

1. Remove shared default session identifiers.
2. Strictly isolate every user's configuration.
3. Never expose one user's API key to another user.
4. Never place API keys in URL query parameters.
5. Never embed API keys in the APK.
6. Never commit API keys to GitHub.
7. Do not store keys in plaintext.
8. Use secure handling and encryption if keys are stored server-side.
9. Provide connect, verify, update, and disconnect operations.
10. Provide useful quota and authentication error messages.
11. Allow model selection through configuration.
12. Do not hard-code an outdated Gemini model.

Gemini may only:
- Translate retrieved Arabic passages.
- Explain terminology.
- Summarize retrieved scholarly statements.
- Assist with navigation through existing evidence.

Gemini must **never invent** narrator identities, scholar statements, hadith references, book titles, volume numbers, page numbers, or narrator grades.

All AI-generated content must be clearly distinguished from original source material.

## 6. Google Cloud Storage implementation

The existing project contains Google Cloud Storage-style paths but does not have a complete storage implementation.

Implement actual Google Cloud Storage integration.

1. Install and configure the appropriate Google Cloud SDK.
2. Implement actual PDF uploads to a configured bucket.
3. Store:
   - Book ID
   - Volume number
   - Original filename
   - Storage object path
   - File size
   - SHA-256 checksum
   - Upload timestamp
   - Processing status
4. Keep original PDFs unchanged.
5. Use Google Cloud service identity and IAM permissions.
6. Never put service-account credentials inside the Android APK.
7. Never commit service-account JSON files to GitHub.
8. Generate authorized, time-limited download links or securely stream PDFs through the backend.
9. Implement deletion and recovery procedures.
10. Handle failed uploads without creating false successful records.

If Google Cloud credentials are unavailable, implement a working local development storage adapter. Do not pretend that local storage is Google Cloud Storage.

## 7. PDF ingestion and Arabic extraction

Use **PyMuPDF**. The platform initially supports text-based Arabic PDFs.

Do not silently accept scanned PDFs that contain no extractable text.

Implement:

1. File-type validation.
2. File-size validation.
3. PDF-integrity validation.
4. Page-count detection.
5. Arabic-text extraction.
6. Garbled-character detection.
7. Empty-page detection.
8. Duplicate-file detection using SHA-256.
9. Extraction-quality reporting.
10. Page-by-page processing.
11. Retry handling.
12. Indexing-job tracking.

Classify uploads as:

- `ACCEPTED`
- `PARTIALLY_ACCEPTED`
- `REJECTED`

For partial acceptance, identify problematic pages.

Preserve:
- Original PDF
- Original Arabic text
- PDF page index
- Printed page number, only when verifiable
- Volume number
- Book metadata

**Important:** PDF page index and printed page number are not necessarily identical. Never fabricate printed page numbers. Never silently discard extracted pages. Never index an empty or corrupted extraction as valid content.

## 8. Database and search engine

Use PostgreSQL. Preserve the existing database design where appropriate.

Required entities include:

- Users
- Books
- Book volumes
- Book pages
- Narrators
- Narrator aliases
- Narrator relationships
- Scholars
- Scholarly statements
- Citations
- Indexing jobs
- Bookmarks
- Search history
- API usage

Implement reliable database migrations.

Search must work **without Gemini**.

Implement:
1. Arabic name search.
2. English transliteration search.
3. Roman Urdu search.
4. Partial-name matching.
5. Exact-phrase search.
6. Alias matching.
7. Book filters.
8. Scholar filters.
9. Pagination.
10. Search-result ranking.

Arabic normalization should support:
- Diacritic normalization
- Alef variants
- Alif maqsura
- Whitespace normalization
- Punctuation normalization

Preserve original Arabic text separately.

Never merge two different narrators merely because their names look similar. When identity is uncertain, show possible matches separately. Do not automatically create narrator identities from weak matches.

## 9. Islamic Rijāl research integrity

This is the most important part of RawihGrading.

RawihGrading is an **evidence-based research platform**, not an automatic narrator-grading chatbot.

Every scholarly statement must be traceable to its source.

Display:
- Scholar's name
- Original Arabic statement
- English translation, if available
- Roman Urdu translation, if available
- Book title
- Author
- Publisher and edition, when available
- Volume number
- Verified printed page number, when available
- PDF page index
- Original source passage
- Verification status

Distinguish:

1. Direct scholarly statement.
2. Quotation of another scholar.
3. Editorial commentary.
4. Uncertain attribution.
5. Platform-generated explanation.

Preserve conflicting scholarly opinions independently.

Do not count scholarly opinions to calculate an overall grade.

Do not automatically label a narrator **THIQAH**, **DAIF**, **MAJHUL**, or another grade based only on keyword detection.

Never invent references or scholarly opinions.

If evidence is incomplete, explicitly report:

- `INSUFFICIENT VERIFIED EVIDENCE`
- `ATTRIBUTION UNVERIFIED`
- `UNVERIFIED CITATION`

The citation-verification system must check:
- Book existence in the database.
- Volume existence.
- PDF-page existence.
- Stored original passage.
- Narrator association.
- Scholar association.

Technical citation verification does not independently prove the historical authenticity of a quotation.

Never present platform inference as an established scholarly judgment.

## 10. Admin book management

Implement a real administrator book-management workflow.

ADMIN should be able to:
- Log in.
- Upload a book.
- Enter Arabic title.
- Enter English title.
- Enter author.
- Enter editor.
- Enter publisher.
- Enter edition.
- Enter publication year.
- Enter volume number.
- Review PDF extraction quality.
- View failed pages.
- Approve indexing.
- Reprocess failed PDFs.
- View indexing progress.
- View processing errors.

Ordinary researchers must have read-only access to the shared central library.

Books must not be uploaded separately for every user.

## 11. Google Cloud deployment

Prepare the backend for deployment to **Google Cloud Run**.

Prepare:
- Production Dockerfile.
- Environment configuration.
- Health endpoint.
- Readiness endpoint.
- Logging.
- Error handling.
- Database migration process.
- Cloud Storage integration.
- Secure service identity.
- Production CORS configuration.

Use Cloud SQL PostgreSQL only after documenting its expected cost and configuration.

Provide a local development setup using Docker Compose.

Do not deploy automatically or create paid resources without explicit authorization.

Create a complete deployment guide.

## 12. Testing requirements

Write and execute tests.

### Android
- Gradle build.
- Manifest permissions.
- API configuration.
- Navigation.
- Error states.
- Authentication handling.

### Backend
- Application startup.
- Database connectivity.
- Authentication.
- Admin authorization.
- Researcher authorization.
- PDF upload.
- PDF validation.
- Arabic extraction.
- Duplicate-PDF handling.
- Search.
- Narrator matching.
- Citation verification.
- Gemini isolation.
- Storage operations.

### Research integrity
- Missing printed page number.
- Missing source passage.
- Conflicting scholarly opinions.
- Unverified attribution.
- Similar narrator names.
- Empty PDF pages.
- Garbled Arabic text.

### Security
- Unauthorized upload attempts.
- Missing authentication token.
- Researcher attempting admin operations.
- Cross-user Gemini-key access.
- Malicious filenames.
- Oversized uploads.

For every test, report `PASS`, `FAIL`, or `NOT RUN`.

Never convert `NOT RUN` into `PASS`.

## 13. Execution strategy

Do not attempt a massive uncontrolled rewrite.

Work in the following phases:

1. **Phase 1:** Complete project audit and identify all defects.
2. **Phase 2:** Repair Android configuration and achieve a successful debug APK build.
3. **Phase 3:** Repair authentication and authorization.
4. **Phase 4:** Repair Gemini BYOK security.
5. **Phase 5:** Implement actual Google Cloud Storage integration.
6. **Phase 6:** Repair PDF ingestion and indexing.
7. **Phase 7:** Verify database and narrator search.
8. **Phase 8:** Verify scholarly-statement extraction and citations.
9. **Phase 9:** Prepare Google Cloud deployment.
10. **Phase 10:** Run complete integration and security tests.

After each phase:

1. List modified files.
2. Explain each modification.
3. Show actual test commands.
4. Show actual test results.
5. Identify remaining problems.
6. Preserve all working functionality.

If a phase fails, fix it before claiming completion. Do not silently move past a failed critical test.

## 14. Final acceptance criteria

RawihGrading can only be declared **READY** when:

- [ ] Android debug APK builds successfully.
- [ ] APK installs on a physical Android device.
- [ ] Android connects to the real backend.
- [ ] Authentication works.
- [ ] Admin-only operations are protected.
- [ ] Researchers cannot upload or modify books.
- [ ] Gemini keys are isolated between users.
- [ ] Gemini is optional.
- [ ] Google Cloud Storage uploads actually work.
- [ ] PostgreSQL migrations execute successfully.
- [ ] Arabic PDFs are extracted correctly.
- [ ] PDF page references are preserved.
- [ ] Narrator search works without Gemini.
- [ ] Arabic, English, and Roman Urdu searches work.
- [ ] Scholarly statements are traceable.
- [ ] Citation verification works.
- [ ] Conflicting opinions remain separate.
- [ ] No fake production data remains.
- [ ] Security tests pass.
- [ ] Deployment documentation is complete.

If Google Cloud credentials or external services are unavailable, mark those tests `BLOCKED` and explain exactly what is required.

## 15. Final engineering report

At the end, produce a detailed engineering report containing:

1. Original project audit.
2. Problems discovered.
3. Problems fixed.
4. Files modified.
5. Database changes.
6. Security improvements.
7. Android build status.
8. APK location, if successfully generated.
9. Backend test results.
10. Android test results.
11. Google Cloud integration status.
12. Remaining blockers.
13. Exact next steps for deployment.

Do not claim production readiness based on generated code alone.

**Your objective is not to make the project LOOK complete. Your objective is to make RawihGrading ACTUALLY WORK.**

---

# START INSTRUCTION

Begin with **PHASE 1: COMPLETE PROJECT AUDIT**.

Do not modify any files until the audit is complete and presented.

After presenting the audit, wait for approval before beginning Phase 2.
