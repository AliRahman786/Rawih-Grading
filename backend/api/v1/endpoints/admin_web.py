from backend.api.fastapi_compat import APIRouter

try:
    from fastapi.responses import HTMLResponse
except ImportError:
    class HTMLResponse:  # type: ignore
        def __init__(self, content: str = "", status_code: int = 200, **kwargs):
            self.content = content
            self.status_code = status_code

router = APIRouter()

_ADMIN_PORTAL_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>RawihGrading Admin Upload Portal</title>
  <style>
    :root {
      --bg: #0f1419;
      --surface: #182028;
      --surface-alt: #1f2933;
      --border: #2e3b47;
      --gold: #d4af37;
      --gold-soft: rgba(212, 175, 55, 0.16);
      --emerald: #2ea043;
      --crimson: #f85149;
      --sky: #58a6ff;
      --text: #eef2f6;
      --muted: #9aa7b4;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      padding: 24px 16px 48px;
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: var(--bg);
      color: var(--text);
      line-height: 1.5;
    }
    .container {
      max-width: 860px;
      margin: 0 auto;
      display: grid;
      gap: 18px;
    }
    .header {
      display: flex;
      flex-wrap: wrap;
      justify-content: space-between;
      align-items: center;
      gap: 12px;
      padding: 18px 20px;
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
    }
    .header h1 {
      margin: 0;
      font-size: 1.25rem;
      color: var(--gold);
    }
    .header p {
      margin: 2px 0 0;
      font-size: 0.85rem;
      color: var(--muted);
    }
    .badge {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 6px 12px;
      border-radius: 999px;
      font-size: 0.8rem;
      font-weight: 600;
      border: 1px solid var(--border);
      background: var(--surface-alt);
      color: var(--muted);
    }
    .badge.ok {
      border-color: rgba(46, 160, 67, 0.5);
      background: rgba(46, 160, 67, 0.15);
      color: #6ee787;
    }
    .badge.err {
      border-color: rgba(248, 81, 73, 0.5);
      background: rgba(248, 81, 73, 0.15);
      color: #ff9492;
    }
    .badge.info {
      border-color: rgba(88, 166, 255, 0.5);
      background: rgba(88, 166, 255, 0.15);
      color: #93c5fd;
    }
    .card {
      background: var(--surface);
      border: 1px solid var(--border);
      border-radius: 14px;
      padding: 20px;
    }
    .card h2 {
      margin: 0 0 14px;
      font-size: 1.05rem;
      color: var(--gold);
    }
    .grid-2 {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
      gap: 12px;
    }
    label {
      display: block;
      font-size: 0.82rem;
      font-weight: 600;
      color: var(--muted);
      margin-bottom: 4px;
    }
    input[type="text"],
    input[type="email"],
    input[type="password"],
    input[type="number"],
    input[type="file"] {
      width: 100%;
      padding: 10px 12px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--surface-alt);
      color: var(--text);
      font-size: 0.95rem;
    }
    input:disabled {
      opacity: 0.45;
      cursor: not-allowed;
    }
    input:focus {
      outline: 2px solid var(--gold);
      border-color: var(--gold);
    }
    input[dir="rtl"] {
      text-align: right;
      font-family: "Amiri", "Traditional Arabic", "Segoe UI", serif;
      font-size: 1.05rem;
    }
    .toggle-box {
      display: flex;
      align-items: flex-start;
      gap: 10px;
      padding: 12px 14px;
      margin-bottom: 14px;
      border-radius: 10px;
      background: rgba(212, 175, 55, 0.08);
      border: 1px solid rgba(212, 175, 55, 0.35);
      cursor: pointer;
    }
    .toggle-box input[type="checkbox"] {
      width: 18px;
      height: 18px;
      margin-top: 2px;
      accent-color: var(--gold);
      cursor: pointer;
    }
    .toggle-title {
      font-weight: 700;
      color: var(--gold);
      font-size: 0.92rem;
    }
    .toggle-desc {
      font-size: 0.8rem;
      color: var(--muted);
      margin-top: 2px;
    }
    .tabs {
      display: flex;
      gap: 8px;
      margin-bottom: 16px;
      border-bottom: 1px solid var(--border);
      padding-bottom: 12px;
    }
    .tab-btn {
      flex: 1;
      padding: 10px 14px;
      border-radius: 10px;
      border: 1px solid var(--border);
      background: var(--surface-alt);
      color: var(--muted);
      font-weight: 600;
      cursor: pointer;
      transition: 0.15s ease;
    }
    .tab-btn.active {
      background: var(--gold-soft);
      border-color: var(--gold);
      color: var(--gold);
    }
    .btn {
      padding: 10px 16px;
      border-radius: 8px;
      border: none;
      font-weight: 700;
      font-size: 0.92rem;
      cursor: pointer;
    }
    .btn-primary {
      background: var(--gold);
      color: #111;
    }
    .btn-secondary {
      background: var(--surface-alt);
      color: var(--text);
      border: 1px solid var(--border);
    }
    .btn:disabled {
      opacity: 0.5;
      cursor: not-allowed;
    }
    .row-actions {
      display: flex;
      flex-wrap: wrap;
      align-items: center;
      justify-content: space-between;
      gap: 10px;
      margin-top: 14px;
    }
    .progress-wrap {
      margin-top: 14px;
      padding: 14px;
      border-radius: 10px;
      background: var(--surface-alt);
      border: 1px solid var(--border);
      display: none;
    }
    progress {
      width: 100%;
      height: 12px;
      accent-color: var(--gold);
    }
    .job-stats {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
      gap: 10px;
      margin-top: 12px;
    }
    .stat-tile {
      padding: 10px 12px;
      border-radius: 8px;
      background: var(--surface);
      border: 1px solid var(--border);
    }
    .stat-label {
      font-size: 0.74rem;
      color: var(--muted);
      text-transform: uppercase;
      letter-spacing: 0.04em;
    }
    .stat-value {
      font-size: 1.15rem;
      font-weight: 700;
      color: var(--text);
      margin-top: 2px;
    }
    .error-banner {
      margin-top: 10px;
      padding: 10px 12px;
      border-radius: 8px;
      border: 1px solid rgba(248, 81, 73, 0.5);
      background: rgba(248, 81, 73, 0.14);
      color: #ff9492;
      font-size: 0.85rem;
      white-space: pre-wrap;
      word-break: break-word;
      display: none;
    }
    .hint {
      font-size: 0.82rem;
      color: var(--muted);
      margin-bottom: 12px;
      padding: 10px 12px;
      background: var(--surface-alt);
      border-left: 3px solid var(--gold);
      border-radius: 6px;
    }
    pre {
      margin: 0;
      padding: 12px;
      border-radius: 8px;
      background: #0b0f14;
      border: 1px solid var(--border);
      color: #c9d1d9;
      font-size: 0.82rem;
      overflow-x: auto;
      white-space: pre-wrap;
      word-break: break-word;
    }
    .hidden { display: none !important; }
  </style>
</head>
<body>
  <div class="container">
    <div class="header">
      <div>
        <h1>RawihGrading Curator Portal</h1>
        <p>Non-Blocking Combined Multi-Volume EPUB Streaming &amp; Optional Digital Library PDF Upload</p>
      </div>
      <div id="storageBadge" class="badge">Storage: Checking after sign-in</div>
    </div>

    <!-- Admin Sign-In Card -->
    <div class="card" id="authCard">
      <h2>1. Administrator Sign-In</h2>
      <form id="loginForm">
        <div class="grid-2">
          <div>
            <label for="adminEmail">Admin Email</label>
            <input id="adminEmail" type="email" required placeholder="admin@rawihgrading.org" />
          </div>
          <div>
            <label for="adminPassword">Password</label>
            <input id="adminPassword" type="password" required placeholder="Enter password" />
          </div>
        </div>
        <div class="row-actions">
          <span id="authStatus" class="badge">Not signed in</span>
          <div>
            <button type="button" id="logoutBtn" class="btn btn-secondary hidden">Sign Out</button>
            <button type="submit" id="loginBtn" class="btn btn-primary">Sign In as Admin</button>
          </div>
        </div>
      </form>
    </div>

    <!-- Upload Card -->
    <div class="card" id="uploadCard">
      <h2>2. Upload Book Volume(s)</h2>
      <div class="tabs">
        <button type="button" class="tab-btn active" id="tabEpub">Search Index EPUB (.epub)</button>
        <button type="button" class="tab-btn" id="tabPdf">Customer Library PDF (.pdf)</button>
      </div>

      <div id="modeHint" class="hint">
        <strong>Search Index EPUB:</strong> Streams Arabic EPUB chapters in the background (zero timeouts, low RAM). PDF upload is optional and can be attached now or later.
      </div>

      <form id="uploadForm">
        <!-- Combined Multi-Volume Toggle (EPUB Section Only) -->
        <label class="toggle-box" id="multiVolumeBox" for="isMultiVolume">
          <input id="isMultiVolume" name="is_multi_volume" type="checkbox" />
          <div>
            <div class="toggle-title">Combined Multi-Volume EPUB (Auto-detect all volumes)</div>
            <div class="toggle-desc">
              Enable for combined Turath.io / Shamela multi-volume editions (e.g., 35-volume <em>Mizan al-I'tidal</em>). Automatically detects volume &amp; page markers and upserts each volume in Neon PostgreSQL.
            </div>
          </div>
        </label>

        <div class="grid-2">
          <div>
            <label for="bookId">Book ID (optional slug)</label>
            <input id="bookId" name="book_id" type="text" placeholder="mizan-al-itidal" />
          </div>
          <div id="volumeNumberWrap">
            <label for="volumeNumber" id="volumeNumberLabel">Volume Number *</label>
            <input id="volumeNumber" name="volume_number" type="number" min="1" value="1" required />
          </div>
          <div>
            <label for="titleArabic">Arabic Book Title *</label>
            <input id="titleArabic" name="title_arabic" type="text" dir="rtl" lang="ar" required placeholder="ميزان الاعتدال في نقد الرجال" />
          </div>
          <div>
            <label for="titleEnglish">English Book Title *</label>
            <input id="titleEnglish" name="title_english" type="text" required placeholder="Mizan al-I'tidal" />
          </div>
          <div>
            <label for="authorArabic">Author (Arabic) *</label>
            <input id="authorArabic" name="author_arabic" type="text" dir="rtl" lang="ar" required placeholder="شمس الدين الذهبي" />
          </div>
          <div>
            <label for="authorEnglish">Author (English) *</label>
            <input id="authorEnglish" name="author_english" type="text" required placeholder="Al-Dhahabi" />
          </div>
          <div>
            <label for="authorDeathHijri">Author Death Year (Hijri, optional)</label>
            <input id="authorDeathHijri" name="author_death_year_hijri" type="number" placeholder="748" />
          </div>
          <div id="epubFileWrap">
            <label for="epubFile" id="epubFileLabel">EPUB File (.epub) *</label>
            <input id="epubFile" name="file" type="file" accept=".epub,.zip,application/epub+zip" />
          </div>
          <div id="pdfFileWrap" class="hidden">
            <label for="pdfFile" id="pdfFileLabel">PDF File (.pdf) *</label>
            <input id="pdfFile" name="pdf_file" type="file" accept=".pdf,application/pdf" />
          </div>
        </div>

        <!-- Live Upload + Background Job Progress Panel -->
        <div class="progress-wrap" id="progressWrap">
          <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:8px; margin-bottom:8px;">
            <strong id="progressLabel" style="font-size:0.9rem;">Uploading: 0%</strong>
            <span id="jobStatusBadge" class="badge info">Queued</span>
          </div>
          <progress id="uploadProgress" value="0" max="100"></progress>
          <div id="jobMetaLine" style="font-size:0.8rem; color:var(--muted); margin-top:6px;"></div>

          <div class="job-stats" id="jobStatsGrid">
            <div class="stat-tile">
              <div class="stat-label">Detected Volumes</div>
              <div class="stat-value" id="statVolumes">0</div>
            </div>
            <div class="stat-tile">
              <div class="stat-label">Chapters Processed</div>
              <div class="stat-value" id="statChapters">0 / 0</div>
            </div>
            <div class="stat-tile">
              <div class="stat-label">Pages Indexed</div>
              <div class="stat-value" id="statPages">0</div>
            </div>
            <div class="stat-tile">
              <div class="stat-label">Search Entries</div>
              <div class="stat-value" id="statEntries">0</div>
            </div>
          </div>

          <div id="jobErrorBanner" class="error-banner"></div>
        </div>

        <div class="row-actions">
          <button type="button" id="refreshStatusBtn" class="btn btn-secondary">Refresh Storage Status</button>
          <button type="submit" id="uploadBtn" class="btn btn-primary">Upload &amp; Queue Background Indexing</button>
        </div>
      </form>
    </div>

    <!-- Live Indexed Books & Quick Search Verification -->
    <div class="card" id="searchVerifyCard">
      <h2>3. Indexed Books in Neon &amp; Live Search Verification</h2>
      <div class="row-actions" style="margin-top:0; margin-bottom:12px;">
        <span id="indexedBooksSummary" class="badge">Loading indexed books...</span>
        <div style="display:flex; gap:8px; flex-wrap:wrap;">
          <button type="button" id="refreshIndexedBtn" class="btn btn-secondary">Refresh Indexed Books</button>
          <button type="button" id="reindexEpubsBtn" class="btn btn-secondary">Re-index Existing EPUBs</button>
        </div>
      </div>
      <div id="indexedBooksList" class="hint" style="margin-bottom:14px;">No indexed books loaded yet.</div>
      <form id="quickSearchForm" style="display:flex; gap:8px; flex-wrap:wrap;">
        <input id="quickSearchInput" type="text" dir="rtl" lang="ar" placeholder="ابحث عن اسم راوٍ للتحقق الفوري (مثال: مالك بن أنس)..." style="flex:1; min-width:220px;" />
        <button type="submit" id="quickSearchBtn" class="btn btn-primary">Test Search</button>
      </form>
      <div id="quickSearchResults" style="margin-top:12px; display:grid; gap:8px;"></div>
    </div>

    <!-- Response Log -->
    <div class="card">
      <h2>Server Response Log</h2>
      <pre id="responseLog">Ready. Sign in with an Administrator account to inspect storage and upload books.</pre>
    </div>
  </div>

  <script>
    (function () {
      // EPUB non-blocking streaming endpoint (HTTP 202 Accepted + live polling)
      const EPUB_UPLOAD_ENDPOINT = "/api/v1/admin/pdf/epub/upload";
      // Existing Customer Library PDF endpoint (preserved untouched)
      const PDF_LIBRARY_ENDPOINT = "/api/v1/admin/pdf/library";
      // Unified multi-file admin endpoint & live job polling prefix
      const UNIFIED_UPLOAD_ENDPOINT = "/api/v1/admin/upload";
      const JOB_STATUS_ENDPOINT_PREFIX = "/api/v1/admin/jobs/";
      const POLL_INTERVAL_MS = 3000;

      // Hold admin bearer token in memory (never written to localStorage/sessionStorage)
      let adminToken = "";
      let adminEmail = "";
      let activeTab = "epub";
      let pollTimerId = null;

      const storageBadge = document.getElementById("storageBadge");
      const authStatus = document.getElementById("authStatus");
      const loginForm = document.getElementById("loginForm");
      const logoutBtn = document.getElementById("logoutBtn");
      const loginBtn = document.getElementById("loginBtn");
      const tabEpub = document.getElementById("tabEpub");
      const tabPdf = document.getElementById("tabPdf");
      const modeHint = document.getElementById("modeHint");
      const multiVolumeBox = document.getElementById("multiVolumeBox");
      const isMultiVolumeCheckbox = document.getElementById("isMultiVolume");
      const volumeNumberWrap = document.getElementById("volumeNumberWrap");
      const volumeNumberInput = document.getElementById("volumeNumber");
      const epubFileWrap = document.getElementById("epubFileWrap");
      const epubFileInput = document.getElementById("epubFile");
      const pdfFileWrap = document.getElementById("pdfFileWrap");
      const pdfFileLabel = document.getElementById("pdfFileLabel");
      const pdfFileInput = document.getElementById("pdfFile");
      const jobStatsGrid = document.getElementById("jobStatsGrid");
      const uploadBtn = document.getElementById("uploadBtn");
      const uploadForm = document.getElementById("uploadForm");
      const refreshStatusBtn = document.getElementById("refreshStatusBtn");
      const progressWrap = document.getElementById("progressWrap");
      const progressLabel = document.getElementById("progressLabel");
      const jobStatusBadge = document.getElementById("jobStatusBadge");
      const uploadProgress = document.getElementById("uploadProgress");
      const jobMetaLine = document.getElementById("jobMetaLine");
      const statVolumes = document.getElementById("statVolumes");
      const statChapters = document.getElementById("statChapters");
      const statPages = document.getElementById("statPages");
      const statEntries = document.getElementById("statEntries");
      const jobErrorBanner = document.getElementById("jobErrorBanner");
      const responseLog = document.getElementById("responseLog");

      function logResult(title, payload) {
        const text = typeof payload === "string" ? payload : JSON.stringify(payload, null, 2);
        responseLog.textContent = "[" + new Date().toLocaleTimeString() + "] " + title + "\\n" + text;
      }

      function getToken() {
        return adminToken;
      }

      function stopPolling() {
        if (pollTimerId !== null) {
          clearInterval(pollTimerId);
          pollTimerId = null;
        }
      }

      function updateAuthUi() {
        if (adminToken) {
          authStatus.textContent = "Signed in as Admin (" + (adminEmail || "authenticated") + ")";
          authStatus.className = "badge ok";
          logoutBtn.classList.remove("hidden");
        } else {
          authStatus.textContent = "Not signed in";
          authStatus.className = "badge";
          logoutBtn.classList.add("hidden");
        }
      }

      function syncMultiVolumeState() {
        const isMulti = activeTab === "epub" && isMultiVolumeCheckbox.checked;
        if (isMulti) {
          volumeNumberInput.required = false;
          volumeNumberInput.disabled = true;
          volumeNumberWrap.classList.add("hidden");
        } else {
          volumeNumberInput.disabled = false;
          volumeNumberInput.required = true;
          volumeNumberWrap.classList.remove("hidden");
        }
      }

      function setTab(mode) {
        activeTab = mode;
        if (mode === "epub") {
          tabEpub.classList.add("active");
          tabPdf.classList.remove("active");
          modeHint.textContent =
            "Search Index EPUB: Streams Arabic EPUB chapters in the background (zero timeouts, low RAM). Toggle Combined Multi-Volume mode to auto-detect all volumes from a single combined EPUB.";
          multiVolumeBox.classList.remove("hidden");
          epubFileWrap.classList.remove("hidden");
          pdfFileInput.value = "";
          pdfFileWrap.classList.add("hidden");
          uploadBtn.textContent = "Upload & Index EPUB";
        } else {
          tabPdf.classList.add("active");
          tabEpub.classList.remove("active");
          modeHint.textContent =
            "Customer Library PDF: Uploads an original reference PDF exclusively for Customer Digital Reading (zero OCR, never overwrites the EPUB search index).";
          isMultiVolumeCheckbox.checked = false;
          multiVolumeBox.classList.add("hidden");
          epubFileInput.value = "";
          epubFileWrap.classList.add("hidden");
          pdfFileWrap.classList.remove("hidden");
          pdfFileLabel.textContent = "PDF File (.pdf) *";
          uploadBtn.textContent = "Upload PDF to Customer Library";
        }
        syncMultiVolumeState();
      }

      tabEpub.addEventListener("click", () => setTab("epub"));
      tabPdf.addEventListener("click", () => setTab("pdf"));
      isMultiVolumeCheckbox.addEventListener("change", syncMultiVolumeState);

      async function fetchStorageStatus() {
        const token = getToken();
        if (!token) {
          storageBadge.textContent = "Storage: Sign in required";
          storageBadge.className = "badge";
          return;
        }
        storageBadge.textContent = "Storage: Checking...";
        storageBadge.className = "badge";
        try {
          const res = await fetch("/api/v1/admin/pdf/storage-status?perform_roundtrip=false", {
            headers: { "Authorization": "Bearer " + token }
          });
          const data = await res.json();
          const backendName = data.active_backend || data.backend || "connected";
          if (res.ok && data.operational) {
            storageBadge.textContent = "Storage: " + backendName + " (Operational)";
            storageBadge.className = "badge ok";
          } else {
            storageBadge.textContent = "Storage: Unavailable (" + (data.active_backend || data.backend || res.status) + ")";
            storageBadge.className = "badge err";
          }
          logResult("Storage Status (" + res.status + ")", data);
        } catch (err) {
          storageBadge.textContent = "Storage: Check failed";
          storageBadge.className = "badge err";
          logResult("Storage Status Error", String(err));
        }
      }

      loginForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const email = document.getElementById("adminEmail").value.trim();
        const password = document.getElementById("adminPassword").value;
        loginBtn.disabled = true;
        try {
          const res = await fetch("/api/v1/auth/login", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ email, password })
          });
          const data = await res.json();
          if (!res.ok) {
            authStatus.textContent = "Sign-in failed (" + res.status + ")";
            authStatus.className = "badge err";
            logResult("Login Failed", data);
            return;
          }
          if (!data.user || data.user.role !== "admin") {
            adminToken = "";
            adminEmail = "";
            updateAuthUi();
            authStatus.textContent = "Access Denied: Admin role required";
            authStatus.className = "badge err";
            logResult("Role Check Failed", { detail: "User role is '" + (data.user && data.user.role) + "', expected 'admin'." });
            return;
          }
          adminToken = data.access_token;
          adminEmail = data.user.email || email;
          updateAuthUi();
          logResult("Admin Signed In", {
            email: data.user.email,
            role: data.user.role,
            endpoints: {
              epub_async: EPUB_UPLOAD_ENDPOINT,
              pdf_library: PDF_LIBRARY_ENDPOINT,
              unified_async: UNIFIED_UPLOAD_ENDPOINT
            }
          });
          await fetchStorageStatus();
        } catch (err) {
          logResult("Login Error", String(err));
        } finally {
          loginBtn.disabled = false;
        }
      });

      logoutBtn.addEventListener("click", () => {
        stopPolling();
        if (adminToken) {
          fetch("/api/v1/auth/logout", {
            method: "POST",
            headers: { "Authorization": "Bearer " + adminToken }
          }).catch(() => {});
        }
        adminToken = "";
        adminEmail = "";
        updateAuthUi();
        storageBadge.textContent = "Storage: Sign in required";
        storageBadge.className = "badge";
        logResult("Signed Out", "Admin session token cleared.");
      });

      refreshStatusBtn.addEventListener("click", fetchStorageStatus);

      function renderJobProgress(job) {
        const st = String(job.status || "queued").toLowerCase();
        const pct = Number(job.progress_percent || 0);
        uploadProgress.value = Math.max(0, Math.min(100, pct));

        statVolumes.textContent = String(job.volumes_detected ?? 0);
        statChapters.textContent = String(job.chapters_processed ?? 0) + " / " + String(job.total_chapters ?? 0);
        statPages.textContent = String(job.pages_indexed ?? 0);
        statEntries.textContent = String(job.entries_indexed ?? 0);

        const volInfo = Array.isArray(job.detected_volumes) && job.detected_volumes.length > 0
          ? " | Volumes: [" + job.detected_volumes.slice(0, 12).join(", ") + (job.detected_volumes.length > 12 ? ", ..." : "") + "]"
          : "";
        jobMetaLine.textContent =
          "Job ID: " + (job.job_id || job.id || "") +
          " | Book: " + (job.book_id || "") +
          volInfo +
          (job.message ? (" — " + job.message) : "");

        if (st === "completed") {
          jobStatusBadge.textContent = "Completed";
          jobStatusBadge.className = "badge ok";
          progressLabel.textContent = "Indexing Completed (100%)";
          jobErrorBanner.style.display = "none";
        } else if (st === "failed") {
          jobStatusBadge.textContent = "Failed";
          jobStatusBadge.className = "badge err";
          progressLabel.textContent = "Indexing Failed";
          jobErrorBanner.textContent = "Error: " + (job.error_message || job.error_log || "Unknown worker error");
          jobErrorBanner.style.display = "block";
        } else if (st === "processing") {
          jobStatusBadge.textContent = "Processing";
          jobStatusBadge.className = "badge info";
          progressLabel.textContent = "Background Indexing: " + pct + "%";
          jobErrorBanner.style.display = "none";
        } else {
          jobStatusBadge.textContent = "Queued";
          jobStatusBadge.className = "badge info";
          progressLabel.textContent = "Queued in Background Worker...";
          jobErrorBanner.style.display = "none";
        }
      }

      function startJobPolling(jobId) {
        stopPolling();
        const pollOnce = async () => {
          const token = getToken();
          if (!token) {
            stopPolling();
            return;
          }
          try {
            const res = await fetch(JOB_STATUS_ENDPOINT_PREFIX + encodeURIComponent(jobId), {
              headers: { "Authorization": "Bearer " + token }
            });
            const data = await res.json();
            if (!res.ok) {
              throw new Error(data.error?.message || data.detail || ("HTTP " + res.status));
            }
            renderJobProgress(data);
            logResult("Job Poll (" + data.status + ")", data);
            if (data.status === "completed" || data.status === "failed") {
              stopPolling();
              uploadBtn.disabled = false;
              if (data.status === "completed") {
                await fetchIndexedBooks();
              }
            }
          } catch (err) {
            logResult("Job Poll Error", String(err));
          }
        };

        pollOnce();
        pollTimerId = setInterval(pollOnce, POLL_INTERVAL_MS);
      }

      uploadForm.addEventListener("submit", (e) => {
        e.preventDefault();
        const token = getToken();
        if (!token) {
          logResult("Upload Blocked", "Please sign in as an Administrator first.");
          return;
        }

        const fd = new FormData();
        const bookId = document.getElementById("bookId").value.trim();
        const deathYear = document.getElementById("authorDeathHijri").value.trim();
        if (bookId) fd.append("book_id", bookId);
        fd.append("title_arabic", document.getElementById("titleArabic").value.trim());
        fd.append("title_english", document.getElementById("titleEnglish").value.trim());
        fd.append("author_arabic", document.getElementById("authorArabic").value.trim());
        fd.append("author_english", document.getElementById("authorEnglish").value.trim());
        if (deathYear) fd.append("author_death_year_hijri", deathYear);

        if (activeTab === "pdf") {
          // Existing Customer Library PDF flow — preserved untouched
          const pdfFile = pdfFileInput.files && pdfFileInput.files[0] ? pdfFileInput.files[0] : null;
          if (!pdfFile) {
            logResult("Upload Blocked", "Please select a PDF file to upload to the Customer Library.");
            return;
          }
          fd.append("volume_number", volumeNumberInput.value || "1");
          fd.append("file", pdfFile);

          stopPolling();
          uploadBtn.disabled = true;
          progressWrap.style.display = "block";
          jobStatsGrid.classList.add("hidden");
          jobErrorBanner.style.display = "none";
          uploadProgress.value = 0;
          progressLabel.textContent = "Uploading PDF to Customer Library: 0%";
          jobStatusBadge.textContent = "Uploading";
          jobStatusBadge.className = "badge info";
          jobMetaLine.textContent = "Uploading to " + PDF_LIBRARY_ENDPOINT + "...";

          const xhr = new XMLHttpRequest();
          xhr.open("POST", PDF_LIBRARY_ENDPOINT, true);
          xhr.setRequestHeader("Authorization", "Bearer " + token);

          xhr.upload.onprogress = (evt) => {
            if (evt.lengthComputable) {
              const pct = Math.round((evt.loaded / evt.total) * 100);
              uploadProgress.value = pct;
              progressLabel.textContent = pct < 100
                ? ("Uploading PDF to Customer Library: " + pct + "%")
                : "Upload Complete — Saving PDF...";
            }
          };

          xhr.onload = () => {
            uploadBtn.disabled = false;
            let parsed;
            try {
              parsed = JSON.parse(xhr.responseText);
            } catch (_) {
              parsed = { raw: xhr.responseText };
            }
            if (xhr.status >= 200 && xhr.status < 300) {
              uploadProgress.value = 100;
              jobStatusBadge.textContent = "Saved";
              jobStatusBadge.className = "badge ok";
              progressLabel.textContent = "PDF Saved to Customer Library";
              jobMetaLine.textContent = "Stored volume " + String(parsed.volume_number || volumeNumberInput.value || "1") + " for digital reading.";
              logResult("Customer Library PDF Saved (HTTP " + xhr.status + ")", parsed);
            } else {
              jobStatusBadge.textContent = "Error (" + xhr.status + ")";
              jobStatusBadge.className = "badge err";
              progressLabel.textContent = "PDF Upload Failed (HTTP " + xhr.status + ")";
              const errMsg = parsed.error?.message || parsed.detail || JSON.stringify(parsed);
              jobErrorBanner.textContent = "Error: " + errMsg;
              jobErrorBanner.style.display = "block";
              logResult("Customer Library PDF Failed (HTTP " + xhr.status + ")", parsed);
            }
          };

          xhr.onerror = () => {
            uploadBtn.disabled = false;
            jobStatusBadge.textContent = "Network Error";
            jobStatusBadge.className = "badge err";
            progressLabel.textContent = "Network Error";
            jobErrorBanner.textContent = "Connection interrupted while uploading to " + PDF_LIBRARY_ENDPOINT;
            jobErrorBanner.style.display = "block";
            logResult("PDF Upload Network Error", "Connection interrupted while uploading to " + PDF_LIBRARY_ENDPOINT);
          };

          xhr.send(fd);
          return;
        }

        // EPUB Section — non-blocking 1 MB chunked streaming + optional Combined Multi-Volume Auto-Detection
        const isMulti = isMultiVolumeCheckbox.checked;
        const epubFile = epubFileInput.files && epubFileInput.files[0] ? epubFileInput.files[0] : null;
        if (!epubFile) {
          logResult("Upload Blocked", "Please select an EPUB (.epub) file to upload.");
          return;
        }

        fd.append("is_multi_volume", isMulti ? "true" : "false");
        if (!isMulti) {
          fd.append("volume_number", volumeNumberInput.value || "1");
        }
        fd.append("file", epubFile);

        stopPolling();
        uploadBtn.disabled = true;
        progressWrap.style.display = "block";
        jobStatsGrid.classList.remove("hidden");
        jobErrorBanner.style.display = "none";
        uploadProgress.value = 0;
        progressLabel.textContent = "Uploading EPUB to Server: 0%";
        jobStatusBadge.textContent = "Uploading";
        jobStatusBadge.className = "badge info";
        statVolumes.textContent = "0";
        statChapters.textContent = "0 / 0";
        statPages.textContent = "0";
        statEntries.textContent = "0";
        jobMetaLine.textContent = "Streaming EPUB in 1 MB chunks to " + EPUB_UPLOAD_ENDPOINT + "...";

        const xhr = new XMLHttpRequest();
        xhr.open("POST", EPUB_UPLOAD_ENDPOINT, true);
        xhr.setRequestHeader("Authorization", "Bearer " + token);

        xhr.upload.onprogress = (evt) => {
          if (evt.lengthComputable) {
            const pct = Math.round((evt.loaded / evt.total) * 100);
            uploadProgress.value = pct;
            progressLabel.textContent = pct < 100
              ? ("Uploading EPUB to Server: " + pct + "%")
              : "Upload Complete — Queuing Background Indexing...";
          }
        };

        xhr.onload = () => {
          let parsed;
          try {
            parsed = JSON.parse(xhr.responseText);
          } catch (_) {
            parsed = { raw: xhr.responseText };
          }
          if (xhr.status === 202 || (xhr.status >= 200 && xhr.status < 300 && parsed.job_id)) {
            logResult("EPUB Upload Accepted (HTTP " + xhr.status + ")", parsed);
            renderJobProgress({
              job_id: parsed.job_id,
              book_id: parsed.book_id,
              status: parsed.status || "queued",
              progress_percent: 2,
              volumes_detected: 0,
              chapters_processed: 0,
              total_chapters: 0,
              pages_indexed: 0,
              entries_indexed: 0,
              message: parsed.message || "Queued for streaming EPUB indexing..."
            });
            startJobPolling(parsed.job_id);
          } else {
            uploadBtn.disabled = false;
            jobStatusBadge.textContent = "Error (" + xhr.status + ")";
            jobStatusBadge.className = "badge err";
            progressLabel.textContent = "EPUB Upload Rejected (HTTP " + xhr.status + ")";
            const errMsg = parsed.error?.message || parsed.detail || JSON.stringify(parsed);
            jobErrorBanner.textContent = "Error: " + errMsg;
            jobErrorBanner.style.display = "block";
            logResult("EPUB Upload Failed (HTTP " + xhr.status + ")", parsed);
          }
        };

        xhr.onerror = () => {
          uploadBtn.disabled = false;
          jobStatusBadge.textContent = "Network Error";
          jobStatusBadge.className = "badge err";
          progressLabel.textContent = "Network Error";
          jobErrorBanner.textContent = "Connection interrupted while uploading to " + EPUB_UPLOAD_ENDPOINT;
          jobErrorBanner.style.display = "block";
          logResult("EPUB Upload Network Error", "Connection interrupted while uploading to " + EPUB_UPLOAD_ENDPOINT);
        };

        xhr.send(fd);
      });

      const indexedBooksSummary = document.getElementById("indexedBooksSummary");
      const indexedBooksList = document.getElementById("indexedBooksList");
      const refreshIndexedBtn = document.getElementById("refreshIndexedBtn");
      const reindexEpubsBtn = document.getElementById("reindexEpubsBtn");
      const quickSearchForm = document.getElementById("quickSearchForm");
      const quickSearchInput = document.getElementById("quickSearchInput");
      const quickSearchResults = document.getElementById("quickSearchResults");

      async function fetchIndexedBooks() {
        indexedBooksSummary.textContent = "Loading...";
        try {
          const res = await fetch("/api/v1/books/indexed");
          const books = await res.json();
          if (!res.ok || !Array.isArray(books)) {
            indexedBooksSummary.textContent = "Failed to load";
            indexedBooksSummary.className = "badge err";
            return;
          }
          const totalEntries = books.reduce((acc, b) => acc + (b.total_entries || 0), 0);
          indexedBooksSummary.textContent = books.length + " book(s) • " + totalEntries + " searchable entries";
          indexedBooksSummary.className = books.length > 0 ? "badge ok" : "badge";
          indexedBooksList.textContent = "";
          if (books.length === 0) {
            indexedBooksList.textContent = "Neon narrator_refs is empty. Upload an EPUB above or click 'Re-index Existing EPUBs'.";
          } else {
            for (const b of books) {
              const row = document.createElement("div");
              const titleEl = document.createElement("strong");
              titleEl.textContent = String(b.book_title || "");
              const vols = (b.volumes || []).join(", ");
              row.appendChild(titleEl);
              row.appendChild(document.createTextNode(" — Vols: [" + vols + "] • " + (b.total_entries || 0) + " entries"));
              indexedBooksList.appendChild(row);
            }
          }
        } catch (err) {
          indexedBooksSummary.textContent = "Error";
          indexedBooksSummary.className = "badge err";
          indexedBooksList.textContent = String(err);
        }
      }

      refreshIndexedBtn.addEventListener("click", fetchIndexedBooks);

      reindexEpubsBtn.addEventListener("click", async () => {
        const token = getToken();
        if (!token) {
          logResult("Re-index Blocked", "Sign in as Admin first to run EPUB re-indexing.");
          return;
        }
        reindexEpubsBtn.disabled = true;
        try {
          const res = await fetch("/api/v1/admin/pdf/epub/reindex", {
            method: "POST",
            headers: { "Authorization": "Bearer " + token }
          });
          const data = await res.json();
          logResult("EPUB Re-index Result (" + res.status + ")", data);
          await fetchIndexedBooks();
        } catch (err) {
          logResult("EPUB Re-index Error", String(err));
        } finally {
          reindexEpubsBtn.disabled = false;
        }
      });

      quickSearchForm.addEventListener("submit", async (e) => {
        e.preventDefault();
        const q = quickSearchInput.value.trim();
        if (!q) return;
        quickSearchResults.textContent = "";
        const loadingHint = document.createElement("div");
        loadingHint.className = "hint";
        loadingHint.textContent = "Searching Neon PostgreSQL...";
        quickSearchResults.appendChild(loadingHint);
        try {
          const res = await fetch("/api/v1/search?q=" + encodeURIComponent(q) + "&limit=10");
          const data = await res.json();
          logResult("Quick Search (" + res.status + ")", data);
          quickSearchResults.textContent = "";
          if (!res.ok || !data.citations || data.citations.length === 0) {
            const emptyHint = document.createElement("div");
            emptyHint.className = "hint";
            emptyHint.textContent = "0 matches for normalized query: " + String(data.normalized_query || q);
            quickSearchResults.appendChild(emptyHint);
            return;
          }
          for (const c of data.citations) {
            const card = document.createElement("div");
            card.style.cssText = "padding:10px 12px;border:1px solid var(--border);border-radius:8px;background:var(--surface-alt);";

            const metaEl = document.createElement("div");
            metaEl.style.cssText = "font-size:0.78rem;color:var(--gold);margin-bottom:4px;";
            metaEl.textContent =
              "[" + String(c.book_title || "") +
              " • Vol. " + String(c.volume || "") +
              " • p. " + String(c.page || "") +
              (c.entry_no ? (" • #" + String(c.entry_no)) : "") +
              "] (score: " + String(c.match_score ?? "") + ")";

            const headEl = document.createElement("div");
            headEl.setAttribute("dir", "rtl");
            headEl.style.cssText = "font-weight:700;margin-bottom:4px;";
            headEl.textContent = String(c.heading_display || "");

            const bodyEl = document.createElement("div");
            bodyEl.setAttribute("dir", "rtl");
            bodyEl.style.cssText = "font-size:0.9rem;color:var(--muted);";
            bodyEl.textContent = String(c.body_display || "").slice(0, 320);

            card.appendChild(metaEl);
            card.appendChild(headEl);
            card.appendChild(bodyEl);
            quickSearchResults.appendChild(card);
          }
        } catch (err) {
          quickSearchResults.textContent = "";
          const errHint = document.createElement("div");
          errHint.className = "hint";
          errHint.textContent = "Search failed: " + String(err);
          quickSearchResults.appendChild(errHint);
        }
      });

      setTab("epub");
      updateAuthUi();
      fetchIndexedBooks();
    })();
  </script>
</body>
</html>
"""


@router.get(
    "/admin",
    response_class=HTMLResponse,
    include_in_schema=False,
    summary="Self-Contained Admin Upload Portal",
)
def get_admin_upload_portal() -> HTMLResponse:
    return HTMLResponse(content=_ADMIN_PORTAL_HTML, status_code=200)
