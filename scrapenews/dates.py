"""Utilitas normalisasi tanggal dari situs berita Indonesia."""

import re
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


BULAN_ID = {
    'januari': 1, 'februari': 2, 'maret': 3, 'april': 4, 'mei': 5, 'juni': 6,
    'juli': 7, 'agustus': 8, 'september': 9, 'oktober': 10, 'november': 11, 'desember': 12,
    'jan': 1, 'feb': 2, 'mar': 3, 'apr': 4, 'jun': 6, 'jul': 7,
    'agu': 8, 'agt': 8, 'sep': 9, 'okt': 10, 'nov': 11, 'des': 12,
}


def parse_tanggal_id(date_str):
    """Parse tanggal Indonesia atau tanggal relatif menjadi ``datetime``."""
    if not date_str:
        return None
    text = date_str.strip()
    relative = re.search(r'(\d+)\s*(menit|jam|hari|minggu|bulan)\s+lalu', text.lower())
    if relative:
        count = int(relative.group(1))
        offsets = {
            'menit': timedelta(minutes=count), 'jam': timedelta(hours=count),
            'hari': timedelta(days=count), 'minggu': timedelta(weeks=count),
            'bulan': timedelta(days=30 * count),
        }
        return datetime.now(ZoneInfo('Asia/Jakarta')).replace(tzinfo=None) - offsets[relative.group(2)]

    try:
        parsed_iso = datetime.fromisoformat(text.replace('Z', '+00:00'))
        if parsed_iso.tzinfo:
            return parsed_iso.astimezone(ZoneInfo('Asia/Jakarta')).replace(tzinfo=None)
        return parsed_iso
    except ValueError:
        pass

    match = re.search(r'(\d{1,2})\s+([A-Za-z]+)\s+(\d{4})(?:[,\s]+(\d{1,2})[:.](\d{2}))?', text)
    if match:
        day, month_name, year = int(match.group(1)), match.group(2).lower(), int(match.group(3))
        month = BULAN_ID.get(month_name)
        if month:
            hour, minute = int(match.group(4) or 0), int(match.group(5) or 0)
            try:
                return datetime(year, month, day, hour, minute)
            except ValueError:
                return None

    for fmt in ('%d/%m/%Y %H:%M', '%d/%m/%Y', '%Y-%m-%d %H:%M', '%Y-%m-%d'):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            pass
    return None
