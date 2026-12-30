"""
Web UI untuk Scraper Berita Online Indonesia.
Jalankan:  python app.py   lalu buka http://127.0.0.1:5050
"""
from flask import Flask, request, render_template, send_from_directory, abort, redirect, url_for, session, jsonify
from datetime import datetime
import hmac
import os
import re
import json
import secrets
import shutil
import time
import threading
from pathlib import Path
from zoneinfo import ZoneInfo

from .scraper import OnlineMediaScraper

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "scraped_media_data"
app = Flask(__name__)
IS_PRODUCTION = os.environ.get("FLASK_ENV", "").lower() == "production"
configured_secret = os.environ.get("FLASK_SECRET_KEY")
if IS_PRODUCTION and not configured_secret:
    raise RuntimeError("FLASK_SECRET_KEY wajib diatur saat FLASK_ENV=production.")
app.config["SECRET_KEY"] = configured_secret or secrets.token_hex(32)
RESULT_CACHE = {}
RESULT_CACHE_TTL = 60 * 60 * 24
HISTORY_RETENTION_SECONDS = 30 * 24 * 60 * 60
try:
    MAX_JOB_SECONDS = max(1, int(os.environ.get("SCRAPENEWS_MAX_JOB_SECONDS", 15 * 60)))
except ValueError:
    MAX_JOB_SECONDS = 15 * 60
try:
    MAX_CONCURRENT_JOBS = max(1, int(os.environ.get("SCRAPENEWS_MAX_CONCURRENT_JOBS", 2)))
except ValueError:
    MAX_CONCURRENT_JOBS = 2
JOB_LOCK = threading.Lock()
JOBS = {}

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("SCRAPENEWS_HTTPS_ONLY", "0") == "1",
    MAX_CONTENT_LENGTH=16 * 1024,
)

# Definisi situs: key -> (label, nama_method, tipe)
SITES = [
    ('detik',    'Detik.com',        'scrape_detik',    'statis'),
    ('kompas',   'Kompas.com',       'scrape_kompas',   'statis'),
    ('viva',     'Viva.co.id',       'scrape_viva',     'statis'),
    ('antara',   'AntaraNews.com',   'scrape_antara',   'statis'),
    ('cnn',      'CNNIndonesia.com', 'scrape_cnn',      'browser'),
    ('liputan6', 'Liputan6.com',     'scrape_liputan6', 'browser'),
    ('tempo',    'Tempo.co',         'scrape_tempo',    'browser'),
    ('google_news', 'Google News · berbagai media', 'scrape_google_news', 'aggregator'),
]


@app.after_request
def _security_headers(response):
    """Apply safe browser defaults without preventing external article links."""
    response.headers.setdefault('Content-Security-Policy',
                                "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                                "img-src 'self' data:; connect-src 'self'; base-uri 'self'; "
                                "form-action 'self'; frame-ancestors 'none'")
    response.headers.setdefault('X-Content-Type-Options', 'nosniff')
    response.headers.setdefault('Referrer-Policy', 'strict-origin-when-cross-origin')
    response.headers.setdefault('X-Frame-Options', 'DENY')
    if request.endpoint != 'static':
        response.headers.setdefault('Cache-Control', 'no-store')
    if app.config['SESSION_COOKIE_SECURE']:
        response.headers.setdefault('Strict-Transport-Security', 'max-age=31536000; includeSubDomains')
    return response


@app.route('/favicon.ico')
def favicon():
    """Serve the app's ICO favicon at the conventional browser path."""
    return send_from_directory(app.static_folder, 'images/favicon.ico', mimetype='image/vnd.microsoft.icon')


def _cached_result():
    """Return this browser's latest result, discarding expired server-side data."""
    now = time.time()
    for key, value in list(RESULT_CACHE.items()):
        if now - value["created_at"] > RESULT_CACHE_TTL:
            RESULT_CACHE.pop(key, None)
    result_id = session.get("result_id")
    return RESULT_CACHE.get(result_id)


def _write_metadata(session_id, payload):
    """Persist a job/result so a browser refresh can recover its state."""
    session_dir = OUTPUT_DIR / session_id
    session_dir.mkdir(parents=True, exist_ok=True)
    temporary = session_dir / "metadata.tmp"
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    temporary.replace(session_dir / "metadata.json")


def _active_job():
    """Return the current browser's job, including one that survived a refresh."""
    session_id = session.get("active_session_id")
    if not session_id:
        return None
    metadata_path = OUTPUT_DIR / session_id / "metadata.json"
    try:
        with metadata_path.open(encoding="utf-8") as handle:
            job = json.load(handle)
    except (OSError, json.JSONDecodeError):
        session.pop("active_session_id", None)
        return None
    # Threads are process-local. A persisted running job after a server restart
    # cannot progress, so surface an honest terminal state instead of polling forever.
    if job.get('status') == 'running':
        with JOB_LOCK:
            if job.get('session_id') not in JOBS:
                job.update({'status': 'interrupted',
                            'error': 'Server dihentikan atau dimulai ulang saat scraping berjalan.'})
                job.get('progress', {})['current'] = None
                _write_metadata(job['session_id'], job)
    return job


def _csrf_token():
    """Create a per-browser token for state-changing history actions."""
    return session.setdefault("csrf_token", secrets.token_urlsafe(32))


def _owner_id():
    """Return the opaque browser identifier used to isolate saved searches."""
    return session.setdefault("owner_id", secrets.token_urlsafe(32))


def _require_csrf():
    token = request.form.get("csrf_token", "")
    expected = session.get("csrf_token")
    if not token or not expected or not hmac.compare_digest(token, expected):
        abort(400, "Permintaan tidak valid. Muat ulang halaman lalu coba lagi.")


def _history_entries(owner_id=None):
    """Daftar sesi tersimpan, terbaru terlebih dahulu. Folder/file lama diabaikan."""
    _remove_expired_sessions()
    entries = []
    if not OUTPUT_DIR.is_dir():
        return entries
    for folder in OUTPUT_DIR.iterdir():
        metadata_path = folder / "metadata.json"
        if not folder.is_dir() or not metadata_path.is_file():
            continue
        try:
            with metadata_path.open(encoding="utf-8") as handle:
                item = json.load(handle)
            if (item.get("session_id") == folder.name and item.get("status") == "completed"
                    and (owner_id is None or hmac.compare_digest(item.get("owner_id", ""), owner_id))):
                entries.append(item)
        except (OSError, json.JSONDecodeError):
            continue
    return sorted(entries, key=lambda item: item.get("scraped_at", ""), reverse=True)


def _remove_expired_sessions():
    """Hapus sesi selesai yang telah disimpan lebih dari 30 hari."""
    if not OUTPUT_DIR.is_dir():
        return
    cutoff = time.time() - HISTORY_RETENTION_SECONDS
    for folder in OUTPUT_DIR.iterdir():
        metadata_path = folder / "metadata.json"
        if not folder.is_dir() or not metadata_path.is_file():
            continue
        try:
            with metadata_path.open(encoding="utf-8") as handle:
                item = json.load(handle)
            created_at = float(item.get("created_at", 0))
        except (OSError, ValueError, TypeError, json.JSONDecodeError):
            continue
        if (item.get("session_id") == folder.name and item.get("status") != "running"
                and created_at < cutoff):
            shutil.rmtree(folder, ignore_errors=True)


def _read_session(session_id, require_owner=True):
    if not re.fullmatch(r"[\w-]+", session_id):
        abort(404)
    metadata_path = OUTPUT_DIR / session_id / "metadata.json"
    try:
        with metadata_path.open(encoding="utf-8") as handle:
            result = json.load(handle)
    except (OSError, json.JSONDecodeError):
        abort(404)
    if result.get("session_id") != session_id:
        abort(404)
    if require_owner and not hmac.compare_digest(result.get("owner_id", ""), _owner_id()):
        abort(404)
    return result


def _source_health(history):
    """Ringkas reliabilitas sumber dari maksimal 20 sesi terakhir yang tersimpan."""
    labels = {key: label for key, label, _method, _type in SITES}
    health = {key: {'key': key, 'label': label, 'attempts': 0, 'completed': 0,
                    'empty': 0, 'failed': 0, 'fallbacks': 0, 'articles': 0, 'total_seconds': 0}
              for key, label in labels.items()}
    for entry in history[:20]:
        for key, source in entry.get('sources', {}).items():
            if key not in health:
                continue
            item = health[key]
            item['attempts'] += 1
            status = source.get('status')
            if status in ('completed', 'empty', 'failed'):
                item[status] += 1
            item['articles'] += int(source.get('articles') or 0)
            item['fallbacks'] += source.get('retrieved_via') == 'google_news_fallback'
            item['total_seconds'] += float(source.get('duration_seconds') or 0)
    entries = [item for item in health.values() if item['attempts']]
    for item in entries:
        item['average_seconds'] = round(item['total_seconds'] / item['attempts'], 1)
    return entries


def _new_session_id(keyword, now):
    """Create a readable, collision-resistant identifier for a result folder."""
    # Folder names must remain portable even if a query contains long Unicode text.
    safe_prefix = re.sub(r'[^A-Za-z0-9_-]+', '_', keyword).strip('_')[:40] or 'hasil'
    return f"{safe_prefix}_{now.strftime('%Y%m%d_%H%M%S_%f')}_{secrets.token_urlsafe(9)}"


def _result_metrics(results):
    """Return compact, presentation-ready indicators for a result set."""
    total = len(results)
    methods = {'portal': 0, 'google_news': 0, 'google_news_fallback': 0}
    for article in results:
        methods[article.get('retrieved_via', 'portal')] = methods.get(article.get('retrieved_via', 'portal'), 0) + 1
    return {
        'total': total,
        'dated': sum(article.get('date') not in (None, '', 'N/A') for article in results),
        'sources': len({article.get('platform') for article in results if article.get('platform')}),
        'direct': methods['portal'], 'google_news': methods['google_news'],
        'fallback': methods['google_news_fallback'],
    }


def _render_index(result=None, history_view=False, job=None):
    history = _history_entries(_owner_id())
    source_health = _source_health(history)
    csrf_token = _csrf_token()
    if result:
        return render_template("index.html", sites=SITES, selected=set(result["selected"]),
                               did_run=True, form=result["form"], results=result["results"],
                               per_platform=result.get("per_platform", {}), csv_name=result.get("csv_name"),
                               xlsx_name=result.get("xlsx_name"), json_name=result.get('json_name'), session_id=result["session_id"],
                               scraped_at=result["scraped_at"], history=history,
                               history_view=history_view, csrf_token=csrf_token,
                               sources=result.get('sources', {}), source_health=source_health,
                               partial=result.get('partial', False),
                               result_metrics=_result_metrics(result['results']))
    draft = session.pop("search_draft", None) or {}
    default_selected = {'detik', 'kompas', 'viva', 'antara'}
    selected = set(draft.pop("selected", default_selected))
    return render_template("index.html", sites=SITES, selected=selected,
                           did_run=False, form=draft, results=[], per_platform={},
                           csv_name=None, xlsx_name=None, json_name=None, history=history, history_view=False,
                           csrf_token=csrf_token, job=job, source_health=source_health, partial=False)


@app.route('/')
def index():
    if request.args.get('new') == '1':
        session.pop('result_id', None)
        session.pop('active_session_id', None)
        return redirect(url_for('index'))
    active_job = _active_job()
    if active_job:
        if active_job.get("status") == "completed":
            return _render_index(active_job)
        return _render_index(job=active_job)
    return _render_index(_cached_result())


@app.get('/api/source-health')
def source_health_api():
    """Expose local source reliability metrics for lightweight automation."""
    history = _history_entries()
    return jsonify({
        'generated_at': datetime.now(ZoneInfo('Asia/Jakarta')).isoformat(),
        'completed_sessions': len(history),
        'sources': _source_health(history),
    })


@app.route('/scrape', methods=['GET', 'POST'])
def scrape():
    if request.method == 'GET':
        return redirect(url_for('index'))
    _require_csrf()

    keyword = (request.form.get('keyword') or '').strip()
    selected = set(request.form.getlist('site')) & {site[0] for site in SITES}
    if not keyword:
        abort(400, "Kata kunci wajib diisi.")
    if not selected:
        abort(400, "Pilih minimal satu sumber berita.")
    try:
        start_date = datetime.strptime(request.form['start_date'], '%Y-%m-%d').date()
        end_date = datetime.strptime(request.form['end_date'], '%Y-%m-%d').date()
    except (ValueError, KeyError):
        abort(400, "Format tanggal tidak valid.")
    if start_date > end_date:
        abort(400, "Tanggal mulai tidak boleh melewati tanggal akhir.")
    try:
        max_articles = max(1, min(200, int(request.form.get('max_articles', 5))))
    except ValueError:
        max_articles = 5

    now = datetime.now(ZoneInfo("Asia/Jakarta"))
    session_id = _new_session_id(keyword, now)
    owner_id = _owner_id()
    form = {'keyword': keyword, 'start_date': str(start_date),
            'end_date': str(end_date), 'max_articles': max_articles,
            'require_known_dates': request.form.get('require_known_dates') == '1'}
    sources = {
        key: {'label': label, 'type': tipe, 'status': 'pending', 'articles': 0, 'retrieved_via': None}
        for key, label, _method, tipe in SITES if key in selected
    }
    job = {
        "session_id": session_id, "status": "running", "created_at": time.time(),
        "owner_id": owner_id,
        "selected": list(selected), "form": form, "results": [], "per_platform": {},
        "csv_name": None, "xlsx_name": None,
        "json_name": None,
        "scraped_at": now.strftime('%Y-%m-%d %H:%M:%S WIB'),
        "progress": {"completed": 0, "total": len(selected), "current": None},
        "sources": sources, "cancel_requested": False,
    }
    with JOB_LOCK:
        active_jobs = [item for item in JOBS.values() if item.get('status') == 'running']
        if len(active_jobs) >= MAX_CONCURRENT_JOBS:
            abort(429, "Server sedang memproses jumlah scraping maksimum. Coba lagi sebentar.")
        if any(item.get('status') == 'running' and item.get('owner_id') == owner_id for item in active_jobs):
            abort(409, "Selesaikan atau batalkan scraping Anda yang sedang berjalan terlebih dahulu.")
        _write_metadata(session_id, job)
        JOBS[session_id] = job
    session["active_session_id"] = session_id
    thread = threading.Thread(target=_run_scrape_job,
                              args=(session_id, keyword, start_date, end_date, max_articles),
                              daemon=True)
    thread.start()
    return redirect(url_for("index"))


def _run_scrape_job(session_id, keyword, start_date, end_date, max_articles):
    """Run independently from the HTTP request so a refresh cannot cancel it."""
    scraper = OnlineMediaScraper()
    job = None
    try:
        with JOB_LOCK:
            job = JOBS.get(session_id)
            if not job:
                return
            scraper.require_known_dates = bool(job['form'].get('require_known_dates'))

        def should_stop():
            with JOB_LOCK:
                current = JOBS.get(session_id)
                return (not current or current.get('cancel_requested') or
                        time.time() - current.get('created_at', time.time()) >= MAX_JOB_SECONDS)

        scraper.should_stop = should_stop
        for key, label, method_name, _tipe in SITES:
            should_finish_partial = False
            with JOB_LOCK:
                job = JOBS.get(session_id)
                if not job:
                    return
                if time.time() - job.get('created_at', time.time()) > MAX_JOB_SECONDS:
                    job.update({'cancel_requested': True,
                                'error': 'Batas waktu scraping tercapai; hasil sementara disimpan.'})
                if job.get('cancel_requested'):
                    job['progress']['current'] = None
                    _write_metadata(session_id, job)
                    should_finish_partial = True
                else:
                    selected = set(job["selected"])
                    if key in selected:
                        job["progress"]["current"] = label
                        job['sources'][key]['status'] = 'running'
                        job['sources'][key]['started_at'] = time.time()
                        _write_metadata(session_id, job)
            if should_finish_partial:
                _finish_scrape_job(session_id, scraper, partial=True)
                return
            if key in selected:
                before = len(scraper.data)
                error = None
                try:
                    scraper.active_source = key
                    getattr(scraper, method_name)(keyword, start_date, end_date, max_articles)
                except Exception as exc:
                    # Kegagalan satu portal tidak boleh membatalkan hasil dari portal lain.
                    error = str(exc)
                error = error or scraper.source_errors.get(key)
                with JOB_LOCK:
                    job["progress"]["completed"] += 1
                    job["progress"]["current"] = None
                    source = job['sources'][key]
                    source['articles'] = len(scraper.data) - before
                    source['duration_seconds'] = round(time.time() - source.get('started_at', time.time()), 1)
                    source['status'] = 'failed' if error else ('completed' if source['articles'] else 'empty')
                    if error:
                        source['error'] = error
                    elif any(item.get('retrieved_via') == 'google_news_fallback'
                             for item in scraper.data[before:]):
                        source['retrieved_via'] = 'google_news_fallback'
                    else:
                        source['retrieved_via'] = 'portal'
                    _write_metadata(session_id, job)
        with JOB_LOCK:
            job = JOBS.get(session_id)
            partial = bool(job and job.get('cancel_requested'))
        _finish_scrape_job(session_id, scraper, partial=partial)
    except Exception as error:
        with JOB_LOCK:
            job = JOBS.get(session_id)
            if job:
                job.update({"status": "failed", "error": str(error), "results": []})
                job["progress"]["current"] = None
                _write_metadata(session_id, job)
    finally:
        scraper.close()


def _finish_scrape_job(session_id, scraper, partial=False):
    """Persist all collected articles, including a safe partial result on cancel."""
    with JOB_LOCK:
        job = JOBS.get(session_id)
        if not job:
            return
        for article in scraper.data:
            article['scraped_at'] = job['scraped_at']
        job['progress']['current'] = None
    exported_files = scraper.save_to_csv('hasil', output_dir=str(OUTPUT_DIR / session_id))
    per_platform = {}
    for article in scraper.data:
        per_platform[article['platform']] = per_platform.get(article['platform'], 0) + 1
    with JOB_LOCK:
        job = JOBS.get(session_id)
        if not job:
            return
        job.update({'status': 'completed', 'results': scraper.data, 'per_platform': per_platform,
                    'csv_name': 'hasil.csv' if exported_files['csv'] else None,
                    'xlsx_name': 'hasil.xlsx' if exported_files['xlsx'] else None,
                    'json_name': 'hasil.json' if exported_files['json'] else None,
                    'partial': partial})
        _write_metadata(session_id, job)


@app.route('/scrape-status/<session_id>')
def scrape_status(session_id):
    if session_id != session.get("active_session_id"):
        abort(404)
    job = _active_job()
    if not job:
        abort(404)
    return jsonify({"status": job.get("status"), "progress": job.get("progress", {}),
                    "sources": job.get('sources', {}), "error": job.get("error")})


@app.post('/scrape-cancel/<session_id>')
def cancel_scrape(session_id):
    _require_csrf()
    if session_id != session.get('active_session_id'):
        abort(404)
    with JOB_LOCK:
        job = JOBS.get(session_id)
        if not job or job.get('status') != 'running':
            abort(409)
        job['cancel_requested'] = True
        _write_metadata(session_id, job)
    return redirect(url_for('index'))


@app.route('/history/<session_id>')
def history_detail(session_id):
    return _render_index(_read_session(session_id), history_view=True)


@app.post('/history/<session_id>/rerun')
def rerun_history(session_id):
    """Prefill a new search from an archived session without changing the archive."""
    _require_csrf()
    result = _read_session(session_id)
    session["search_draft"] = {**result["form"], "selected": result["selected"]}
    session.pop('result_id', None)
    session.pop('active_session_id', None)
    return redirect(url_for('index'))


@app.post('/history/<session_id>/delete')
def delete_history(session_id):
    """Remove one complete archived session, including its exported files."""
    _require_csrf()
    result = _read_session(session_id)  # validates ownership and confirms it exists
    if result.get('status') != 'completed':
        abort(409)
    shutil.rmtree(OUTPUT_DIR / session_id)
    for result_id, result in list(RESULT_CACHE.items()):
        if result.get("session_id") == session_id:
            RESULT_CACHE.pop(result_id, None)
    if _cached_result() is None:
        session.pop('result_id', None)
    if session.get('active_session_id') == session_id:
        session.pop('active_session_id', None)
    return redirect(url_for('index'))


@app.route('/download/<session_id>/<filename>')
def download(session_id, filename):
    _read_session(session_id)
    if filename not in {'hasil.csv', 'hasil.xlsx', 'hasil.json'}:
        abort(404)
    return send_from_directory(OUTPUT_DIR / session_id, filename, as_attachment=True)


