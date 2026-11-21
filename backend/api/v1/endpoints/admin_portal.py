from fastapi import APIRouter
from fastapi.responses import HTMLResponse

router = APIRouter(tags=["Web Portal"])

_HOME_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>RawihGrading — Islamic Hadith Narrator Research Platform</title>
  <style>
    :root { --bg:#0d1a14; --card:#14261d; --accent:#2ea873; --gold:#d6b267; --text:#f3f6f4; --muted:#9fb4a8; --border:#244033; }
    * { box-sizing:border-box; }
    body { margin:0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background:var(--bg); color:var(--text); line-height:1.6; }
    .wrap { max-width:860px; margin:0 auto; padding:48px 20px; }
    .badge { display:inline-block; padding:4px 12px; border-radius:999px; background:rgba(46,168,115,0.16); color:var(--accent); font-size:13px; font-weight:600; border:1px solid rgba(46,168,115,0.35); }
    h1 { font-size:2.1rem; margin:16px 0 8px; }
    .arabic { font-size:1.35rem; color:var(--gold); direction:rtl; margin-bottom:18px; }
    .card { background:var(--card); border:1px solid var(--border); border-radius:16px; padding:24px; margin-top:24px; }
    .grid { display:grid; grid-template-columns:repeat(auto-fit, minmax(240px, 1fr)); gap:16px; margin-top:20px; }
    .item { background:rgba(255,255,255,0.03); border:1px solid var(--border); border-radius:12px; padding:16px; }
    .item h3 { margin:0 0 6px; font-size:1rem; color:var(--gold); }
    .item p { margin:0; font-size:0.92rem; color:var(--muted); }
    .actions { display:flex; flex-wrap:wrap; gap:12px; margin-top:24px; }
    a.btn { display:inline-block; text-decoration:none; padding:11px 18px; border-radius:10px; font-weight:600; font-size:0.95rem; }
    a.primary { background:var(--accent); color:#06140d; }
    a.secondary { background:transparent; color:var(--text); border:1px solid var(--border); }
    footer { margin-top:40px; font-size:0.85rem; color:var(--muted); border-top:1px solid var(--border); padding-top:16px; }
  </style>
</head>
<body>
  <div class="wrap">
    <span class="badge">RawihGrading API &bull; Live</span>
    <h1>RawihGrading Scholarly Backend</h1>
    <div class="arabic">منصة البحث في علم الرجال والجرح والتعديل</div>
    <p style="color:var(--muted);">
      Backend platform powering the RawihGrading Android application for classical Hadith narrator grading
      (<em>Ilm al-Rijal</em> &amp; <em>Jarh wa Ta'dil</em>), separated into a structured EPUB search engine and a
      private Digital Manuscript PDF Reading Library.
    </p>

    <div class="card">
      <h2 style="margin-top:0; font-size:1.2rem;">Architecture Highlights</h2>
      <div class="grid">
        <div class="item">
          <h3>EPUB Search Engine</h3>
          <p>Indexes classical Arabic EPUB books (chapters, printed pages, scholarly statements) under <code>search-data/</code>.</p>
        </div>
        <div class="item">
          <h3>Digital Reading Library</h3>
          <p>Stores original image-based PDF volumes privately under <code>digital-library/</code> with zero OCR distortion.</p>
        </div>
        <div class="item">
          <h3>Verified Citations</h3>
          <p>Every narrator verdict links back to exact classical volume and printed page coordinates.</p>
        </div>
      </div>
      <div class="actions">
        <a class="btn primary" href="/admin">Open Admin Upload Dashboard</a>
        <a class="btn secondary" href="/health">Service Health (JSON)</a>
        <a class="btn secondary" href="/privacy">Privacy Policy</a>
      </div>
    </div>

    <footer>
      RawihGrading &bull; Read-only researcher access via Android client &bull; Admin uploads protected by RBAC.
    </footer>
  </div>
</body>
</html>
"""

_PRIVACY_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Privacy Policy — RawihGrading</title>
  <style>
    :root { --bg:#0d1a14; --card:#14261d; --accent:#2ea873; --gold:#d6b267; --text:#f3f6f4; --muted:#9fb4a8; --border:#244033; }
    * { box-sizing:border-box; }
    body { margin:0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background:var(--bg); color:var(--text); line-height:1.7; }
    .wrap { max-width:820px; margin:0 auto; padding:44px 20px; }
    .card { background:var(--card); border:1px solid var(--border); border-radius:16px; padding:28px; }
    h1 { margin-top:0; color:var(--gold); }
    h2 { margin-top:24px; font-size:1.15rem; color:var(--accent); }
    p, li { color:#dce6e0; font-size:0.96rem; }
    a { color:var(--accent); }
  </style>
</head>
<body>
  <div class="wrap">
    <div class="card">
      <h1>Privacy Policy — RawihGrading</h1>
      <p><strong>Effective Date:</strong> 2026</p>
      <p>
        RawihGrading is an Islamic Hadith narrator research and digital manuscript library platform.
        We respect your privacy and collect only the minimal data required to operate the application securely.
      </p>

      <h2>1. Account &amp; Authentication Information</h2>
      <p>
        When you register or sign in as a researcher or administrator, we store your email address, display name,
        and a salted cryptographic hash (PBKDF2-HMAC-SHA256) of your password in our PostgreSQL database. We never
        store plaintext passwords.
      </p>

      <h2>2. Google Drive API Usage (Server-Side Storage)</h2>
      <p>
        RawihGrading uses the restricted Google Drive API scope (<code>https://www.googleapis.com/auth/drive.file</code>)
        exclusively on the server side to store, organize, verify, and stream EPUB and PDF book volumes uploaded by
        authorized RawihGrading administrators into dedicated private folders (<code>RawihGrading/search-data/</code> and
        <code>RawihGrading/digital-library/</code>).
      </p>
      <ul>
        <li>RawihGrading does <strong>not</strong> read, modify, or delete any unrelated personal files in Google Drive.</li>
        <li>RawihGrading does <strong>not</strong> share, sell, or transfer Google user data to third parties or advertisers.</li>
        <li>RawihGrading does <strong>not</strong> use Google user data to train generalized AI/ML models.</li>
      </ul>

      <h2>3. Research Activity</h2>
      <p>
        Bookmarks and search queries saved by signed-in researchers are stored solely to synchronize your scholarly
        workspace across sessions.
      </p>

      <h2>4. Contact &amp; Data Deletion</h2>
      <p>
        You may request deletion of your researcher account and associated bookmarks at any time by contacting the
        RawihGrading administrator.
      </p>

      <p style="margin-top:28px;"><a href="/">&larr; Back to RawihGrading Home</a></p>
    </div>
  </div>
</body>
</html>
"""

_ADMIN_DASHBOARD_HTML = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>RawihGrading Admin — EPUB &amp; PDF Upload Portal</title>
  <style>
    :root {
      --bg:#0c1712; --surface:#13241c; --surface2:#182e24; --accent:#2ea873; --accent-hover:#38bd83;
      --gold:#d6b267; --text:#f3f7f4; --muted:#9bb2a6; --border:#244235; --danger:#e05a5a; --warn:#e0a447;
    }
    * { box-sizing:border-box; }
    body { margin:0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif; background:var(--bg); color:var(--text); line-height:1.5; }
    .container { max-width:980px; margin:0 auto; padding:24px 16px 64px; }
    header { display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:12px; border-bottom:1px solid var(--border); padding-bottom:16px; margin-bottom:24px; }
    header h1 { margin:0; font-size:1.45rem; }
    .subtitle { color:var(--muted); font-size:0.88rem; }
    .card { background:var(--surface); border:1px solid var(--border); border-radius:14px; padding:20px; margin-bottom:20px; }
    .card h2 { margin:0 0 12px; font-size:1.12rem; color:var(--gold); }
    .row { display:grid; grid-template-columns:repeat(auto-fit, minmax(220px, 1fr)); gap:12px; }
    label { display:block; font-size:0.84rem; color:var(--muted); margin-bottom:4px; font-weight:600; }
    input[type="text"], input[type="email"], input[type="password"], input[type="number"], input[type="file"] {
      width:100%; padding:10px 12px; border-radius:9px; border:1px solid var(--border);
      background:#0b1510; color:var(--text); font-size:0.95rem;
    }
    input[dir="rtl"] { text-align:right; font-size:1.05rem; }
    input:focus { outline:2px solid var(--accent); border-color:transparent; }
    button {
      cursor:pointer; border:none; border-radius:9px; padding:11px 18px; font-size:0.95rem; font-weight:600;
      background:var(--accent); color:#06140d; transition:background 0.15s;
    }
    button:hover { background:var(--accent-hover); }
    button:disabled { opacity:0.55; cursor:not-allowed; }
    button.secondary { background:var(--surface2); color:var(--text); border:1px solid var(--border); }
    button.danger { background:rgba(224,90,90,0.16); color:#ff9494; border:1px solid rgba(224,90,90,0.4); }
    .tabs { display:flex; gap:10px; margin-bottom:18px; flex-wrap:wrap; }
    .tab { flex:1; min-width:220px; text-align:center; padding:12px 14px; border-radius:10px; background:var(--surface2); border:1px solid var(--border); color:var(--muted); font-weight:600; cursor:pointer; }
    .tab.active { background:rgba(46,168,115,0.18); border-color:var(--accent); color:var(--text); }
    .pill { display:inline-block; padding:3px 10px; border-radius:999px; font-size:0.78rem; font-weight:700; }
    .pill.ok { background:rgba(46,168,115,0.2); color:#6ce6af; }
    .pill.err { background:rgba(224,90,90,0.2); color:#ff9c9c; }
    .pill.info { background:rgba(214,178,103,0.18); color:var(--gold); }
    .hint { font-size:0.83rem; color:var(--muted); background:rgba(214,178,103,0.08); border-left:3px solid var(--gold); padding:10px 12px; border-radius:6px; margin-bottom:14px; }
    .progress-wrap { width:100%; height:10px; background:#0b1510; border-radius:999px; overflow:hidden; margin-top:12px; display:none; border:1px solid var(--border); }
    .progress-bar { height:100%; width:0%; background:var(--accent); transition:width 0.15s; }
    .status-box { margin-top:14px; padding:12px 14px; border-radius:10px; font-size:0.9rem; display:none; white-space:pre-wrap; word-break:break-word; }
    .status-box.ok { background:rgba(46,168,115,0.14); border:1px solid rgba(46,168,115,0.45); color:#c5f7df; }
    .status-box.err { background:rgba(224,90,90,0.14); border:1px solid rgba(224,90,90,0.45); color:#ffd0d0; }
    .hidden { display:none !important; }
    table { width:100%; border-collapse:collapse; font-size:0.88rem; margin-top:10px; }
    th, td { text-align:left; padding:9px 8px; border-bottom:1px solid var(--border); }
    th { color:var(--gold); font-weight:600; }
    a { color:#6ce6af; }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div>
        <h1>RawihGrading Admin Upload Portal</h1>
        <div class="subtitle">Separated EPUB Search Engine (<code>search-data/</code>) &amp; Customer Digital Library PDF (<code>digital-library/</code>)</div>
      </div>
      <div id="userBar" class="hidden" style="display:flex; align-items:center; gap:10px;">
        <span id="userLabel" class="pill ok"></span>
        <button type="button" class="danger" onclick="logout()">Sign Out</button>
      </div>
    </header>

    <!-- Login Card -->
    <div id="loginCard" class="card">
      <h2>Administrator Sign-In</h2>
      <p class="subtitle" style="margin-top:0;">Sign in with your administrator email and password configured in <code>INITIAL_ADMIN_EMAIL</code> / <code>INITIAL_ADMIN_PASSWORD</code>.</p>
      <form id="loginForm" onsubmit="handleLogin(event)">
        <div class="row">
          <div>
            <label for="loginEmail">Admin Email</label>
            <input id="loginEmail" type="email" required placeholder="admin@rawihgrading.org" />
          </div>
          <div>
            <label for="loginPassword">Password</label>
            <input id="loginPassword" type="password" required placeholder="••••••••" />
          </div>
        </div>
        <div style="margin-top:14px;">
          <button id="loginBtn" type="submit">Sign In to Admin Portal</button>
        </div>
      </form>
      <div id="loginStatus" class="status-box"></div>
    </div>

    <!-- Authenticated Dashboard -->
    <div id="dashboard" class="hidden">
      <!-- Storage Status Card -->
      <div class="card">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
          <h2 style="margin:0;">Cloud Storage &amp; Google Drive Health</h2>
          <button type="button" class="secondary" id="checkStorageBtn" onclick="checkStorageStatus()">Test Storage Roundtrip</button>
        </div>
        <div id="storageStatusBox" class="status-box" style="display:block; background:rgba(255,255,255,0.03); border:1px solid var(--border); color:var(--muted);">
          Click "Test Storage Roundtrip" to verify Google Drive OAuth token refresh, upload, SHA-256 verification, streaming read, and cleanup.
        </div>
      </div>

      <!-- Dual Upload Tabs -->
      <div class="tabs">
        <div id="tabEpub" class="tab active" onclick="switchTab('epub')">
          1. Upload EPUB (Search Engine Only)
        </div>
        <div id="tabPdf" class="tab" onclick="switchTab('pdf')">
          2. Upload Image PDF (Digital Library Only — No OCR)
        </div>
      </div>

      <!-- Tab 1: EPUB Upload -->
      <div id="panelEpub" class="card">
        <h2>Upload Arabic EPUB &rarr; Search Engine Index</h2>
        <div class="hint">
          <strong>Strict Isolation:</strong> EPUB files are stored privately in <code>RawihGrading/search-data/{book_id}/vol_{n}/</code> and indexed for Arabic narrator search and scholarly statements.
          Tip: Enter a clean <strong>Book ID</strong> (e.g., <code>tahdhib-al-kamal</code>) and reuse the exact same Book ID when uploading the matching PDF volume so citations connect automatically.
        </div>
        <form id="epubForm" onsubmit="uploadFile(event, 'epub')">
          <div class="row">
            <div>
              <label>Arabic Book Title *</label>
              <input name="title_arabic" type="text" dir="rtl" required placeholder="تهذيب الكمال في أسماء الرجال" />
            </div>
            <div>
              <label>English Title *</label>
              <input name="title_english" type="text" required placeholder="Tahdhib al-Kamal" />
            </div>
            <div>
              <label>Author (Arabic) *</label>
              <input name="author_arabic" type="text" dir="rtl" required placeholder="جمال الدين المزي" />
            </div>
            <div>
              <label>Author (English) *</label>
              <input name="author_english" type="text" required placeholder="Al-Mizzi" />
            </div>
            <div>
              <label>Volume Number *</label>
              <input name="volume_number" type="number" min="1" value="1" required />
            </div>
            <div>
              <label>Book ID / Slug (Recommended)</label>
              <input name="book_id" type="text" placeholder="tahdhib-al-kamal" />
            </div>
            <div>
              <label>Author Death Year (Hijri, optional)</label>
              <input name="author_death_year_hijri" type="number" placeholder="742" />
            </div>
            <div>
              <label>EPUB File (.epub) *</label>
              <input name="file" type="file" accept=".epub,application/epub+zip" required />
            </div>
          </div>
          <div style="margin-top:16px;">
            <button id="epubSubmitBtn" type="submit">Upload &amp; Index EPUB</button>
          </div>
          <div id="epubProgressWrap" class="progress-wrap"><div id="epubProgressBar" class="progress-bar"></div></div>
          <div id="epubResult" class="status-box"></div>
        </form>
      </div>

      <!-- Tab 2: Image PDF Upload -->
      <div id="panelPdf" class="card hidden">
        <h2>Upload Image-Based PDF &rarr; Customer Digital Library (Zero OCR)</h2>
        <div class="hint">
          <strong>Strict Isolation:</strong> Scanned/image-based PDFs are stored privately in <code>RawihGrading/digital-library/{book_id}/vol_{n}/</code> for original manuscript reading inside the Android Digital Library.
          They are <strong>never</strong> OCR-processed and <strong>never</strong> overwrite EPUB search metadata.
        </div>
        <form id="pdfForm" onsubmit="uploadFile(event, 'pdf')">
          <div class="row">
            <div>
              <label>Arabic Book Title *</label>
              <input name="title_arabic" type="text" dir="rtl" required placeholder="تهذيب الكمال في أسماء الرجال" />
            </div>
            <div>
              <label>English Title *</label>
              <input name="title_english" type="text" required placeholder="Tahdhib al-Kamal" />
            </div>
            <div>
              <label>Author (Arabic) *</label>
              <input name="author_arabic" type="text" dir="rtl" required placeholder="جمال الدين المزي" />
            </div>
            <div>
              <label>Author (English) *</label>
              <input name="author_english" type="text" required placeholder="Al-Mizzi" />
            </div>
            <div>
              <label>Volume Number *</label>
              <input name="volume_number" type="number" min="1" value="1" required />
            </div>
            <div>
              <label>Book ID / Slug (Match EPUB Book ID)</label>
              <input name="book_id" type="text" placeholder="tahdhib-al-kamal" />
            </div>
            <div>
              <label>Author Death Year (Hijri, optional)</label>
              <input name="author_death_year_hijri" type="number" placeholder="742" />
            </div>
            <div>
              <label>PDF File (.pdf) *</label>
              <input name="file" type="file" accept=".pdf,application/pdf" required />
            </div>
          </div>
          <div style="margin-top:16px;">
            <button id="pdfSubmitBtn" type="submit">Upload PDF to Digital Library</button>
          </div>
          <div id="pdfProgressWrap" class="progress-wrap"><div id="pdfProgressBar" class="progress-bar"></div></div>
          <div id="pdfResult" class="status-box"></div>
        </form>
      </div>

      <!-- Uploaded Books Overview -->
      <div class="card">
        <div style="display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:10px;">
          <h2 style="margin:0;">Customer Digital Library PDFs</h2>
          <button type="button" class="secondary" onclick="loadLibraryBooks()">Refresh Library</button>
        </div>
        <div id="libraryTableWrap" style="overflow-x:auto; margin-top:8px; color:var(--muted);">Loading...</div>
      </div>
    </div>
  </div>

  <script>
    const TOKEN_KEY = "rawih_admin_token";
    const EMAIL_KEY = "rawih_admin_email";

    function getToken() { return sessionStorage.getItem(TOKEN_KEY) || ""; }

    function showStatus(el, msg, isOk) {
      el.textContent = msg;
      el.className = "status-box " + (isOk ? "ok" : "err");
      el.style.display = "block";
    }

    function updateAuthUI() {
      const token = getToken();
      const email = sessionStorage.getItem(EMAIL_KEY) || "Admin";
      if (token) {
        document.getElementById("loginCard").classList.add("hidden");
        document.getElementById("dashboard").classList.remove("hidden");
        document.getElementById("userBar").classList.remove("hidden");
        document.getElementById("userLabel").textContent = "Admin: " + email;
        loadLibraryBooks();
      } else {
        document.getElementById("loginCard").classList.remove("hidden");
        document.getElementById("dashboard").classList.add("hidden");
        document.getElementById("userBar").classList.add("hidden");
      }
    }

    async function handleLogin(ev) {
      ev.preventDefault();
      const btn = document.getElementById("loginBtn");
      const statusBox = document.getElementById("loginStatus");
      btn.disabled = true;
      statusBox.style.display = "none";
      try {
        const res = await fetch("/api/v1/auth/login", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            email: document.getElementById("loginEmail").value.trim(),
            password: document.getElementById("loginPassword").value
          })
        });
        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.error?.message || data.detail || ("HTTP " + res.status));
        }
        if (!data.user || data.user.role !== "admin") {
          throw new Error("This account does not have administrator privileges (role=" + (data.user?.role || "unknown") + ").");
        }
        sessionStorage.setItem(TOKEN_KEY, data.access_token);
        sessionStorage.setItem(EMAIL_KEY, data.user.email);
        updateAuthUI();
      } catch (err) {
        showStatus(statusBox, "Sign-in failed: " + err.message, false);
      } finally {
        btn.disabled = false;
      }
    }

    function logout() {
      const token = getToken();
      if (token) {
        fetch("/api/v1/auth/logout", { method: "POST", headers: { "Authorization": "Bearer " + token } }).catch(() => {});
      }
      sessionStorage.removeItem(TOKEN_KEY);
      sessionStorage.removeItem(EMAIL_KEY);
      updateAuthUI();
    }

    function switchTab(mode) {
      const isEpub = mode === "epub";
      document.getElementById("tabEpub").classList.toggle("active", isEpub);
      document.getElementById("tabPdf").classList.toggle("active", !isEpub);
      document.getElementById("panelEpub").classList.toggle("hidden", !isEpub);
      document.getElementById("panelPdf").classList.toggle("hidden", isEpub);
    }

    async function checkStorageStatus() {
      const btn = document.getElementById("checkStorageBtn");
      const box = document.getElementById("storageStatusBox");
      btn.disabled = true;
      box.textContent = "Testing storage roundtrip (upload -> verify -> read -> delete)...";
      box.className = "status-box";
      box.style.display = "block";
      try {
        const res = await fetch("/api/v1/admin/pdf/storage-status?perform_roundtrip=true", {
          headers: { "Authorization": "Bearer " + getToken() }
        });
        const data = await res.json();
        if (!res.ok) {
          throw new Error(data.error?.message || data.detail || ("HTTP " + res.status));
        }
        const ok = Boolean(data.operational);
        showStatus(box, JSON.stringify(data, null, 2), ok);
      } catch (err) {
        showStatus(box, "Storage check failed: " + err.message, false);
      } finally {
        btn.disabled = false;
      }
    }

    function uploadFile(ev, mode) {
      ev.preventDefault();
      const isEpub = mode === "epub";
      const form = document.getElementById(isEpub ? "epubForm" : "pdfForm");
      const btn = document.getElementById(isEpub ? "epubSubmitBtn" : "pdfSubmitBtn");
      const wrap = document.getElementById(isEpub ? "epubProgressWrap" : "pdfProgressWrap");
      const bar = document.getElementById(isEpub ? "epubProgressBar" : "pdfProgressBar");
      const resultBox = document.getElementById(isEpub ? "epubResult" : "pdfResult");

      const fd = new FormData(form);
      // Remove blank optional fields so FastAPI parses Optional[int]/Optional[str] cleanly
      if (!String(fd.get("book_id") || "").trim()) fd.delete("book_id");
      if (!String(fd.get("author_death_year_hijri") || "").trim()) fd.delete("author_death_year_hijri");

      const endpoint = isEpub ? "/api/v1/admin/pdf/epub/upload" : "/api/v1/admin/pdf/library";
      btn.disabled = true;
      wrap.style.display = "block";
      bar.style.width = "5%";
      resultBox.style.display = "none";

      const xhr = new XMLHttpRequest();
      xhr.open("POST", endpoint, true);
      xhr.setRequestHeader("Authorization", "Bearer " + getToken());

      xhr.upload.onprogress = function(e) {
        if (e.lengthComputable) {
          const pct = Math.min(95, Math.round((e.loaded / e.total) * 100));
          bar.style.width = pct + "%";
        }
      };

      xhr.onload = function() {
        btn.disabled = false;
        bar.style.width = "100%";
        let data = {};
        try { data = JSON.parse(xhr.responseText || "{}"); } catch (_) {}
        if (xhr.status >= 200 && xhr.status < 300) {
          if (isEpub) {
            showStatus(
              resultBox,
              "EPUB Indexed Successfully!\\n" +
              "Book ID: " + data.book_id + " | Volume: " + data.volume_number + "\\n" +
              "Pages Indexed: " + (data.total_pages_indexed ?? 0) +
              " | Chapters: " + (data.chapters_indexed ?? 0) +
              " | Statements Extracted: " + (data.statements_extracted ?? 0) + "\\n" +
              "Storage Backend: " + (data.storage_backend || "verified") + "\\n" +
              "Storage URI: " + (data.epub_storage_uri || ""),
              true
            );
          } else {
            const streamUrl = "/api/v1/books/" + encodeURIComponent(data.book_id) + "/volumes/" + data.volume_number + "/stream.pdf";
            showStatus(
              resultBox,
              "PDF Saved to Customer Digital Library (Zero OCR)!\\n" +
              "Book ID: " + data.book_id + " | Volume: " + data.volume_number + " | Total Pages: " + (data.total_pages ?? 0) + "\\n" +
              "Storage Backend: " + (data.storage_backend || "verified") + "\\n" +
              "Storage Path: " + (data.pdf_storage_path || "") + "\\n" +
              "Stream URL: " + window.location.origin + streamUrl,
              true
            );
            loadLibraryBooks();
          }
          form.reset();
        } else {
          const errMsg = data.error?.message || data.detail || ("Upload failed with HTTP " + xhr.status);
          showStatus(resultBox, "Error: " + errMsg, false);
        }
      };

      xhr.onerror = function() {
        btn.disabled = false;
        showStatus(resultBox, "Network error while uploading file.", false);
      };

      xhr.send(fd);
    }

    async function loadLibraryBooks() {
      const wrap = document.getElementById("libraryTableWrap");
      try {
        const res = await fetch("/api/v1/books/library/customer");
        const books = await res.json();
        if (!Array.isArray(books) || books.length === 0) {
          wrap.innerHTML = "<p>No Customer Digital Library PDFs uploaded yet. Use Tab 2 above to upload your first PDF.</p>";
          return;
        }
        let html = "<table><thead><tr><th>Book ID</th><th>Title</th><th>Author</th><th>PDF Volumes</th></tr></thead><tbody>";
        for (const b of books) {
          const vols = (b.available_volumes || []).map(v => {
            const url = "/api/v1/books/" + encodeURIComponent(b.book_id) + "/volumes/" + v.volume_number + "/stream.pdf";
            return '<a href="' + url + '" target="_blank" rel="noopener">Vol ' + v.volume_number + ' (' + (v.total_pages || 0) + ' pp)</a>';
          }).join(" &middot; ");
          html += "<tr><td><code>" + escapeHtml(b.book_id) + "</code></td><td>" +
            escapeHtml(b.title_english) + "<br/><span style='color:var(--gold);'>" + escapeHtml(b.title_arabic) + "</span></td><td>" +
            escapeHtml(b.author_english || "") + "</td><td>" + (vols || "—") + "</td></tr>";
        }
        html += "</tbody></table>";
        wrap.innerHTML = html;
      } catch (err) {
        wrap.textContent = "Could not load Digital Library list: " + err.message;
      }
    }

    function escapeHtml(s) {
      return String(s || "").replace(/[&<>"]/g, c => ({ "&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;" }[c]));
    }

    updateAuthUI();
  </script>
</body>
</html>
"""


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def home_page() -> HTMLResponse:
    return HTMLResponse(content=_HOME_HTML, status_code=200)


@router.get("/privacy", response_class=HTMLResponse, include_in_schema=False)
def privacy_policy_page() -> HTMLResponse:
    return HTMLResponse(content=_PRIVACY_HTML, status_code=200)


@router.get("/admin", response_class=HTMLResponse, include_in_schema=False)
def admin_upload_dashboard() -> HTMLResponse:
    return HTMLResponse(content=_ADMIN_DASHBOARD_HTML, status_code=200)
