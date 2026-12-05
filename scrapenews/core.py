"""Logika bersama untuk memvalidasi, menyaring, dan menyimpan artikel."""

import re


class ArticleCollectionMixin:
    STOPWORDS = {
        'di', 'ke', 'dari', 'dan', 'atau', 'yang', 'untuk', 'pada', 'dengan',
        'the', 'a', 'an', 'of', 'in', 'on', 'for', 'to',
    }

    @staticmethod
    def _tokenize(text):
        return [token for token in re.findall(r'\w+', text.lower()) if len(token) > 1]

    def relevance(self, title, keyword):
        title_lower, keyword_lower = title.lower(), keyword.lower().strip()
        if not keyword_lower:
            return 0.0
        if keyword_lower in title_lower:
            return 1.0
        keyword_tokens = [token for token in self._tokenize(keyword) if token not in self.STOPWORDS]
        if not keyword_tokens:
            return 1.0 if keyword_lower in title_lower else None
        title_tokens = set(self._tokenize(title))
        present = [token for token in keyword_tokens if token in title_tokens]
        if len(present) < len(keyword_tokens):
            return None
        return round(0.6 + 0.35 * (len(present) / len(keyword_tokens)), 2)

    @staticmethod
    def _clean_title(title):
        title = re.sub(r'\s+', ' ', title or '').strip()
        title = re.sub(r'^\s*\d+\s*(?:menit|jam|hari|minggu|bulan)\s+lalu\s*', '', title, flags=re.I)
        return title.strip(' -|·••')

    @staticmethod
    def _norm_url(url):
        return url.split('#')[0].rstrip('/').lower()

    def _add_article(self, platform, title, url, keyword, article_date, start_date, end_date):
        title = self._clean_title(title)
        if len(title) < 5 or not url:
            return False
        score = self.relevance(title, keyword)
        if score is None or (article_date is not None and not start_date <= article_date.date() <= end_date):
            return False
        key = self._norm_url(url)
        if key in self.seen_urls:
            return False
        self.seen_urls.add(key)
        self.data.append({
            'platform': platform, 'date': article_date.date().isoformat() if article_date else 'N/A',
            'title': title, 'url': url, 'keyword': keyword, 'relevance': score,
        })
        return True

    def _sort_data(self):
        self.data.sort(key=lambda article: (article['date'] != 'N/A', article['date']), reverse=True)
        self.data.sort(key=lambda article: article.get('relevance', 0), reverse=True)
