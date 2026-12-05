"""
Web UI untuk Scraper Berita Online Indonesia.
Jalankan:  python app.py   lalu buka http://127.0.0.1:5050
"""
from flask import Flask, request, render_template, send_from_directory, abort, redirect, url_for, session
from datetime import datetime
import hmac
import os
import re
import json
import secrets
import shutil
import time
from pathlib import Path
from zoneinfo import ZoneInfo

from .scraper import OnlineMediaScraper

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = PROJECT_ROOT / "scraped_media_data"
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("FLASK_SECRET_KEY") or secrets.token_hex(32)
RESULT_CACHE = {}
RESULT_CACHE_TTL = 60 * 60 * 24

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


def _cached_result():
    """Return this browser's latest result, discarding expired server-side data."""
    now = time.time()
    for key, value in list(RESULT_CACHE.items()):
        if now - value["created_at"] > RESULT_CACHE_TTL:
            RESULT_CACHE.pop(key, None)
    result_id = session.get("result_id")
    return RESULT_CACHE.get(result_id)


def _csrf_token():
    """Create a per-browser token for state-changing history actions."""
    return session.setdefault("csrf_token", secrets.token_urlsafe(32))


def _require_csrf():
    token = request.form.get("csrf_token", "")
    if not hmac.compare_digest(token, session.get("csrf_token", "")):
        abort(400, "Permintaan tidak valid. Muat ulang halaman lalu coba lagi.")


def _history_entries():
    """Daftar sesi tersimpan, terbaru terlebih dahulu. Folder/file lama diabaikan."""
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
            if item.get("session_id") == folder.name:
                entries.append(item)
        except (OSError, json.JSONDecodeError):
            continue
    return sorted(entries, key=lambda item: item.get("scraped_at", ""), reverse=True)


def _read_session(session_id):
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
    return result


def _render_index(result=None, history_view=False):
    history = _history_entries()
    csrf_token = _csrf_token()
    if result:
        return render_template("index.html", sites=SITES, selected=set(result["selected"]),
                               did_run=True, form=result["form"], results=result["results"],
                               per_platform=result["per_platform"], csv_name=result["csv_name"],
                               xlsx_name=result["xlsx_name"], session_id=result["session_id"],
                               scraped_at=result["scraped_at"], history=history,
                               history_view=history_view, csrf_token=csrf_token)
    draft = session.pop("search_draft", None) or {}
    default_selected = {'detik', 'kompas', 'viva', 'antara'}
    selected = set(draft.pop("selected", default_selected))
    return render_template("index.html", sites=SITES, selected=selected,
                           did_run=False, form=draft, results=[], per_platform={},
                           csv_name=None, xlsx_name=None, history=history, history_view=False,
                           csrf_token=csrf_token)


@app.route('/')
def index():
    if request.args.get('new') == '1':
        session.pop('result_id', None)
        return redirect(url_for('index'))
    return _render_index(_cached_result())


@app.route('/scrape', methods=['GET', 'POST'])
def scrape():
    if request.method == 'GET':
        return redirect(url_for('index'))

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

    scraper = OnlineMediaScraper()
    try:
        for key, label, method_name, _tipe in SITES:
            if key in selected:
                getattr(scraper, method_name)(keyword, start_date, end_date, max_articles)
    finally:
        scraper.close()

    safe_prefix = re.sub(r'[^\w-]+', '_', keyword, flags=re.UNICODE).strip('_')[:60] or 'hasil'
    now = datetime.now(ZoneInfo("Asia/Jakarta"))
    scraped_at = now.strftime('%Y-%m-%d %H:%M:%S WIB')
    session_id = f"{safe_prefix}_{now.strftime('%Y%m%d_%H%M%S_%f')}"
    session_dir = OUTPUT_DIR / session_id
    session_dir.mkdir(parents=True, exist_ok=False)
    for article in scraper.data:
        article['scraped_at'] = scraped_at
    exported_files = scraper.save_to_csv("hasil", output_dir=str(session_dir))

    per_platform = {}
    for a in scraper.data:
        per_platform[a['platform']] = per_platform.get(a['platform'], 0) + 1

    form = {'keyword': keyword, 'start_date': str(start_date),
            'end_date': str(end_date), 'max_articles': max_articles}
    result_id = secrets.token_urlsafe(24)
    RESULT_CACHE[result_id] = {
        "created_at": time.time(), "selected": list(selected), "form": form,
        "results": scraper.data, "per_platform": per_platform,
        "csv_name": "hasil.csv" if exported_files["csv"] else None,
        "xlsx_name": "hasil.xlsx" if exported_files["xlsx"] else None,
        "session_id": session_id, "scraped_at": scraped_at,
    }
    with (session_dir / "metadata.json").open("w", encoding="utf-8") as handle:
        json.dump(RESULT_CACHE[result_id], handle, ensure_ascii=False, indent=2)
    session["result_id"] = result_id
    return redirect(url_for("index"))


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
    return redirect(url_for('index'))


@app.post('/history/<session_id>/delete')
def delete_history(session_id):
    """Remove one complete archived session, including its exported files."""
    _require_csrf()
    _read_session(session_id)  # validates the identifier and confirms it exists
    shutil.rmtree(OUTPUT_DIR / session_id)
    for result_id, result in list(RESULT_CACHE.items()):
        if result.get("session_id") == session_id:
            RESULT_CACHE.pop(result_id, None)
    if _cached_result() is None:
        session.pop('result_id', None)
    return redirect(url_for('index'))


@app.route('/download/<session_id>/<filename>')
def download(session_id, filename):
    _read_session(session_id)
    if filename not in {'hasil.csv', 'hasil.xlsx'}:
        abort(404)
    return send_from_directory(OUTPUT_DIR / session_id, filename, as_attachment=True)


