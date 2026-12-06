"""Ekspor hasil scraping ke CSV, Excel, dan teks."""

import os
import json
import re

import pandas as pd


class ExporterMixin:
    @staticmethod
    def _safe_filename_part(value):
        """Keep user-derived export names inside the chosen output directory."""
        return re.sub(r'[^A-Za-z0-9_.-]+', '_', str(value)).strip('._')[:80] or 'scraped_media'

    @staticmethod
    def _safe_spreadsheet_value(value):
        """Prevent spreadsheet programs from interpreting scraped text as a formula."""
        if isinstance(value, str) and value.lstrip().startswith(('=', '+', '-', '@')):
            return "'" + value
        return value

    def save_to_csv(self, filename_prefix="scraped_media", output_dir=None, timestamp=None):
        print(f"Jumlah artikel yang dikumpulkan: {len(self.data)}")
        self._sort_data()
        # Ekspor kosong harus benar-benar kosong; baris placeholder membuat jumlah artikel
        # berbeda antara antarmuka dan file yang diunduh.
        columns = ['platform', 'date', 'title', 'url', 'keyword', 'relevance', 'retrieved_via', 'scraped_at']
        rows = self.data
        spreadsheet_rows = [
            {column: self._safe_spreadsheet_value(article.get(column)) for column in columns}
            for article in rows
        ]
        output_dir = output_dir or self.output_dir
        os.makedirs(output_dir, exist_ok=True)
        filename_prefix = self._safe_filename_part(filename_prefix)
        suffix = f"_{self._safe_filename_part(timestamp)}" if timestamp else ""
        csv_path = os.path.join(output_dir, f"{filename_prefix}{suffix}.csv")
        pd.DataFrame(spreadsheet_rows, columns=columns).to_csv(csv_path, index=False, encoding='utf-8-sig')
        print(f"Data disimpan ke: {csv_path}")

        xlsx_path = os.path.join(output_dir, f"{filename_prefix}{suffix}.xlsx")
        try:
            pd.DataFrame(spreadsheet_rows, columns=columns).to_excel(xlsx_path, index=False, sheet_name='Hasil')
            print(f"Data disimpan ke: {xlsx_path}")
        except Exception as error:
            print(f"Ekspor Excel dilewati ({error}). Jalankan: pip install openpyxl")
        json_path = os.path.join(output_dir, f"{filename_prefix}{suffix}.json")
        with open(json_path, 'w', encoding='utf-8') as handle:
            json.dump(rows, handle, ensure_ascii=False, indent=2)
        print(f"Data disimpan ke: {json_path}")
        self.save_to_txt(filename_prefix, timestamp, output_dir)
        return {'csv': csv_path, 'xlsx': xlsx_path if os.path.exists(xlsx_path) else None,
                'json': json_path}

    def save_to_txt(self, filename_prefix="scraped_media", timestamp=None, output_dir=None):
        output_dir = output_dir or self.output_dir
        suffix = f"_{timestamp}" if timestamp else ""
        output_path = os.path.join(output_dir, f"{filename_prefix}{suffix}.txt")
        with open(output_path, 'w', encoding='utf-8') as handle:
            handle.write(f"Daftar artikel yang ditemukan ({len(self.data)} artikel)\n")
            handle.write("=" * 60 + "\n\n")
            if not self.data:
                handle.write("Tidak ada artikel yang ditemukan.\n")
            for index, article in enumerate(self.data, 1):
                handle.write(f"{index}. {article['title']} ({article['platform']})\n")
                handle.write(f"   Tanggal : {article['date']}\n   URL     : {article['url']}\n\n")
        print(f"Daftar judul disimpan ke: {output_path}")
