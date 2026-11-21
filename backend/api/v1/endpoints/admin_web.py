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
      max-width: 820px;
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
    input[type="number"] {
      width: 100%;
      padding: 10px 12px;
      border-radius: 8px;
      border: 1px solid var(--border);
      background: var(--surface-alt);
      color: var(--text);
      font-size: 0.95rem;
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
      margin-top: 12px;
      display: none;
    }
    progress {
      width: 100%;
      height: 12px;
      accent-color: var(--gold);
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
        <p>EPUB Search Engine &amp; Customer Digital Library PDF Upload</p>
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
      <h2>2. Upload Book Volume</h2>
      <div class="tabs">
        <button type="button" class="tab-btn active" id="tabEpub">Search Index EPUB (.epub)</button>
        <button type="button" class="tab-btn" id="tabPdf">Customer Library PDF (.pdf)</button>
      </div>

      <div id="modeHint" class="hint">
        <strong>Search Index EPUB:</strong> Extracts Arabic text, chapters, and printed page numbers for narrator search. Kept strictly separate from Customer Reading PDFs.
      </div>

      <form id="uploadForm">
        <div class="grid-2">
          <div>
            <label for="bookId">Book ID (optional slug)</label>
            <input id="bookId" type="text" placeholder="tahdhib_al_kamal" />
          </div>
          <div>
            <label for="volumeNumber">Volume Number</label>
            <input id="volumeNumber" type="number" min="1" value="1" required />
          </div>
          <div>
            <label for="titleArabic">Arabic Book Title</label>
            <input id="titleArabic" type="text" dir="rtl" lang="ar" required placeholder="تهذيب الكمال في أسماء الرجال" />
          </div>
          <div>
            <label for="titleEnglish">English Book Title</label>
            <input id="titleEnglish" type="text" required placeholder="Tahdhib al-Kamal" />
          </div>
          <div>
            <label for="authorArabic">Author (Arabic)</label>
            <input id="authorArabic" type="text" dir="rtl" lang="ar" required placeholder="جمال الدين المزي" />
          </div>
          <div>
            <label for="authorEnglish">Author (English)</label>
            <input id="authorEnglish" type="text" required placeholder="Jamal al-Din al-Mizzi" />
          </div>
          <div>
            <label for="authorDeathHijri">Author Death Year (Hijri, optional)</label>
            <input id="authorDeathHijri" type="number" placeholder="742" />
          </div>
          <div>
            <label for="bookFile" id="fileLabel">Select EPUB File (.epub)</label>
            <input id="bookFile" type="file" accept=".epub,.zip,application/epub+zip" required />
          </div>
        </div>

        <div class="progress-wrap" id="progressWrap">
          <label id="progressLabel">Uploading: 0%</label>
          <progress id="uploadProgress" value="0" max="100"></progress>
        </div>

        <div class="row-actions">
          <button type="button" id="refreshStatusBtn" class="btn btn-secondary">Refresh Storage Status</button>
          <button type="submit" id="uploadBtn" class="btn btn-primary">Upload EPUB &amp; Index</button>
        </div>
      </form>
    </div>

    <!-- Response Log -->
    <div class="card">
      <h2>Server Response Log</h2>
      <pre id="responseLog">Ready. Sign in with an Administrator account to inspect storage and upload volumes.</pre>
    </div>
  </div>

  <script>
    (function () {
      const TOKEN_KEY = "rawih_admin_token";
      const EMAIL_KEY = "rawih_admin_email";
      let activeTab = "epub";

      const storageBadge = document.getElementById("storageBadge");
      const authStatus = document.getElementById("authStatus");
      const loginForm = document.getElementById("loginForm");
      const logoutBtn = document.getElementById("logoutBtn");
      const loginBtn = document.getElementById("loginBtn");
      const tabEpub = document.getElementById("tabEpub");
      const tabPdf = document.getElementById("tabPdf");
      const modeHint = document.getElementById("modeHint");
      const fileLabel = document.getElementById("fileLabel");
      const bookFile = document.getElementById("bookFile");
      const uploadBtn = document.getElementById("uploadBtn");
      const uploadForm = document.getElementById("uploadForm");
      const refreshStatusBtn = document.getElementById("refreshStatusBtn");
      const progressWrap = document.getElementById("progressWrap");
      const progressLabel = document.getElementById("progressLabel");
      const uploadProgress = document.getElementById("uploadProgress");
      const responseLog = document.getElementById("responseLog");

      function logResult(title, payload) {
        const text = typeof payload === "string" ? payload : JSON.stringify(payload, null, 2);
        responseLog.textContent = "[" + new Date().toLocaleTimeString() + "] " + title + "\\n" + text;
      }

      function getToken() {
        return sessionStorage.getItem(TOKEN_KEY) || "";
      }

      function updateAuthUi() {
        const token = getToken();
        const email = sessionStorage.getItem(EMAIL_KEY) || "";
        if (token) {
          authStatus.textContent = "Signed in as Admin (" + (email || "authenticated") + ")";
          authStatus.className = "badge ok";
          logoutBtn.classList.remove("hidden");
        } else {
          authStatus.textContent = "Not signed in";
          authStatus.className = "badge";
          logoutBtn.classList.add("hidden");
        }
      }

      function setTab(mode) {
        activeTab = mode;
        if (mode === "epub") {
          tabEpub.classList.add("active");
          tabPdf.classList.remove("active");
          modeHint.innerHTML = "<strong>Search Index EPUB:</strong> Extracts Arabic text, chapters, and printed page numbers for narrator search. Kept strictly separate from Customer Reading PDFs.";
          fileLabel.textContent = "Select EPUB File (.epub)";
          bookFile.setAttribute("accept", ".epub,.zip,application/epub+zip");
          uploadBtn.textContent = "Upload EPUB & Index";
        } else {
          tabPdf.classList.add("active");
          tabEpub.classList.remove("active");
          modeHint.innerHTML = "<strong>Customer Library PDF:</strong> Stores an image-based or facsimile PDF exclusively for Customer Digital Reading (no OCR or search indexing).";
          fileLabel.textContent = "Select PDF File (.pdf)";
          bookFile.setAttribute("accept", ".pdf,application/pdf");
          uploadBtn.textContent = "Upload PDF to Library";
        }
        bookFile.value = "";
      }

      tabEpub.addEventListener("click", () => setTab("epub"));
      tabPdf.addEventListener("click", () => setTab("pdf"));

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
            sessionStorage.removeItem(TOKEN_KEY);
            sessionStorage.removeItem(EMAIL_KEY);
            updateAuthUi();
            authStatus.textContent = "Access Denied: Admin role required";
            authStatus.className = "badge err";
            logResult("Role Check Failed", { detail: "User role is '" + (data.user && data.user.role) + "', expected 'admin'." });
            return;
          }
          sessionStorage.setItem(TOKEN_KEY, data.access_token);
          sessionStorage.setItem(EMAIL_KEY, data.user.email || email);
          updateAuthUi();
          logResult("Admin Signed In", { email: data.user.email, role: data.user.role });
          await fetchStorageStatus();
        } catch (err) {
          logResult("Login Error", String(err));
        } finally {
          loginBtn.disabled = false;
        }
      });

      logoutBtn.addEventListener("click", () => {
        sessionStorage.removeItem(TOKEN_KEY);
        sessionStorage.removeItem(EMAIL_KEY);
        updateAuthUi();
        storageBadge.textContent = "Storage: Sign in required";
        storageBadge.className = "badge";
        logResult("Signed Out", "Admin session token cleared.");
      });

      refreshStatusBtn.addEventListener("click", fetchStorageStatus);

      uploadForm.addEventListener("submit", (e) => {
        e.preventDefault();
        const token = getToken();
        if (!token) {
          logResult("Upload Blocked", "Please sign in as an Administrator first.");
          return;
        }
        const file = bookFile.files && bookFile.files[0];
        if (!file) {
          logResult("Upload Blocked", "Please choose a file to upload.");
          return;
        }

        const fd = new FormData();
        const bookId = document.getElementById("bookId").value.trim();
        const deathYear = document.getElementById("authorDeathHijri").value.trim();
        if (bookId) fd.append("book_id", bookId);
        fd.append("volume_number", document.getElementById("volumeNumber").value || "1");
        fd.append("title_arabic", document.getElementById("titleArabic").value.trim());
        fd.append("title_english", document.getElementById("titleEnglish").value.trim());
        fd.append("author_arabic", document.getElementById("authorArabic").value.trim());
        fd.append("author_english", document.getElementById("authorEnglish").value.trim());
        if (deathYear) fd.append("author_death_year_hijri", deathYear);
        fd.append("file", file);

        const endpoint = activeTab === "epub"
          ? "/api/v1/admin/pdf/epub/upload"
          : "/api/v1/admin/pdf/library";

        uploadBtn.disabled = true;
        progressWrap.style.display = "block";
        uploadProgress.value = 0;
        progressLabel.textContent = "Uploading: 0%";

        const xhr = new XMLHttpRequest();
        xhr.open("POST", endpoint, true);
        xhr.setRequestHeader("Authorization", "Bearer " + token);

        xhr.upload.onprogress = (evt) => {
          if (evt.lengthComputable) {
            const pct = Math.round((evt.loaded / evt.total) * 100);
            uploadProgress.value = pct;
            progressLabel.textContent = pct < 100 ? ("Uploading: " + pct + "%") : "Processing on server...";
          }
        };

        xhr.onload = () => {
          uploadBtn.disabled = false;
          let parsed;
          try {
            parsed = JSON.parse(xhr.responseText);
          } catch (_) {
            parsed = xhr.responseText;
          }
          if (xhr.status >= 200 && xhr.status < 300) {
            uploadProgress.value = 100;
            progressLabel.textContent = "Completed (HTTP " + xhr.status + ")";
            logResult("Upload Succeeded (" + activeTab.toUpperCase() + ")", parsed);
          } else {
            progressLabel.textContent = "Failed (HTTP " + xhr.status + ")";
            logResult("Upload Failed (HTTP " + xhr.status + ")", parsed);
          }
        };

        xhr.onerror = () => {
          uploadBtn.disabled = false;
          progressLabel.textContent = "Network Error";
          logResult("Upload Network Error", "Connection interrupted while uploading to " + endpoint);
        };

        xhr.send(fd);
      });

      updateAuthUi();
      if (getToken()) {
        fetchStorageStatus();
      }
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
