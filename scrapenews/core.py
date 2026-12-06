"""Logika bersama untuk memvalidasi, menyaring, dan menyimpan artikel."""

import re
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


class ArticleCollectionMixin:
    STOPWORDS = {
        'di', 'ke', 'dari', 'dan', 'atau', 'yang', 'untuk', 'pada', 'dengan',
        'the', 'a', 'an', 'of', 'in', 'on', 'for', 'to',
    }

    def _record_source_error(self, error, source=None):
        """Keep an operational error for the job UI without aborting other sources."""
        key = source or getattr(self, 'active_source', None)
        if key:
            self.source_errors[key] = str(error)

    def _should_stop(self):
        """Allow the web worker to stop politely between network/page operations."""
        callback = getattr(self, 'should_stop', None)
        try:
            return bool(callback and callback())
        except Exception:
            return False

    @staticmethod
    def _tokenize(text):
        return [token for token in re.findall(r'\w+', text.lower()) if len(token) > 1]

    @staticmethod
    def _query_groups(keyword):
        """Parse a small, explicit query language without changing ordinary searches.

        ``ekonomi digital`` means both terms, ``ekonomi OR teknologi`` means
        either branch, quoted text is a phrase, and ``-iklan`` excludes a term.
        """
        groups, current = [], []
        for part in re.findall(r'"[^"]+"|\S+', keyword.lower()):
            if part == 'or':
                if current:
                    groups.append(current)
                    current = []
                continue
            excluded = part.startswith('-') and len(part) > 1
            value = part[1:] if excluded else part
            phrase = value.startswith('"') and value.endswith('"')
            value = value.strip('"')
            if value:
                current.append((value, excluded, phrase))
        if current:
            groups.append(current)
        return groups

    def relevance(self, title, keyword):
        title_lower, keyword_lower = title.lower(), keyword.lower().strip()
        if not keyword_lower:
            return 0.0
        if keyword_lower in title_lower:
            return 1.0
        title_tokens = set(self._tokenize(title))
        scores = []
        for group in self._query_groups(keyword):
            positives = []
            group_matches = True
            for value, excluded, phrase in group:
                matches = value in title_lower if phrase else value in title_tokens
                if excluded and matches:
                    group_matches = False
                    break
                if not excluded:
                    positives.append(matches)
            if group_matches and positives and all(positives):
                # A complete branch is relevant; a phrase has slightly higher confidence.
                scores.append(0.95 if any(phrase for _value, excluded, phrase in group if not excluded) else 0.9)
        return max(scores, default=None)

    @staticmethod
    def _clean_title(title):
        title = re.sub(r'\s+', ' ', title or '').strip()
        title = re.sub(r'^\s*\d+\s*(?:menit|jam|hari|minggu|bulan)\s+lalu\s*', '', title, flags=re.I)
        return title.strip(' -|·••')

    @staticmethod
    def _norm_url(url):
        """Normalize URLs while preserving content-defining query parameters.

        News aggregators often attach ``utm_*``/click identifiers; those must
        not turn one article into several rows.
        """
        parsed = urlsplit(url)
        query = [(key, value) for key, value in parse_qsl(parsed.query, keep_blank_values=True)
                 if not (key.lower().startswith('utm_') or key.lower() in {
                     'gclid', 'fbclid', 'mc_cid', 'mc_eid', 'ref', 'referrer'
                 })]
        return urlunsplit((parsed.scheme.lower(), parsed.netloc.lower(),
                           parsed.path.rstrip('/').lower(), urlencode(sorted(query)), '')).lower()

    def _add_article(self, platform, title, url, keyword, article_date, start_date, end_date,
                     retrieved_via='portal'):
        title = self._clean_title(title)
        if len(title) < 5 or not url:
            return False
        parsed_url = urlsplit(url)
        if parsed_url.scheme.lower() not in {'http', 'https'} or not parsed_url.netloc:
            return False
        score = self.relevance(title, keyword)
        if score is None or (getattr(self, 'require_known_dates', False) and article_date is None):
            return False
        if article_date is not None and not start_date <= article_date.date() <= end_date:
            return False
        key = self._norm_url(url)
        if key in self.seen_urls:
            return False
        self.seen_urls.add(key)
        self.data.append({
            'platform': platform, 'date': article_date.date().isoformat() if article_date else 'N/A',
            'title': title, 'url': url, 'keyword': keyword, 'relevance': score,
            'retrieved_via': retrieved_via,
        })
        return True

    def _sort_data(self):
        self.data.sort(key=lambda article: (article['date'] != 'N/A', article['date']), reverse=True)
        self.data.sort(key=lambda article: article.get('relevance', 0), reverse=True)
