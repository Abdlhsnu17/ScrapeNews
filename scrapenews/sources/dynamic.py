"""Scraper sumber JavaScript dan fallback Google News RSS."""

import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

import requests

from ..dates import parse_tanggal_id


class DynamicSourceMixin:
    def _get_driver(self):
        if getattr(self, '_selenium_failed', False):
            return None
        if getattr(self, '_driver', None) is not None:
            return self._driver
        try:
            from selenium import webdriver
            from selenium.webdriver.chrome.options import Options
            options = Options()
            for argument in ['--headless=new', '--no-sandbox', '--disable-gpu', '--window-size=1280,2500',
                             '--blink-settings=imagesEnabled=false']:
                options.add_argument(argument)
            options.page_load_strategy = 'eager'
            options.add_argument('user-agent=' + self.headers['User-Agent'])
            self._driver = webdriver.Chrome(options=options)
            self._driver.set_page_load_timeout(30)
            return self._driver
        except Exception as error:
            print(f"Selenium/Chrome tidak tersedia ({error}). Situs berbasis JavaScript dilewati.")
            self._selenium_failed = True
            return None

    def close(self):
        driver = getattr(self, '_driver', None)
        if driver:
            try:
                driver.quit()
            except Exception:
                pass
            self._driver = None

    def _scrape_js_site(self, platform, url_template, keyword, start_date, end_date,
                        max_articles, href_regex, pages=3, wait_timeout=12):
        try:
            from selenium.webdriver.common.by import By
            from selenium.webdriver.support.ui import WebDriverWait
        except ImportError:
            print(f"Selenium tidak terpasang; {platform} akan memakai fallback RSS.")
            return 0
        driver = self._get_driver()
        if not driver:
            return 0
        pattern, found = re.compile(href_regex), 0
        for page in range(1, pages + 1):
            if found >= max_articles or self._should_stop():
                break
            try:
                driver.get(url_template.format(kw=urllib.parse.quote(keyword), page=page))
            except Exception as error:
                print(f"Timeout/kesalahan memuat {platform}: {error!r}")
            try:
                WebDriverWait(driver, wait_timeout).until(lambda current: any(
                    pattern.search(anchor.get_attribute('href') or '')
                    for anchor in current.find_elements(By.CSS_SELECTOR, 'a[href]')))
            except Exception:
                pass
            for anchor in driver.find_elements(By.CSS_SELECTOR, 'a[href]'):
                if found >= max_articles or self._should_stop():
                    break
                href, text = anchor.get_attribute('href') or '', (anchor.text or '').strip()
                if not pattern.search(href) or not text:
                    continue
                title = max(text.split('\n'), key=len).strip()
                if len(title) < 15:
                    continue
                article_date = None
                try:
                    value = driver.execute_script(
                        "const a=arguments[0]; const c=a.closest('article') || a.parentElement?.parentElement; "
                        "const t=c?.querySelector('time[datetime], time'); return t?.getAttribute('datetime') || t?.textContent || '';", anchor)
                    if value:
                        try:
                            article_date = datetime.fromisoformat(str(value).replace('Z', '+00:00'))
                            if article_date.tzinfo:
                                article_date = article_date.astimezone(timezone(timedelta(hours=7))).replace(tzinfo=None)
                        except ValueError:
                            article_date = parse_tanggal_id(str(value))
                except Exception:
                    pass
                if self._add_article(platform, title, href, keyword, article_date, start_date, end_date):
                    found += 1
            # A page of newer articles is not evidence that older pages have no
            # matches.  Keep scanning up to the configured limit.
        print(f"Selesai scraping {platform}: {found} artikel ditemukan.")
        return found

    def _scrape_js_or_google(self, platform, template, pattern, domain, keyword, start_date, end_date, max_articles):
        found = self._scrape_js_site(platform, template, keyword, start_date, end_date, max_articles, pattern)
        if not found and not self._should_stop():
            self.scrape_google_news(keyword, start_date, end_date, max_articles, site_domain=domain,
                                    retrieved_via='google_news_fallback')

    def scrape_cnn(self, keyword, start_date, end_date, max_articles=50):
        self._scrape_js_or_google('CNNIndonesia.com', 'https://www.cnnindonesia.com/search/?query={kw}&page={page}',
            r'cnnindonesia\.com/[a-z-]+/\d{14}-', 'cnnindonesia.com', keyword, start_date, end_date, max_articles)

    def scrape_tempo(self, keyword, start_date, end_date, max_articles=50):
        self._scrape_js_or_google('Tempo.co', 'https://www.tempo.co/search?q={kw}&page={page}',
            r'tempo\.co/[^/]+/\d{6,}/', 'tempo.co', keyword, start_date, end_date, max_articles)

    def scrape_liputan6(self, keyword, start_date, end_date, max_articles=50):
        self._scrape_js_or_google('Liputan6.com', 'https://www.liputan6.com/search?q={kw}&page={page}',
            r'liputan6\.com/[^/]+/read/\d+/', 'liputan6.com', keyword, start_date, end_date, max_articles)

    def scrape_google_news(self, keyword, start_date, end_date, max_articles=50, site_domain=None,
                           retrieved_via='google_news'):
        print(f"Scraping Google News untuk keyword: {keyword}")
        filter_ = f" site:{site_domain}" if site_domain else ''
        query = f"{keyword}{filter_} after:{start_date.isoformat()} before:{(end_date + timedelta(days=1)).isoformat()}"
        url = f"https://news.google.com/rss/search?{urllib.parse.urlencode({'q': query, 'hl': 'id', 'gl': 'ID', 'ceid': 'ID:id'})}"
        try:
            response = requests.get(url, headers=self.headers, timeout=20)
            response.raise_for_status()
            root = ElementTree.fromstring(response.content)
        except Exception as error:
            print(f"Google News tidak dapat diakses: {error}")
            self._record_source_error(error)
            return
        found = 0
        for item in root.findall('./channel/item'):
            if found >= max_articles or self._should_stop():
                break
            published = item.findtext('pubDate')
            try:
                article_date = parsedate_to_datetime(published) if published else None
                if article_date and article_date.tzinfo:
                    article_date = article_date.astimezone(timezone(timedelta(hours=7))).replace(tzinfo=None)
            except (TypeError, ValueError, OverflowError):
                article_date = None
            source = item.find('source')
            platform = (source.text or '').strip() if source is not None else 'Google News'
            if self._add_article(platform, (item.findtext('title') or '').strip(), (item.findtext('link') or '').strip(),
                                 keyword, article_date, start_date, end_date, retrieved_via=retrieved_via):
                found += 1
        print(f"Selesai scraping Google News: {found} artikel ditemukan.")
