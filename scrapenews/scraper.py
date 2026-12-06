"""Facade utama scraper berita.

Implementasi per sumber berada di ``scrapenews.sources``; modul ini sengaja
mempertahankan API lama agar pemanggil CLI dan web tidak perlu berubah.
"""

import os
from datetime import datetime

from .core import ArticleCollectionMixin
from .dates import parse_tanggal_id  # kompatibilitas import lama
from .exporters import ExporterMixin
from .sources.dynamic import DynamicSourceMixin
from .sources.static import StaticSourceMixin


class OnlineMediaScraper(ArticleCollectionMixin, StaticSourceMixin, DynamicSourceMixin, ExporterMixin):
    def __init__(self):
        self.data = []
        project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.output_dir = os.path.join(project_root, "scraped_media_data")
        os.makedirs(self.output_dir, exist_ok=True)
        self.headers = {
            'User-Agent': ('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 '
                           '(KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'),
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
            'Accept-Language': 'en-US,en;q=0.5',
        }
        self.seen_urls = set()
        self.require_known_dates = False
        self.source_errors = {}
        self.active_source = None
        self._driver = None
        self._selenium_failed = False
        self.should_stop = lambda: False


def main():
    keyword = input("Masukkan keyword (contoh: teknologi): ")
    start = input("Masukkan tanggal mulai (YYYY-MM-DD): ")
    end = input("Masukkan tanggal akhir (YYYY-MM-DD): ")
    try:
        if not keyword.strip():
            raise ValueError("Kata kunci wajib diisi.")
        max_articles = int(input("Masukkan jumlah maksimum artikel per situs (default 50): ") or 50)
        if not 1 <= max_articles <= 200:
            raise ValueError("Jumlah artikel harus antara 1 dan 200.")
        start_date = datetime.strptime(start, '%Y-%m-%d').date()
        end_date = datetime.strptime(end, '%Y-%m-%d').date()
        if start_date > end_date:
            print("Tanggal mulai harus sebelum tanggal akhir.")
            return
    except ValueError as error:
        print(error if str(error) else "Format tanggal tidak valid. Gunakan YYYY-MM-DD.")
        return

    scraper = OnlineMediaScraper()
    try:
        for method in ('scrape_detik', 'scrape_kompas', 'scrape_cnn', 'scrape_tempo',
                       'scrape_liputan6', 'scrape_viva', 'scrape_antara', 'scrape_google_news'):
            getattr(scraper, method)(keyword, start_date, end_date, max_articles)
    finally:
        scraper.close()
    scraper.save_to_csv(keyword.replace(' ', '_'))
    if scraper.data:
        print("\nJudul artikel yang ditemukan:")
        for index, article in enumerate(scraper.data, 1):
            print(f"{index}. {article['title']} ({article['platform']})")
    else:
        print(f"\nTidak ada artikel yang ditemukan untuk keyword '{keyword}'.")


if __name__ == "__main__":
    main()
