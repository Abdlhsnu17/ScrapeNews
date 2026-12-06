from datetime import date, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import json
import time
from unittest.mock import Mock, patch

import pandas as pd

from scrapenews.scraper import OnlineMediaScraper
from scrapenews.dates import parse_tanggal_id
from scrapenews.web import _source_health, _result_metrics
import scrapenews.web as web


class ArticleCollectionTests(unittest.TestCase):
    def test_iso_timestamp_is_normalized_to_wib(self):
        self.assertEqual(parse_tanggal_id('2026-01-01T18:30:00Z'), datetime(2026, 1, 2, 1, 30))

    def test_known_date_filter_excludes_undated_article(self):
        scraper = OnlineMediaScraper()
        scraper.require_known_dates = True
        added = scraper._add_article('Contoh', 'Berita ekonomi digital', 'https://example.test/a',
                                    'ekonomi digital', None, date(2026, 1, 1), date(2026, 1, 31))
        self.assertFalse(added)
        self.assertEqual(scraper.data, [])

    def test_article_records_retrieval_origin(self):
        scraper = OnlineMediaScraper()
        added = scraper._add_article('Contoh', 'Berita ekonomi digital', 'https://example.test/a',
                                    'ekonomi digital', datetime(2026, 1, 3),
                                    date(2026, 1, 1), date(2026, 1, 31), 'google_news_fallback')
        self.assertTrue(added)
        self.assertEqual(scraper.data[0]['retrieved_via'], 'google_news_fallback')

    def test_empty_export_has_headers_without_placeholder_row(self):
        scraper = OnlineMediaScraper()
        with TemporaryDirectory() as directory:
            paths = scraper.save_to_csv('hasil', output_dir=directory)
            exported = pd.read_csv(paths['csv'])
        self.assertEqual(len(exported), 0)
        self.assertIn('retrieved_via', exported.columns)

    def test_json_export_preserves_article_metadata(self):
        scraper = OnlineMediaScraper()
        scraper.data = [{'platform': 'Contoh', 'date': '2026-01-03', 'title': 'Artikel',
                         'url': 'https://example.test/a', 'keyword': 'artikel', 'relevance': 1.0,
                         'retrieved_via': 'portal', 'scraped_at': '2026-01-03 10:00:00 WIB'}]
        with TemporaryDirectory() as directory:
            paths = scraper.save_to_csv('hasil', output_dir=directory)
            with open(paths['json'], encoding='utf-8') as handle:
                exported = json.load(handle)
        self.assertEqual(exported[0]['retrieved_via'], 'portal')

    def test_exports_escape_spreadsheet_formula_and_sanitize_filename(self):
        scraper = OnlineMediaScraper()
        scraper.data = [{'platform': 'Contoh', 'date': '2026-01-03', 'title': '=HYPERLINK("bad")',
                         'url': 'https://example.test/a', 'keyword': 'artikel', 'relevance': 1.0,
                         'retrieved_via': 'portal', 'scraped_at': '2026-01-03 10:00:00 WIB'}]
        with TemporaryDirectory() as directory:
            paths = scraper.save_to_csv('../hasil', output_dir=directory)
            exported = pd.read_csv(paths['csv'])
            self.assertEqual(Path(paths['csv']).parent, Path(directory))
        self.assertEqual(exported.iloc[0]['title'], "'=HYPERLINK(\"bad\")")

    def test_source_health_counts_success_failure_and_fallback(self):
        health = _source_health([{
            'sources': {
                'cnn': {'status': 'completed', 'articles': 3, 'retrieved_via': 'google_news_fallback',
                        'duration_seconds': 4.2},
                'detik': {'status': 'failed', 'articles': 0, 'duration_seconds': 1.5},
            }
        }])
        by_key = {item['key']: item for item in health}
        self.assertEqual(by_key['cnn']['completed'], 1)
        self.assertEqual(by_key['cnn']['fallbacks'], 1)
        self.assertEqual(by_key['cnn']['average_seconds'], 4.2)
        self.assertEqual(by_key['detik']['failed'], 1)

    def test_boolean_query_supports_or_phrase_and_exclusion(self):
        scraper = OnlineMediaScraper()
        self.assertIsNotNone(scraper.relevance('Pemerintah bahas ekonomi digital nasional',
                                                '"ekonomi digital" OR teknologi -iklan'))
        self.assertIsNotNone(scraper.relevance('Investasi teknologi meningkat tahun ini',
                                                '"ekonomi digital" OR teknologi -iklan'))
        self.assertIsNone(scraper.relevance('Iklan teknologi terbaru',
                                             '"ekonomi digital" OR teknologi -iklan'))

    def test_tracking_parameters_do_not_create_a_second_article(self):
        scraper = OnlineMediaScraper()
        period_start, period_end = date(2026, 1, 1), date(2026, 1, 31)
        self.assertTrue(scraper._add_article('Contoh', 'Teknologi nasional tumbuh',
                                              'https://example.test/news?id=9&utm_source=feed', 'teknologi',
                                              datetime(2026, 1, 4), period_start, period_end))
        self.assertFalse(scraper._add_article('Contoh', 'Teknologi nasional tumbuh',
                                               'https://example.test/news?id=9&fbclid=tracking', 'teknologi',
                                               datetime(2026, 1, 4), period_start, period_end))

    def test_non_http_url_is_rejected_before_it_reaches_the_ui(self):
        scraper = OnlineMediaScraper()
        self.assertFalse(scraper._add_article('Contoh', 'Teknologi nasional tumbuh',
                                              'javascript:alert(1)', 'teknologi', datetime(2026, 1, 4),
                                              date(2026, 1, 1), date(2026, 1, 31)))

    def test_static_scraper_stops_at_configured_page_limit(self):
        scraper = OnlineMediaScraper()
        def response_for(article_number):
            response = Mock()
            response.raise_for_status.return_value = None
            response.text = (f'<article><h3 class="media__title">Teknologi nasional {article_number}</h3>'
                             f'<a href="https://example.test/article-{article_number}"></a></article>')
            return response
        with patch.object(scraper, 'MAX_SEARCH_PAGES', 2), \
             patch('scrapenews.sources.static.requests.get', side_effect=[response_for(1), response_for(2)]) as get, \
             patch('scrapenews.sources.static.time.sleep'):
            scraper.scrape_detik('teknologi', date(2026, 1, 1), date(2026, 1, 31), max_articles=3)
        # It has fewer results than requested, but cannot request page 3.
        self.assertEqual(get.call_count, 2)

    def test_static_scraper_continues_past_pages_outside_the_date_range(self):
        scraper = OnlineMediaScraper()

        def response_for(article_number, published):
            response = Mock()
            response.raise_for_status.return_value = None
            response.text = (
                f'<article><h3 class="media__title">Teknologi nasional {article_number}</h3>'
                f'<span class="media__date">{published}</span>'
                f'<a href="https://example.test/article-{article_number}"></a></article>'
            )
            return response

        with patch.object(scraper, 'MAX_SEARCH_PAGES', 2), \
             patch('scrapenews.sources.static.requests.get', side_effect=[
                 response_for(1, '1 Januari 2026'), response_for(2, '1 Januari 2021'),
             ]) as get, patch('scrapenews.sources.static.time.sleep'):
            scraper.scrape_detik('teknologi', date(2021, 1, 1), date(2021, 1, 31), max_articles=3)

        self.assertEqual(get.call_count, 2)
        self.assertEqual([article['date'] for article in scraper.data], ['2021-01-01'])

    def test_history_and_download_require_the_owner_browser(self):
        with TemporaryDirectory() as directory:
            previous_output = web.OUTPUT_DIR
            web.OUTPUT_DIR = Path(directory)
            session_id = 'private-session'
            web._write_metadata(session_id, {
                'session_id': session_id, 'owner_id': 'owner-a', 'status': 'completed',
                'created_at': time.time(), 'scraped_at': '2026-01-03 10:00:00 WIB',
                'form': {'keyword': 'rahasia', 'start_date': '2026-01-01', 'end_date': '2026-01-03'},
                'selected': [], 'results': [], 'per_platform': {}, 'sources': {},
                'csv_name': None, 'xlsx_name': None, 'json_name': 'hasil.json',
            })
            (Path(directory) / session_id / 'hasil.json').write_text('[]', encoding='utf-8')
            try:
                owner = web.app.test_client()
                with owner.session_transaction() as browser_session:
                    browser_session['owner_id'] = 'owner-a'
                self.assertEqual(owner.get(f'/history/{session_id}').status_code, 200)

                stranger = web.app.test_client()
                with stranger.session_transaction() as browser_session:
                    browser_session['owner_id'] = 'owner-b'
                self.assertEqual(stranger.get(f'/history/{session_id}').status_code, 404)
                self.assertEqual(stranger.get(f'/download/{session_id}/hasil.json').status_code, 404)
            finally:
                web.OUTPUT_DIR = previous_output

    def test_scrape_rejects_missing_or_empty_csrf_token(self):
        response = web.app.test_client().post('/scrape', data={
            'keyword': 'teknologi', 'start_date': '2026-01-01', 'end_date': '2026-01-02',
            'site': 'detik', 'csrf_token': '',
        })
        self.assertEqual(response.status_code, 400)

    def test_sensitive_pages_have_browser_security_headers(self):
        response = web.app.test_client().get('/')
        self.assertIn("default-src 'self'", response.headers['Content-Security-Policy'])
        self.assertEqual(response.headers['X-Content-Type-Options'], 'nosniff')
        self.assertEqual(response.headers['X-Frame-Options'], 'DENY')
        self.assertEqual(response.headers['Cache-Control'], 'no-store')

    def test_cancelled_job_keeps_partial_export(self):
        scraper = OnlineMediaScraper()
        scraper.data = [{'platform': 'Contoh', 'date': '2026-01-03', 'title': 'Artikel',
                         'url': 'https://example.test/a', 'keyword': 'artikel', 'relevance': 1.0,
                         'retrieved_via': 'portal'}]
        with TemporaryDirectory() as directory:
            previous_output = web.OUTPUT_DIR
            web.OUTPUT_DIR = Path(directory)
            web.JOBS['partial-test'] = {
                'session_id': 'partial-test', 'scraped_at': '2026-01-03 10:00:00 WIB',
                'progress': {'current': 'Contoh'}, 'status': 'running', 'results': [],
                'per_platform': {}, 'csv_name': None, 'xlsx_name': None, 'json_name': None,
            }
            try:
                web._finish_scrape_job('partial-test', scraper, partial=True)
                self.assertTrue(web.JOBS['partial-test']['partial'])
                self.assertEqual(web.JOBS['partial-test']['results'][0]['scraped_at'], '2026-01-03 10:00:00 WIB')
                self.assertTrue((Path(directory) / 'partial-test' / 'hasil.json').is_file())
            finally:
                web.JOBS.pop('partial-test', None)
                web.OUTPUT_DIR = previous_output

    def test_orphaned_running_job_is_marked_interrupted(self):
        with TemporaryDirectory() as directory:
            previous_output = web.OUTPUT_DIR
            web.OUTPUT_DIR = Path(directory)
            session_id = 'orphaned-job'
            web._write_metadata(session_id, {
                'session_id': session_id, 'status': 'running', 'progress': {'current': 'Detik.com'},
            })
            try:
                with web.app.test_request_context('/'):
                    from flask import session
                    session['active_session_id'] = session_id
                    job = web._active_job()
                self.assertEqual(job['status'], 'interrupted')
                self.assertIsNone(job['progress']['current'])
            finally:
                web.OUTPUT_DIR = previous_output

    def test_session_id_is_readable_and_has_random_component(self):
        now = datetime(2026, 1, 3, 10, 20, 30, 123456)
        first = web._new_session_id('Ekonomi digital!', now)
        second = web._new_session_id('Ekonomi digital!', now)
        self.assertRegex(first, r'^Ekonomi_digital_20260103_102030_123456_[\w-]+$')
        self.assertNotEqual(first, second)

    def test_result_metrics_describe_date_and_collection_quality(self):
        metrics = _result_metrics([
            {'platform': 'Detik.com', 'date': '2026-01-02', 'retrieved_via': 'portal'},
            {'platform': 'Kompas.com', 'date': 'N/A', 'retrieved_via': 'google_news_fallback'},
        ])
        self.assertEqual(metrics, {'total': 2, 'dated': 1, 'sources': 2, 'direct': 1,
                                   'google_news': 0, 'fallback': 1})

    def test_source_error_is_associated_with_active_source(self):
        scraper = OnlineMediaScraper()
        scraper.active_source = 'detik'
        scraper._record_source_error(RuntimeError('timeout'))
        self.assertEqual(scraper.source_errors, {'detik': 'timeout'})

    def test_job_continues_when_one_source_raises(self):
        class FakeScraper:
            def __init__(self):
                self.data = []
                self.source_errors = {}
                self.require_known_dates = False
                self.active_source = None

            def broken(self, *_args):
                raise RuntimeError('portal unavailable')

            def working(self, *_args):
                self.data.append({'platform': 'Working', 'date': '2026-01-03', 'title': 'Artikel',
                                  'url': 'https://example.test/a', 'keyword': 'artikel',
                                  'relevance': 1.0, 'retrieved_via': 'portal'})

            def save_to_csv(self, *_args, **_kwargs):
                return {'csv': None, 'xlsx': None, 'json': None}

            def close(self):
                pass

        with TemporaryDirectory() as directory:
            previous_output, previous_sites = web.OUTPUT_DIR, web.SITES
            web.OUTPUT_DIR = Path(directory)
            web.SITES = [('broken', 'Broken', 'broken', 'statis'),
                         ('working', 'Working', 'working', 'statis')]
            web.JOBS['mixed-job'] = {
                'session_id': 'mixed-job', 'status': 'running', 'selected': ['broken', 'working'],
                'form': {'require_known_dates': False}, 'scraped_at': '2026-01-03 10:00:00 WIB',
                'progress': {'completed': 0, 'total': 2, 'current': None}, 'results': [],
                'per_platform': {}, 'csv_name': None, 'xlsx_name': None, 'json_name': None,
                'sources': {'broken': {'label': 'Broken', 'status': 'pending', 'articles': 0},
                            'working': {'label': 'Working', 'status': 'pending', 'articles': 0}},
                'cancel_requested': False,
            }
            try:
                with patch.object(web, 'OnlineMediaScraper', FakeScraper):
                    web._run_scrape_job('mixed-job', 'artikel', date(2026, 1, 1), date(2026, 1, 31), 5)
                job = web.JOBS['mixed-job']
                self.assertEqual(job['status'], 'completed')
                self.assertEqual(job['sources']['broken']['status'], 'failed')
                self.assertEqual(job['sources']['working']['status'], 'completed')
                self.assertEqual(len(job['results']), 1)
            finally:
                web.JOBS.pop('mixed-job', None)
                web.OUTPUT_DIR, web.SITES = previous_output, previous_sites

    def test_source_health_api_returns_local_history_summary(self):
        with TemporaryDirectory() as directory:
            previous_output = web.OUTPUT_DIR
            web.OUTPUT_DIR = Path(directory)
            web._write_metadata('health-session', {
                'session_id': 'health-session', 'status': 'completed', 'scraped_at': '2026-01-03 10:00:00 WIB',
                'created_at': time.time(),
                'sources': {'detik': {'status': 'completed', 'articles': 2, 'duration_seconds': 1.2}},
            })
            try:
                response = web.app.test_client().get('/api/source-health')
                payload = response.get_json()
                self.assertEqual(response.status_code, 200)
                self.assertEqual(payload['completed_sessions'], 1)
                self.assertEqual(payload['sources'][0]['key'], 'detik')
            finally:
                web.OUTPUT_DIR = previous_output


if __name__ == '__main__':
    unittest.main()
