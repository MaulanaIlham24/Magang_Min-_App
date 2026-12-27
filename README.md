# Sistem Rekomendasi Lowongan Magang — Fuzzy Database Model Tahani

Aplikasi web full-stack untuk merekomendasikan lowongan magang berdasarkan preferensi kriteria samar (*fuzzy*) menggunakan metode **Fuzzy Database Model Tahani (Partisi Ruspini)**. Sistem mendukung pencarian sederhana (`AND` / `OR`), **query campuran bersarang (`AND`/`OR`)**, visualisasi kurva fungsi keanggotaan secara interaktif, autentikasi multi-peran (*mahasiswa* & *admin*), bookmark lowongan, riwayat pencarian, serta dashboard manajemen admin.

---

## Fitur Utama

### 1. Pengguna Publik & Mahasiswa
- **Filter Data Pasti (SQL / Crisp):** Menyaring lowongan aktif berdasarkan `bidang` dan `mode_kerja` (`WFO`, `Hybrid`, `WFH`).
- **Pencarian Fuzzy Tahani (Mode Sederhana):** Menentukan kriteria linguistik pada variabel `uang_saku`, `jarak_km`, `jam_kerja`, dan `rating` dengan operator logika `AND` (MIN) atau `OR` (MAX).
- **Mode Query Campuran (`AND`/`OR` Bersarang):** *Query builder* dinamis untuk menyusun kombinasi kondisi dan sub-grup secara rekursif, misalnya:
  `(Uang Saku = Tinggi AND Jarak = Dekat) OR Rating = Tinggi`.
- **Visualisasi Kurva Keanggotaan (Chart.js):** Grafik interaktif yang dibaca langsung dari tabel `fuzzy_variabel` di MySQL, lengkap dengan fitur **Tandai di Kurva** untuk memplot nilai lowongan tertentu beserta derajat keanggotaannya ($\mu$).
- **Detail Lowongan & Daftar Eliminasi:** Menampilkan alasan eliminasi untuk lowongan dengan *fire strength* ($\alpha$) = `0`.
- **Akun Mahasiswa, Bookmark & Riwayat Pencarian:** Registrasi/login mahasiswa, simpan/hapus lowongan favorit (`bookmark`), serta modal riwayat pencarian (`riwayat_pencarian`) dengan tombol **Ulangi** yang mendukung mode sederhana maupun query campuran.

### 2. Admin (`/admin`)
- **CRUD Perusahaan:** Tambah, ubah, dan hapus data perusahaan (dengan proteksi integritas agar perusahaan yang masih memiliki lowongan tidak dapat dihapus).
- **CRUD Lowongan Magang:** Kelola posisi, bidang, mode kerja, uang saku, jam kerja, kuota, dan status aktif.
- **Konfigurasi Parameter Kurva Fuzzy:** Ubah tipe kurva (`bahu_kiri`, `segitiga`, `trapesium`, `bahu_kanan`) serta batas $a, b, c, d$ secara langsung dari antarmuka web.
- **Monitoring Riwayat Pencarian:** Pantau dan hapus log pencarian dari mahasiswa maupun pengunjung tamu.

---

## Teknologi yang Digunakan

- **Backend:** Python, Flask, PyMySQL, Werkzeug (password hashing)
- **Database:** MySQL / MariaDB (XAMPP)
- **Frontend:** HTML5, Tailwind CSS (CDN), JavaScript (Vanilla), Chart.js

---

## Struktur Proyek

```text
magang-fuzzy-tahani/
├── backend/
│   ├── services/
│   │   └── fuzzy_engine.py     # Logika perhitungan & evaluasi ekspresi Fuzzy Tahani
│   ├── templates/
│   │   ├── index.html          # Halaman utama pencarian, kurva, bookmark & riwayat
│   │   ├── login.html          # Halaman masuk (admin/mahasiswa) & daftar mahasiswa
│   │   └── admin.html          # Dashboard CRUD admin & monitoring riwayat
│   ├── app.py                  # Routing halaman & REST API Flask
│   ├── check_db.py             # Skrip pengecekan koneksi database
│   ├── config.py               # Konfigurasi koneksi DB & SECRET_KEY
│   ├── db.py                   # Helper query database PyMySQL
│   └── seed_admin.py           # Pembuatan / reset akun admin
├── database/
│   ├── schema.sql              # Struktur 6 tabel database
│   └── seed_data.sql           # Data awal perusahaan, lowongan & kurva fuzzy
├── tests/
│   └── test_fuzzy_engine.py    # Unit test perhitungan Fuzzy Tahani
├── requirements.txt
└── README.md
```

---

## Skema Database (6 Tabel)

| Tabel | Fungsi |
| :--- | :--- |
| `users` | Menyimpan akun pengguna (`role`: `admin` atau `mahasiswa`) dengan password ter-hash |
| `perusahaan` | Data perusahaan (nama, alamat, `jarak_km`, `rating`, website) |
| `lowongan_magang` | Data lowongan (relasi ke `perusahaan`, bidang, mode kerja, `uang_saku_juta`, `jam_kerja_minggu`, kuota, status aktif) |
| `fuzzy_variabel` | Parameter himpunan dan batas kurva fungsi keanggotaan fuzzy |
| `bookmark` | Daftar lowongan favorit per akun (`id_user` ↔ `id_lowongan`) |
| `riwayat_pencarian` | Log pencarian beserta `kriteria_json`, `operator_logika`, dan `jumlah_hasil` |

---

## Cara Instalasi & Menjalankan Lokal

### 1. Prasyarat
- Python 3.10+
- XAMPP (Apache & MySQL)

### 2. Setup Database
1. Buka **XAMPP Control Panel**, lalu jalankan **Apache** dan **MySQL** (port `3306`).
2. Buka `http://localhost/phpmyadmin`.
3. Buat database baru bernama `magang_fuzzy_tahani` (atau sesuai isi `backend/config.py`).
4. Import file `database/schema.sql`, lalu import `database/seed_data.sql`.

### 3. Setup Environment Python
Buka terminal di folder proyek `magang-fuzzy-tahani`:

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

### 4. Buat / Reset Akun Admin
```powershell
python backend\seed_admin.py
```
Masukkan email (default: `admin@magang.local`) dan password minimal 6 karakter.

### 5. Jalankan Server Flask
```powershell
python backend\app.py
```
Akses aplikasi melalui browser di **`http://127.0.0.1:5000`**.

---

## Menjalankan Unit Test

```powershell
python -m unittest tests\test_fuzzy_engine.py
```

---

## Skenario Demo yang Disarankan

1. **Mode Sederhana (`AND` vs `OR`):** Jalankan pencarian dengan kriteria yang sama, bandingkan jumlah rekomendasi dan daftar eliminasi antara `AND` (ketat) dan `OR` (fleksibel).
2. **Mode Query Campuran:** Klik **Query Campuran (AND/OR)** dan gunakan contoh demo `(Uang Saku = Tinggi AND Jarak = Dekat) OR Rating = Tinggi`. Tunjukkan badge derajat keanggotaan ($\mu$), nilai *fire strength* ($\alpha$), dan rata-rata $\mu$ (*tie-breaker*).
3. **Visualisasi Kurva:** Klik **Tandai di Kurva** pada salah satu kartu rekomendasi untuk memperlihatkan titik potong nilai crisp terhadap kurva keanggotaan.
4. **Bookmark & Riwayat:** Daftar akun mahasiswa, simpan lowongan ke bookmark, buka **Riwayat**, lalu klik **Ulangi** pada pencarian `CAMPURAN` untuk memulihkan rumus secara otomatis.
5. **Panel Admin:** Login ke `/admin`, tunjukkan CRUD data perusahaan/lowongan, ubah salah satu batas kurva fuzzy (dan lihat dampaknya di grafik halaman utama), serta tampilkan tab **Riwayat Pencarian**.

---

## Troubleshooting Singkat

- **Error `auth_gssapi_client` / `(HY000/2054)` di phpMyAdmin atau gagal koneksi DB:**
  Port `3306` kemungkinan sedang dipakai layanan **MariaDB** lain di Windows. Buka **`services.msc`** (`Win + R`), cari **MariaDB** di luar folder XAMPP, klik **Stop**, ubah **Startup type** menjadi **Disabled**, lalu *restart* **MySQL** di XAMPP Control Panel.
