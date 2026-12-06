# 📰 Scraper Berita Online Indonesia

Aplikasi Python untuk mengumpulkan artikel berita dari berbagai portal berita online Indonesia berdasarkan **kata kunci** dan **rentang tanggal**, lalu menyimpan hasilnya ke file **CSV**, **Excel**, **JSON**, dan **TXT**.

Tersedia dua cara pakai:
- 🖥️ **Web** (`app.py`) — tampilan browser, pilih portal, lihat tabel, tombol Download CSV
- ⌨️ **Terminal / CLI** (`main.py`) — tanya-jawab di terminal

---

## 📋 Daftar Isi
- [Portal yang Didukung](#-portal-yang-didukung)
- [Persyaratan](#-persyaratan)
- [Instalasi](#-instalasi)
- [Cara Menjalankan](#-cara-menjalankan)
  - [A. Tampilan Web](#a-tampilan-web-disarankan)
  - [B. Tampilan Terminal](#b-tampilan-terminal-cli)
- [Hasil / Output](#-hasil--output)
- [Contoh Alur Lengkap](#-contoh-alur-lengkap)
- [Troubleshooting](#-troubleshooting)

---

## 🗂️ Struktur Proyek

```text
.
├── app.py                     # Entry point web, tetap sederhana
├── main.py                    # Entry point CLI
├── requirements.txt
├── scrapenews/
│   ├── web.py                 # Route dan alur aplikasi Flask
│   ├── scraper.py             # Pengumpulan dan ekspor artikel
│   ├── templates/index.html   # Markup halaman
│   └── static/                # CSS dan JavaScript UI
├── docs/                      # Dokumentasi produk
└── scraped_media_data/         # File hasil saat aplikasi berjalan
```

Entry point `app.py` dan `main.py` di root menjaga perintah lama tetap berlaku.

## 📰 Portal yang Didukung

| Portal | Metode | Keterangan |
|--------|--------|------------|
| Detik.com | 🟢 Statis | Cepat & andal, ada tanggal |
| Kompas.com | 🟢 Statis | Cepat & andal, ada tanggal |
| Viva.co.id | 🟢 Statis | Cepat & andal, ada tanggal |
| AntaraNews.com | 🟢 Statis | Cepat & andal, ada tanggal |
| CNNIndonesia.com | 🟠 Otomatis | Coba pencarian langsung via browser, lalu RSS Google News jika kosong |
| Liputan6.com | 🟠 Otomatis | Coba pencarian langsung via browser, lalu RSS Google News jika kosong |
| Tempo.co | 🟠 Otomatis | Coba pencarian langsung via browser, lalu RSS Google News jika kosong |
| Google News · berbagai media | 🟣 Agregator | RSS pencarian untuk memperluas hasil dari penerbit yang terindeks Google News |

> **🟢 Statis** = cepat, cukup koneksi internet.
> **🟠 Otomatis** = memakai browser headless jika tersedia dan beralih ke RSS Google News bila pencarian langsung kosong. Chrome meningkatkan peluang hasil langsung.
> **🟣 Agregator** = hasil berasal dari RSS pencarian Google News; penerbit dan jumlah artikel bergantung pada indeks serta feed yang tersedia.
> Jika Chrome/Selenium tidak ada, sumber 🟠 tetap mencoba pencarian RSS Google News sebagai fallback.

---

## 🔧 Persyaratan

- Python 3.8+ (diuji di Python 3.12)
- Koneksi internet
- Google Chrome — opsional; diperlukan untuk mencoba pencarian langsung CNN, Liputan6, dan Tempo. RSS Google News tetap dipakai sebagai fallback.

---

## 📦 Instalasi

Jalankan sekali saja di folder proyek:

```bash
cd scraper.berita.project

# 1. Buat virtual environment
python3 -m venv venv

# 2. Aktifkan virtual environment
source venv/bin/activate        # Linux / macOS
# venv\Scripts\activate         # Windows

# 3. Install semua dependency
pip install -r requirements.txt
```

Setelah aktif, prompt terminal akan diawali `(venv)`. Selama itu kamu cukup memakai
perintah `python ...`. Jika **belum** mengaktifkan venv, ganti `python` menjadi
`venv/bin/python`.

---

## 🚀 Cara Menjalankan

### A. Tampilan Web (disarankan)

```bash
python app.py
```

Lalu buka di browser: **http://127.0.0.1:5050**

Langkah di halaman web:
1. Isi **Keyword** (contoh: `teknologi`)
2. Isi **Tanggal Mulai** dan **Tanggal Akhir**
3. Atur **Maks. artikel / situs**
4. Centang **portal** yang ingin di-scrape
5. Klik **🔍 Mulai Scraping**
6. Tinjau status sumber, kualitas hasil, lalu unduh **CSV**, **Excel**, atau **JSON**

Tips pencarian: gunakan tanda kutip untuk frasa persis (`"ekonomi digital"`), `OR` untuk
alternatif (`ekonomi OR teknologi`), dan awalan `-` untuk mengecualikan kata (`teknologi -iklan`).
Centang **Hanya artikel dengan tanggal terverifikasi** bila rentang tanggal harus ketat.

> 💡 Di macOS port 5000 dipakai AirPlay, jadi aplikasi ini memakai port **5050**.
> Ganti port dengan: `PORT=8000 python app.py`
> Hentikan server dengan `Ctrl + C`.
> Mode debug dimatikan secara default. Untuk pengembangan lokal, aktifkan dengan
> `FLASK_DEBUG=1 python app.py`; jangan aktifkan debug pada server yang dapat diakses pengguna lain.

### Menjalankan test

```bash
python3 -m unittest discover -s tests -v
```

Untuk deployment, gunakan satu proses aplikasi untuk worker background bawaan ini. Job tersimpan
di memori proses dan dibatasi 15 menit (ubah dengan `SCRAPENEWS_MAX_JOB_SECONDS`). Untuk deployment
multi-worker atau multi-server, pindahkan eksekusi job ke queue bersama seperti Celery/RQ dan simpan
statusnya di Redis/database.
Secara default server hanya menjalankan dua job bersamaan dan satu job per browser; ubah batas global
dengan `SCRAPENEWS_MAX_CONCURRENT_JOBS` bila kapasitas mesin memadai.

Saat production, aplikasi mengharuskan `FLASK_SECRET_KEY` yang stabil dan rahasia, misalnya:
`FLASK_ENV=production FLASK_SECRET_KEY='nilai-rahasia-panjang' python app.py`. Tambahkan
`SCRAPENEWS_HTTPS_ONLY=1` bila aplikasi dilayani sepenuhnya melalui HTTPS.

### B. Tampilan Terminal (CLI)

```bash
python main.py
```

Aplikasi akan menanyakan 4 hal:

```
Masukkan keyword (contoh: teknologi): teknologi
Masukkan tanggal mulai (YYYY-MM-DD): 2020-01-01
Masukkan tanggal akhir (YYYY-MM-DD): 2026-12-31
Masukkan jumlah maksimum artikel per situs (default 50): 5
```

**Tanpa mengetik manual** (langsung isi lewat pipe):

```bash
printf 'teknologi\n2020-01-01\n2026-12-31\n5\n' | python main.py
```

---

## 📊 Hasil / Output

Setiap kali dijalankan, aplikasi membuat file hasil di dalam folder `scraped_media_data/`:

| File | Isi | Kegunaan |
|------|-----|----------|
| `<keyword>_<tanggal>_<jam>.csv` | Data lengkap | Dibuka di Excel / Google Sheets / analisis data |
| `<keyword>_<tanggal>_<jam>.xlsx` | Data lengkap | Dibuka di Microsoft Excel / spreadsheet |
| `<keyword>_<tanggal>_<jam>.json` | Data terstruktur lengkap | Otomasi / pemrosesan Python |
| `<keyword>_<tanggal>_<jam>.txt` | Daftar judul bernomor | Dibaca cepat langsung |

Contoh nama: `teknologi_20260725_111323.csv`

Untuk pemantauan lokal berbasis script, buka `GET /api/source-health`. Endpoint ini
mengembalikan ringkasan keberhasilan, kegagalan, fallback, dan durasi rata-rata sumber
dari maksimal 20 sesi terakhir.

**Kolom pada CSV:**

| Kolom | Deskripsi |
|-------|-----------|
| `platform` | Nama portal (Detik.com, Kompas.com, dll) |
| `date` | Tanggal artikel (`N/A` jika portal 🟠 tidak menyediakan tanggal) |
| `title` | Judul artikel |
| `url` | Link artikel |
| `keyword` | Keyword yang dicari |
| `relevance` | Skor kecocokan judul terhadap query |
| `retrieved_via` | Asal hasil: portal langsung, Google News, atau fallback |
| `scraped_at` | Waktu pengumpulan hasil |

**Contoh isi CSV:**

```csv
platform,date,title,url,keyword
Detik.com,2026-07-24,"Lima Teknologi Kereta di RI, Ada Whoosh 350 Km/Jam",https://finance.detik.com/...,teknologi
Kompas.com,2026-07-18,Lamborghini Sebut Teknologi EV Belum Matang,https://otomotif.kompas.com/...,teknologi
Viva.co.id,2026-07-25,Yamaha Siapkan Motor Listrik Baru Pakai Teknologi Baru,https://www.viva.co.id/...,teknologi
```

---

## 🧪 Contoh Alur Lengkap

Dari nol sampai dapat CSV, lewat terminal:

```bash
# 1. Masuk folder & aktifkan venv
cd scraper.berita.project
source venv/bin/activate

# 2. Jalankan scraper (keyword "teknologi", 5 artikel/situs)
printf 'teknologi\n2020-01-01\n2026-12-31\n5\n' | python main.py

# 3. Lihat file CSV yang dihasilkan
ls scraped_media_data/

# 4. Buka isinya (macOS)
open scraped_media_data/*.csv
```

---

## 🐛 Troubleshooting

| Masalah | Solusi |
|---------|--------|
| `ModuleNotFoundError: No module named 'flask'` / `requests` | Belum install / venv belum aktif. Jalankan `pip install -r requirements.txt` |
| `Port 5050 is in use` | Ganti port: `PORT=8000 python app.py` |
| Portal 🟠 (CNN/Liputan6/Tempo) hasilnya 0 | Chrome belum terpasang, atau situs membatasi bot. Portal 🟢 tetap jalan. |
| File hasil hanya berisi header | Tidak ada artikel cocok. Coba keyword lebih umum atau perlebar rentang tanggal. |
| Tanggal artikel tampil `N/A` | Wajar untuk portal 🟠 — tanggal tidak tersedia dari hasil render. |
| Kolom `title` ada koma tapi CSV tetap rapi | Aman — judul otomatis dibungkus tanda kutip sesuai standar CSV. |

---

## ⚠️ Disclaimer

Aplikasi ini dibuat untuk tujuan **pendidikan dan penelitian**. Gunakan secara etis,
patuhi Terms of Service dan robots.txt masing-masing situs, serta jangan membebani
server portal berita secara berlebihan.
