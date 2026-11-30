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

from backend.api.v1.endpoints.admin_web import _ADMIN_PORTAL_HTML as _ADMIN_DASHBOARD_HTML  # noqa: E402


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def home_page() -> HTMLResponse:
    return HTMLResponse(content=_HOME_HTML, status_code=200)


@router.get("/privacy", response_class=HTMLResponse, include_in_schema=False)
def privacy_policy_page() -> HTMLResponse:
    return HTMLResponse(content=_PRIVACY_HTML, status_code=200)


@router.get("/admin", response_class=HTMLResponse, include_in_schema=False)
def admin_upload_dashboard() -> HTMLResponse:
    return HTMLResponse(content=_ADMIN_DASHBOARD_HTML, status_code=200)
