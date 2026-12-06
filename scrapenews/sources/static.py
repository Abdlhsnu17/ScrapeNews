"""Scraper sumber yang dapat dibaca langsung dengan requests + BeautifulSoup."""

import random
import time
import urllib.parse

import requests
from bs4 import BeautifulSoup
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..dates import parse_tanggal_id


class StaticSourceMixin:
    MAX_SEARCH_PAGES = 20

    def scrape_detik(self, keyword, start_date, end_date, max_articles=50):
        print(f"Scraping Detik.com untuk keyword: {keyword}")
        found, page = 0, 1
        while found < max_articles and page <= self.MAX_SEARCH_PAGES and not self._should_stop():
            url = f"https://www.detik.com/search/searchall?query={urllib.parse.quote(keyword)}&page={page}&result_type=relevansi"
            try:
                response = requests.get(url, headers=self.headers, timeout=10)
                response.raise_for_status()
                articles = BeautifulSoup(response.text, 'html.parser').find_all('article')
            except Exception as error:
                print(f"Error saat scraping Detik.com: {error}")
                self._record_source_error(error)
                break
            if not articles:
                break
            page_new = 0
            for article in articles:
                if self._should_stop():
                    break
                title_tag = article.find('h3', class_='media__title') or article.find('h3', class_='dtr-ttl')
                date_tag = article.find('span', class_='media__date') or article.find('div', class_='media__date')
                link_tag = article.find('a', href=True)
                if not (title_tag and link_tag):
                    continue
                inner = date_tag.find('span') if date_tag else None
                date_text = inner.get('title', inner.text) if inner else (date_tag.text if date_tag else '')
                if self._add_article('Detik.com', title_tag.get_text(strip=True), link_tag['href'], keyword,
                                     parse_tanggal_id(date_text), start_date, end_date):
                    found += 1
                    page_new += 1
                    if found >= max_articles:
                        break
            if not page_new:
                break
            page += 1
            time.sleep(random.uniform(1, 3))
        print(f"Selesai scraping Detik.com: {found} artikel ditemukan.")

    def scrape_kompas(self, keyword, start_date, end_date, max_articles=50):
        print(f"Scraping Kompas.com untuk keyword: {keyword}")
        found, page = 0, 1
        session = requests.Session()
        session.mount('https://', HTTPAdapter(max_retries=Retry(total=3, backoff_factor=1,
                      status_forcelist=[429, 500, 502, 503, 504])))
        while found < max_articles and page <= self.MAX_SEARCH_PAGES and not self._should_stop():
            url = f"https://search.kompas.com/search?q={urllib.parse.quote(keyword)}&page={page}"
            try:
                response = session.get(url, headers=self.headers, timeout=15)
                response.raise_for_status()
                soup = BeautifulSoup(response.text, 'html.parser')
                articles = soup.find_all('div', class_='articleItem') or soup.find_all('div', class_='article__item')
            except Exception as error:
                print(f"Error saat scraping Kompas.com: {error}")
                self._record_source_error(error)
                break
            if not articles:
                break
            page_new = 0
            for article in articles:
                if self._should_stop():
                    break
                title = article.find('h2', class_='articleTitle') or article.find('h3', class_='article__title')
                date = article.find('div', class_='articlePost-date') or article.find('div', class_='article__date')
                link = (article.find('a', class_='article-link', href=True) or
                        article.find('a', class_='article__link', href=True) or article.find('a', href=True))
                if title and link and self._add_article('Kompas.com', title.get_text(strip=True), link['href'], keyword,
                                                         parse_tanggal_id(date.get_text(strip=True)) if date else None,
                                                         start_date, end_date):
                    found += 1
                    page_new += 1
                    if found >= max_articles:
                        break
            if not page_new:
                break
            page += 1
            time.sleep(random.uniform(1, 3))
        print(f"Selesai scraping Kompas.com: {found} artikel ditemukan.")

    def _scrape_card_site(self, platform, url_template, row_selector, title_selector, date_selector,
                           keyword, start_date, end_date, max_articles, base_url=None):
        print(f"Scraping {platform} untuk keyword: {keyword}")
        found = 0
        for page in range(1, min(5, self.MAX_SEARCH_PAGES) + 1):
            if found >= max_articles or self._should_stop():
                break
            try:
                response = requests.get(url_template.format(kw=urllib.parse.quote(keyword), page=page),
                                        headers=self.headers, timeout=15)
                response.raise_for_status()
            except Exception as error:
                print(f"Error saat scraping {platform}: {error}")
                self._record_source_error(error)
                break
            rows = BeautifulSoup(response.text, 'html.parser').select(row_selector)
            if not rows:
                break
            page_new = 0
            for row in rows:
                if self._should_stop():
                    break
                title = row.select_one(title_selector)
                link = title if title and title.name == 'a' else row.find('a', href=True)
                if not (title and link):
                    continue
                href = link.get('href', '')
                if base_url and href and not href.startswith('http'):
                    href = f"{base_url}{href}"
                date = row.select_one(date_selector) if date_selector else None
                if self._add_article(platform, title.get_text(strip=True), href, keyword,
                                     parse_tanggal_id(date.get_text(' ', strip=True)) if date else None,
                                     start_date, end_date):
                    found += 1
                    page_new += 1
                    if found >= max_articles:
                        break
            if not page_new:
                break
            time.sleep(random.uniform(1, 3))
        print(f"Selesai scraping {platform}: {found} artikel ditemukan.")

    def scrape_viva(self, keyword, start_date, end_date, max_articles=50):
        return self._scrape_card_site('Viva.co.id', 'https://www.viva.co.id/search?q={kw}&page={page}',
            'div.article-list-row', 'a.article-list-title', '.article-list-date', keyword, start_date, end_date, max_articles)

    def scrape_antara(self, keyword, start_date, end_date, max_articles=50):
        return self._scrape_card_site('AntaraNews.com', 'https://www.antaranews.com/search?q={kw}&page={page}',
            'div.card__post', '.card__post__title', '.card__post__author-info', keyword, start_date, end_date,
            max_articles, base_url='https://www.antaranews.com')
