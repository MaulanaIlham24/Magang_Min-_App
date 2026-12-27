CREATE DATABASE IF NOT EXISTS magang_fuzzy_tahani
    CHARACTER SET utf8mb4
    COLLATE utf8mb4_unicode_ci;

USE magang_fuzzy_tahani;

-- Hapus tabel dari urutan paling belakang agar aman kalau mau reset dari awal
DROP TABLE IF EXISTS riwayat_pencarian;
DROP TABLE IF EXISTS bookmark;
DROP TABLE IF EXISTS lowongan_magang;
DROP TABLE IF EXISTS fuzzy_variabel;
DROP TABLE IF EXISTS users;
DROP TABLE IF EXISTS perusahaan;

-- 1. Tabel Profil Perusahaan
CREATE TABLE perusahaan (
    id_perusahaan INT AUTO_INCREMENT PRIMARY KEY,
    nama_perusahaan VARCHAR(100) NOT NULL,
    alamat TEXT,
    jarak_km DECIMAL(5,2) NOT NULL,
    rating DECIMAL(2,1) NOT NULL CHECK (rating BETWEEN 1.0 AND 5.0),
    website VARCHAR(150) DEFAULT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 2. Tabel Lowongan Magang
CREATE TABLE lowongan_magang (
    id_lowongan INT AUTO_INCREMENT PRIMARY KEY,
    id_perusahaan INT NOT NULL,
    judul_posisi VARCHAR(100) NOT NULL,
    bidang VARCHAR(50) NOT NULL,
    mode_kerja ENUM('WFO', 'Hybrid', 'WFH') NOT NULL,
    uang_saku_juta DECIMAL(4,2) NOT NULL,
    jam_kerja_minggu INT NOT NULL,
    kuota INT DEFAULT 1,
    status_aktif BOOLEAN DEFAULT TRUE,
    INDEX idx_lowongan_filter (status_aktif, bidang, mode_kerja),
    FOREIGN KEY (id_perusahaan) REFERENCES perusahaan(id_perusahaan) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 3. Tabel Parameter Kurva Fuzzy
CREATE TABLE fuzzy_variabel (
    id_var INT AUTO_INCREMENT PRIMARY KEY,
    nama_variabel VARCHAR(30) NOT NULL,
    nama_himpunan VARCHAR(30) NOT NULL,
    tipe_kurva ENUM('bahu_kiri', 'segitiga', 'trapesium', 'bahu_kanan') NOT NULL,
    batas_a DECIMAL(6,2) NOT NULL,
    batas_b DECIMAL(6,2) NOT NULL,
    batas_c DECIMAL(6,2) DEFAULT NULL,
    batas_d DECIMAL(6,2) DEFAULT NULL,
    UNIQUE KEY uq_fuzzy_var_himpunan (nama_variabel, nama_himpunan)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 4. Tabel Pengguna (Admin dan Mahasiswa)
CREATE TABLE users (
    id_user INT AUTO_INCREMENT PRIMARY KEY,
    nama VARCHAR(100) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    role ENUM('admin', 'mahasiswa') DEFAULT 'mahasiswa'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 5. Tabel Bookmark Lowongan
CREATE TABLE bookmark (
    id_bookmark INT AUTO_INCREMENT PRIMARY KEY,
    id_user INT NOT NULL,
    id_lowongan INT NOT NULL,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    UNIQUE KEY uq_user_lowongan (id_user, id_lowongan),
    FOREIGN KEY (id_user) REFERENCES users(id_user) ON DELETE CASCADE,
    FOREIGN KEY (id_lowongan) REFERENCES lowongan_magang(id_lowongan) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- 6. Tabel Riwayat Pencarian Fuzzy
CREATE TABLE riwayat_pencarian (
    id_riwayat INT AUTO_INCREMENT PRIMARY KEY,
    id_user INT DEFAULT NULL,
    kriteria_json TEXT NOT NULL,
    operator_logika VARCHAR(20) NOT NULL,
    jumlah_hasil INT NOT NULL,
    waktu_cari TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    FOREIGN KEY (id_user) REFERENCES users(id_user) ON DELETE SET NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;