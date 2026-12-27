import json
import math
import os
import sys
from functools import wraps

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

import pymysql
from flask import Flask, jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from backend.config import Config
from backend.db import (
    fetch_fuzzy_kurva_list,
    fetch_fuzzy_rule_map,
    fetch_lowongan_candidates,
    get_connection,
)
from backend.services.fuzzy_engine import proses_fuzzy_tahani, validasi_parameter_kurva

MODE_KERJA_VALID = ("WFO", "Hybrid", "WFH")
TIPE_KURVA_VALID = ("bahu_kiri", "segitiga", "trapesium", "bahu_kanan")

app = Flask(__name__)
app.config["SECRET_KEY"] = Config.SECRET_KEY
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.json.sort_keys = False


# ============================================================
# HELPER VALIDASI, FORMAT & AUTENTIKASI
# ============================================================
def _parse_float(value, field_name, min_val=None, max_val=None, allow_none=False):
    if value is None or (isinstance(value, str) and value.strip() == ""):
        if allow_none:
            return None
        raise ValueError(f"Field '{field_name}' wajib diisi.")
    if isinstance(value, bool):
        raise ValueError(f"Field '{field_name}' harus berupa angka.")
    try:
        num = float(value)
    except (TypeError, ValueError):
        raise ValueError(f"Field '{field_name}' harus berupa angka valid.")
    if not math.isfinite(num):
        raise ValueError(f"Field '{field_name}' tidak valid.")
    if min_val is not None and num < min_val:
        raise ValueError(f"Field '{field_name}' minimal {min_val}.")
    if max_val is not None and num > max_val:
        raise ValueError(f"Field '{field_name}' maksimal {max_val}.")
    return round(num, 2)


def _parse_int(value, field_name, min_val=None, max_val=None):
    if value is None or (isinstance(value, str) and value.strip() == ""):
        raise ValueError(f"Field '{field_name}' wajib diisi.")
    if isinstance(value, bool):
        raise ValueError(f"Field '{field_name}' harus berupa bilangan bulat.")
    try:
        num = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"Field '{field_name}' harus berupa bilangan bulat.")
    if isinstance(value, float) and not value.is_integer():
        raise ValueError(f"Field '{field_name}' harus berupa bilangan bulat.")
    if min_val is not None and num < min_val:
        raise ValueError(f"Field '{field_name}' minimal {min_val}.")
    if max_val is not None and num > max_val:
        raise ValueError(f"Field '{field_name}' maksimal {max_val}.")
    return num


def _parse_text(value, field_name, max_len, required=True):
    text = str(value or "").strip()
    if required and not text:
        raise ValueError(f"Field '{field_name}' wajib diisi.")
    if len(text) > max_len:
        raise ValueError(f"Field '{field_name}' maksimal {max_len} karakter.")
    return text if text else None


def _parse_bool(value, default=True):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value != 0
    return str(value).strip().lower() in ("1", "true", "ya", "yes", "aktif")


def _format_dt(value):
    if value is None:
        return None
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    return str(value)


def _safe_json_loads(raw):
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return {}


def login_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error": "Silakan login terlebih dahulu."}), 401
        return fn(*args, **kwargs)
    return wrapper


def admin_required(fn):
    @wraps(fn)
    def wrapper(*args, **kwargs):
        if "user_id" not in session:
            return jsonify({"error": "Silakan login terlebih dahulu."}), 401
        if session.get("role") != "admin":
            return jsonify({"error": "Akses ditolak. Khusus admin."}), 403
        return fn(*args, **kwargs)
    return wrapper


# ============================================================
# ROUTE HALAMAN (HTML)
# ============================================================
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/login")
def login_page():
    if session.get("user_id"):
        if session.get("role") == "admin":
            return redirect(url_for("admin_page"))
        return redirect(url_for("index"))
    return render_template("login.html")


@app.route("/admin")
def admin_page():
    if "user_id" not in session:
        return redirect(url_for("login_page"))
    if session.get("role") != "admin":
        return redirect(url_for("index"))
    return render_template("admin.html")


@app.route("/api/health")
def health_check():
    return jsonify({"status": "ok", "pesan": "Server Flask Fuzzy Tahani berjalan."})


# ============================================================
# API PUBLIK
# ============================================================
@app.route("/api/filter-options", methods=["GET"])
def get_filter_options():
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT DISTINCT bidang FROM lowongan_magang WHERE status_aktif = 1 ORDER BY bidang ASC"
                )
                bidang_list = [row["bidang"] for row in cursor.fetchall()]

                cursor.execute(
                    "SELECT DISTINCT mode_kerja FROM lowongan_magang WHERE status_aktif = 1 ORDER BY mode_kerja ASC"
                )
                mode_list = [row["mode_kerja"] for row in cursor.fetchall()]

        return jsonify({"bidang": bidang_list, "mode_kerja": mode_list})
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] /api/filter-options: {err}")
        return jsonify({"error": "Gagal mengambil opsi filter dari database."}), 500


@app.route("/api/fuzzy/kurva", methods=["GET"])
def get_fuzzy_kurva():
    try:
        return jsonify({"kurva": fetch_fuzzy_kurva_list()})
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] /api/fuzzy/kurva: {err}")
        return jsonify({"error": "Gagal mengambil parameter kurva fuzzy."}), 500


@app.route("/api/lowongan/<int:id_lowongan>", methods=["GET"])
def get_lowongan_detail(id_lowongan):
    sql = """
        SELECT
            l.id_lowongan,
            l.id_perusahaan,
            p.nama_perusahaan,
            p.alamat,
            p.website,
            l.judul_posisi,
            l.bidang,
            l.mode_kerja,
            l.uang_saku_juta   AS uang_saku,
            p.jarak_km         AS jarak_km,
            l.jam_kerja_minggu AS jam_kerja,
            p.rating           AS rating,
            l.kuota,
            l.status_aktif
        FROM lowongan_magang l
        JOIN perusahaan p ON l.id_perusahaan = p.id_perusahaan
        WHERE l.id_lowongan = %s
    """
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(sql, (id_lowongan,))
                row = cursor.fetchone()

        if not row:
            return jsonify({"error": "Lowongan tidak ditemukan."}), 404

        return jsonify({
            "id_lowongan": int(row["id_lowongan"]),
            "id_perusahaan": int(row["id_perusahaan"]),
            "nama_perusahaan": row["nama_perusahaan"],
            "alamat": row["alamat"],
            "website": row["website"],
            "judul_posisi": row["judul_posisi"],
            "bidang": row["bidang"],
            "mode_kerja": row["mode_kerja"],
            "uang_saku": float(row["uang_saku"]),
            "jarak_km": float(row["jarak_km"]),
            "jam_kerja": int(row["jam_kerja"]),
            "rating": float(row["rating"]),
            "kuota": int(row["kuota"]),
            "status_aktif": bool(row["status_aktif"]),
        })
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] /api/lowongan/{id_lowongan}: {err}")
        return jsonify({"error": "Gagal mengambil detail lowongan."}), 500


@app.route("/api/rekomendasi", methods=["POST"])
def post_rekomendasi():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body harus berupa JSON valid."}), 400

    filter_crisp = payload.get("filter_crisp") or {}
    if not isinstance(filter_crisp, dict):
        return jsonify({"error": "Format 'filter_crisp' tidak valid."}), 400

    kriteria_fuzzy = payload.get("kriteria_fuzzy")
    if kriteria_fuzzy is None:
        kriteria_fuzzy = {}
    elif not isinstance(kriteria_fuzzy, dict):
        return jsonify({"error": "Format 'kriteria_fuzzy' tidak valid."}), 400

    operator = payload.get("operator", "AND")
    ekspresi = payload.get("ekspresi")

    try:
        kandidat = fetch_lowongan_candidates(
            bidang=filter_crisp.get("bidang"),
            mode_kerja=filter_crisp.get("mode_kerja"),
            only_active=True,
        )
        rule_kurva = fetch_fuzzy_rule_map()
        hasil = proses_fuzzy_tahani(
            kandidat,
            rule_kurva,
            kriteria_fuzzy=kriteria_fuzzy,
            operator=operator,
            ekspresi=ekspresi,
        )

        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO riwayat_pencarian
                        (id_user, kriteria_json, operator_logika, jumlah_hasil)
                    VALUES (%s, %s, %s, %s)
                    """,
                    (
                        session.get("user_id"),
                        json.dumps(ekspresi if ekspresi is not None else kriteria_fuzzy),
                        str(hasil["meta"]["operator"])[:20],
                        hasil["meta"]["total_direkomendasikan"],
                    ),
                )

        return jsonify(hasil)
    except ValueError as err:
        return jsonify({"error": str(err)}), 400
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] /api/rekomendasi: {err}")
        return jsonify({"error": "Terjadi kesalahan saat mengakses database."}), 500


# ============================================================
# API AUTENTIKASI (ADMIN & MAHASISWA)
# ============================================================
@app.route("/api/auth/register", methods=["POST"])
def auth_register():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body harus berupa JSON valid."}), 400

    try:
        nama = _parse_text(payload.get("nama"), "nama", 100, required=True)
        email = (_parse_text(payload.get("email"), "email", 100, required=True) or "").lower()
        password = str(payload.get("password") or "")

        if "@" not in email or "." not in email.split("@")[-1]:
            return jsonify({"error": "Format email tidak valid."}), 400
        if len(password) < 6:
            return jsonify({"error": "Password minimal 6 karakter."}), 400

        password_hash = generate_password_hash(password)

        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT id_user FROM users WHERE email = %s", (email,))
                if cursor.fetchone():
                    return jsonify({"error": "Email sudah terdaftar. Silakan login."}), 409

                cursor.execute(
                    """
                    INSERT INTO users (nama, email, password_hash, role)
                    VALUES (%s, %s, %s, 'mahasiswa')
                    """,
                    (nama, email, password_hash),
                )
                new_id = int(cursor.lastrowid)

        session.clear()
        session["user_id"] = new_id
        session["nama"] = nama
        session["email"] = email
        session["role"] = "mahasiswa"

        return jsonify({
            "status": "ok",
            "redirect_url": "/",
            "user": {
                "id_user": new_id,
                "nama": nama,
                "email": email,
                "role": "mahasiswa",
            },
        }), 201
    except ValueError as err:
        return jsonify({"error": str(err)}), 400
    except pymysql.err.IntegrityError:
        return jsonify({"error": "Email sudah terdaftar. Silakan login."}), 409
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] /api/auth/register: {err}")
        return jsonify({"error": "Gagal mendaftarkan akun."}), 500


@app.route("/api/auth/login", methods=["POST"])
def auth_login():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body harus berupa JSON valid."}), 400

    email = str(payload.get("email") or "").strip().lower()
    password = str(payload.get("password") or "")
    if not email or not password:
        return jsonify({"error": "Email dan password wajib diisi."}), 400

    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT id_user, nama, email, password_hash, role
                    FROM users
                    WHERE email = %s
                    """,
                    (email,),
                )
                user = cursor.fetchone()

        if not user or not check_password_hash(user["password_hash"], password):
            return jsonify({"error": "Email atau password salah."}), 401

        session.clear()
        session["user_id"] = int(user["id_user"])
        session["nama"] = user["nama"]
        session["email"] = user["email"]
        session["role"] = user["role"]

        return jsonify({
            "status": "ok",
            "redirect_url": "/admin" if user["role"] == "admin" else "/",
            "user": {
                "id_user": int(user["id_user"]),
                "nama": user["nama"],
                "email": user["email"],
                "role": user["role"],
            },
        })
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] /api/auth/login: {err}")
        return jsonify({"error": "Gagal memproses login."}), 500


@app.route("/api/auth/logout", methods=["POST"])
def auth_logout():
    session.clear()
    return jsonify({"status": "ok", "pesan": "Berhasil logout."})


@app.route("/api/auth/me", methods=["GET"])
def auth_me():
    if "user_id" not in session:
        return jsonify({"error": "Belum login."}), 401
    return jsonify({
        "user": {
            "id_user": session["user_id"],
            "nama": session.get("nama"),
            "email": session.get("email"),
            "role": session.get("role"),
        }
    })


# ============================================================
# API PENGGUNA LOGIN — BOOKMARK & RIWAYAT PENCARIAN
# ============================================================
@app.route("/api/bookmark", methods=["GET"])
@login_required
def list_bookmark():
    sql = """
        SELECT
            b.id_bookmark,
            b.id_lowongan,
            b.created_at,
            l.id_perusahaan,
            p.nama_perusahaan,
            l.judul_posisi,
            l.bidang,
            l.mode_kerja,
            l.uang_saku_juta   AS uang_saku,
            p.jarak_km         AS jarak_km,
            l.jam_kerja_minggu AS jam_kerja,
            p.rating           AS rating,
            l.kuota,
            l.status_aktif
        FROM bookmark b
        JOIN lowongan_magang l ON b.id_lowongan = l.id_lowongan
        JOIN perusahaan p ON l.id_perusahaan = p.id_perusahaan
        WHERE b.id_user = %s
        ORDER BY b.created_at DESC, b.id_bookmark DESC
    """
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(sql, (session["user_id"],))
                rows = cursor.fetchall()

        items = [
            {
                "id_bookmark": int(r["id_bookmark"]),
                "id_lowongan": int(r["id_lowongan"]),
                "id_perusahaan": int(r["id_perusahaan"]),
                "nama_perusahaan": r["nama_perusahaan"],
                "judul_posisi": r["judul_posisi"],
                "bidang": r["bidang"],
                "mode_kerja": r["mode_kerja"],
                "uang_saku": float(r["uang_saku"]),
                "jarak_km": float(r["jarak_km"]),
                "jam_kerja": int(r["jam_kerja"]),
                "rating": float(r["rating"]),
                "kuota": int(r["kuota"]) if r["kuota"] is not None else 1,
                "status_aktif": bool(r["status_aktif"]),
                "created_at": _format_dt(r["created_at"]),
            }
            for r in rows
        ]
        return jsonify({
            "bookmark": items,
            "ids": [item["id_lowongan"] for item in items],
        })
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] GET /api/bookmark: {err}")
        return jsonify({"error": "Gagal mengambil daftar bookmark."}), 500


@app.route("/api/bookmark", methods=["POST"])
@login_required
def add_bookmark():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body harus berupa JSON valid."}), 400

    try:
        id_lowongan = _parse_int(payload.get("id_lowongan"), "id_lowongan", min_val=1)

        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT id_lowongan FROM lowongan_magang WHERE id_lowongan = %s",
                    (id_lowongan,),
                )
                if not cursor.fetchone():
                    return jsonify({"error": "Lowongan tidak ditemukan."}), 404

                cursor.execute(
                    "SELECT id_bookmark FROM bookmark WHERE id_user = %s AND id_lowongan = %s",
                    (session["user_id"], id_lowongan),
                )
                if cursor.fetchone():
                    return jsonify({
                        "status": "ok",
                        "bookmarked": True,
                        "id_lowongan": id_lowongan,
                        "pesan": "Lowongan sudah tersimpan di bookmark.",
                    })

                cursor.execute(
                    "INSERT INTO bookmark (id_user, id_lowongan) VALUES (%s, %s)",
                    (session["user_id"], id_lowongan),
                )

        return jsonify({
            "status": "ok",
            "bookmarked": True,
            "id_lowongan": id_lowongan,
            "pesan": "Lowongan berhasil disimpan ke bookmark.",
        }), 201
    except ValueError as err:
        return jsonify({"error": str(err)}), 400
    except pymysql.err.IntegrityError:
        return jsonify({"error": "Gagal menyimpan bookmark karena referensi tidak valid."}), 409
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] POST /api/bookmark: {err}")
        return jsonify({"error": "Gagal menyimpan bookmark."}), 500


@app.route("/api/bookmark/<int:id_lowongan>", methods=["DELETE"])
@login_required
def delete_bookmark(id_lowongan):
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM bookmark WHERE id_user = %s AND id_lowongan = %s",
                    (session["user_id"], id_lowongan),
                )
                if cursor.rowcount == 0:
                    return jsonify({"error": "Bookmark tidak ditemukan."}), 404

        return jsonify({
            "status": "ok",
            "bookmarked": False,
            "id_lowongan": id_lowongan,
            "pesan": "Lowongan dihapus dari bookmark.",
        })
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] DELETE /api/bookmark/{id_lowongan}: {err}")
        return jsonify({"error": "Gagal menghapus bookmark."}), 500


@app.route("/api/riwayat", methods=["GET"])
@login_required
def list_user_riwayat():
    sql = """
        SELECT
            id_riwayat,
            kriteria_json,
            operator_logika,
            jumlah_hasil,
            waktu_cari
        FROM riwayat_pencarian
        WHERE id_user = %s
        ORDER BY waktu_cari DESC, id_riwayat DESC
        LIMIT 20
    """
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(sql, (session["user_id"],))
                rows = cursor.fetchall()

        return jsonify({
            "riwayat": [
                {
                    "id_riwayat": int(r["id_riwayat"]),
                    "kriteria": _safe_json_loads(r["kriteria_json"]),
                    "operator_logika": r["operator_logika"],
                    "jumlah_hasil": int(r["jumlah_hasil"]),
                    "waktu_cari": _format_dt(r["waktu_cari"]),
                }
                for r in rows
            ]
        })
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] GET /api/riwayat: {err}")
        return jsonify({"error": "Gagal mengambil riwayat pencarian."}), 500


@app.route("/api/riwayat/<int:id_riwayat>", methods=["DELETE"])
@login_required
def delete_user_riwayat(id_riwayat):
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM riwayat_pencarian WHERE id_riwayat = %s AND id_user = %s",
                    (id_riwayat, session["user_id"]),
                )
                if cursor.rowcount == 0:
                    return jsonify({"error": "Riwayat tidak ditemukan."}), 404

        return jsonify({"status": "ok", "id_riwayat": id_riwayat})
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] DELETE /api/riwayat/{id_riwayat}: {err}")
        return jsonify({"error": "Gagal menghapus riwayat."}), 500


# ============================================================
# API ADMIN — PERUSAHAAN (CRUD)
# ============================================================
@app.route("/api/admin/perusahaan", methods=["GET"])
@admin_required
def admin_list_perusahaan():
    sql = """
        SELECT
            p.id_perusahaan,
            p.nama_perusahaan,
            p.alamat,
            p.jarak_km,
            p.rating,
            p.website,
            COUNT(l.id_lowongan) AS jumlah_lowongan
        FROM perusahaan p
        LEFT JOIN lowongan_magang l ON l.id_perusahaan = p.id_perusahaan
        GROUP BY p.id_perusahaan
        ORDER BY p.id_perusahaan DESC
    """
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(sql)
                rows = cursor.fetchall()

        return jsonify({
            "perusahaan": [
                {
                    "id_perusahaan": int(r["id_perusahaan"]),
                    "nama_perusahaan": r["nama_perusahaan"],
                    "alamat": r["alamat"],
                    "jarak_km": float(r["jarak_km"]),
                    "rating": float(r["rating"]),
                    "website": r["website"],
                    "jumlah_lowongan": int(r["jumlah_lowongan"]),
                }
                for r in rows
            ]
        })
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] GET /api/admin/perusahaan: {err}")
        return jsonify({"error": "Gagal mengambil data perusahaan."}), 500


@app.route("/api/admin/perusahaan", methods=["POST"])
@admin_required
def admin_create_perusahaan():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body harus berupa JSON valid."}), 400

    try:
        nama = _parse_text(payload.get("nama_perusahaan"), "nama_perusahaan", 100, required=True)
        alamat = _parse_text(payload.get("alamat"), "alamat", 1000, required=False)
        jarak_km = _parse_float(payload.get("jarak_km"), "jarak_km", min_val=0.0, max_val=999.99)
        rating = round(_parse_float(payload.get("rating"), "rating", min_val=0.0, max_val=5.0), 1)
        website = _parse_text(payload.get("website"), "website", 150, required=False)

        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    """
                    INSERT INTO perusahaan (nama_perusahaan, alamat, jarak_km, rating, website)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (nama, alamat, jarak_km, rating, website),
                )
                new_id = cursor.lastrowid

        return jsonify({"status": "ok", "id_perusahaan": int(new_id)}), 201
    except ValueError as err:
        return jsonify({"error": str(err)}), 400
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] POST /api/admin/perusahaan: {err}")
        return jsonify({"error": "Gagal menambah perusahaan."}), 500


@app.route("/api/admin/perusahaan/<int:id_perusahaan>", methods=["PUT"])
@admin_required
def admin_update_perusahaan(id_perusahaan):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body harus berupa JSON valid."}), 400

    try:
        nama = _parse_text(payload.get("nama_perusahaan"), "nama_perusahaan", 100, required=True)
        alamat = _parse_text(payload.get("alamat"), "alamat", 1000, required=False)
        jarak_km = _parse_float(payload.get("jarak_km"), "jarak_km", min_val=0.0, max_val=999.99)
        rating = round(_parse_float(payload.get("rating"), "rating", min_val=0.0, max_val=5.0), 1)
        website = _parse_text(payload.get("website"), "website", 150, required=False)

        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT id_perusahaan FROM perusahaan WHERE id_perusahaan = %s",
                    (id_perusahaan,),
                )
                if not cursor.fetchone():
                    return jsonify({"error": "Perusahaan tidak ditemukan."}), 404

                cursor.execute(
                    """
                    UPDATE perusahaan
                    SET nama_perusahaan = %s, alamat = %s, jarak_km = %s, rating = %s, website = %s
                    WHERE id_perusahaan = %s
                    """,
                    (nama, alamat, jarak_km, rating, website, id_perusahaan),
                )

        return jsonify({"status": "ok", "id_perusahaan": id_perusahaan})
    except ValueError as err:
        return jsonify({"error": str(err)}), 400
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] PUT /api/admin/perusahaan/{id_perusahaan}: {err}")
        return jsonify({"error": "Gagal memperbarui perusahaan."}), 500


@app.route("/api/admin/perusahaan/<int:id_perusahaan>", methods=["DELETE"])
@admin_required
def admin_delete_perusahaan(id_perusahaan):
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT id_perusahaan FROM perusahaan WHERE id_perusahaan = %s",
                    (id_perusahaan,),
                )
                if not cursor.fetchone():
                    return jsonify({"error": "Perusahaan tidak ditemukan."}), 404

                cursor.execute(
                    "SELECT COUNT(*) AS total FROM lowongan_magang WHERE id_perusahaan = %s",
                    (id_perusahaan,),
                )
                if cursor.fetchone()["total"] > 0:
                    return jsonify({
                        "error": "Perusahaan masih memiliki lowongan terdaftar. Hapus lowongannya terlebih dahulu."
                    }), 409

                cursor.execute(
                    "DELETE FROM perusahaan WHERE id_perusahaan = %s",
                    (id_perusahaan,),
                )

        return jsonify({"status": "ok", "id_perusahaan": id_perusahaan})
    except pymysql.err.IntegrityError:
        return jsonify({
            "error": "Perusahaan tidak bisa dihapus karena masih terhubung ke data lain."
        }), 409
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] DELETE /api/admin/perusahaan/{id_perusahaan}: {err}")
        return jsonify({"error": "Gagal menghapus perusahaan."}), 500


# ============================================================
# API ADMIN — LOWONGAN MAGANG (CRUD)
# ============================================================
@app.route("/api/admin/lowongan", methods=["GET"])
@admin_required
def admin_list_lowongan():
    sql = """
        SELECT
            l.id_lowongan,
            l.id_perusahaan,
            p.nama_perusahaan,
            l.judul_posisi,
            l.bidang,
            l.mode_kerja,
            l.uang_saku_juta   AS uang_saku,
            l.jam_kerja_minggu AS jam_kerja,
            l.kuota,
            l.status_aktif
        FROM lowongan_magang l
        JOIN perusahaan p ON l.id_perusahaan = p.id_perusahaan
        ORDER BY l.id_lowongan DESC
    """
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(sql)
                rows = cursor.fetchall()

        return jsonify({
            "lowongan": [
                {
                    "id_lowongan": int(r["id_lowongan"]),
                    "id_perusahaan": int(r["id_perusahaan"]),
                    "nama_perusahaan": r["nama_perusahaan"],
                    "judul_posisi": r["judul_posisi"],
                    "bidang": r["bidang"],
                    "mode_kerja": r["mode_kerja"],
                    "uang_saku": float(r["uang_saku"]),
                    "jam_kerja": int(r["jam_kerja"]),
                    "kuota": int(r["kuota"]) if r["kuota"] is not None else 1,
                    "status_aktif": bool(r["status_aktif"]),
                }
                for r in rows
            ]
        })
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] GET /api/admin/lowongan: {err}")
        return jsonify({"error": "Gagal mengambil data lowongan."}), 500


@app.route("/api/admin/lowongan", methods=["POST"])
@admin_required
def admin_create_lowongan():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body harus berupa JSON valid."}), 400

    try:
        id_perusahaan = _parse_int(payload.get("id_perusahaan"), "id_perusahaan", min_val=1)
        judul = _parse_text(payload.get("judul_posisi"), "judul_posisi", 100, required=True)
        bidang = _parse_text(payload.get("bidang"), "bidang", 50, required=True)
        mode_kerja = str(payload.get("mode_kerja") or "").strip()
        if mode_kerja not in MODE_KERJA_VALID:
            raise ValueError("Mode kerja harus salah satu dari: WFO, Hybrid, WFH.")
        uang_saku = _parse_float(payload.get("uang_saku"), "uang_saku", min_val=0.0, max_val=99.99)
        jam_kerja = _parse_int(payload.get("jam_kerja"), "jam_kerja", min_val=1, max_val=168)
        kuota = _parse_int(payload.get("kuota", 1), "kuota", min_val=1, max_val=999)
        status_aktif = 1 if _parse_bool(payload.get("status_aktif"), default=True) else 0

        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT id_perusahaan FROM perusahaan WHERE id_perusahaan = %s",
                    (id_perusahaan,),
                )
                if not cursor.fetchone():
                    return jsonify({"error": "Perusahaan yang dipilih tidak ditemukan."}), 400

                cursor.execute(
                    """
                    INSERT INTO lowongan_magang
                        (id_perusahaan, judul_posisi, bidang, mode_kerja,
                         uang_saku_juta, jam_kerja_minggu, kuota, status_aktif)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (id_perusahaan, judul, bidang, mode_kerja, uang_saku, jam_kerja, kuota, status_aktif),
                )
                new_id = cursor.lastrowid

        return jsonify({"status": "ok", "id_lowongan": int(new_id)}), 201
    except ValueError as err:
        return jsonify({"error": str(err)}), 400
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] POST /api/admin/lowongan: {err}")
        return jsonify({"error": "Gagal menambah lowongan."}), 500


@app.route("/api/admin/lowongan/<int:id_lowongan>", methods=["PUT"])
@admin_required
def admin_update_lowongan(id_lowongan):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body harus berupa JSON valid."}), 400

    try:
        id_perusahaan = _parse_int(payload.get("id_perusahaan"), "id_perusahaan", min_val=1)
        judul = _parse_text(payload.get("judul_posisi"), "judul_posisi", 100, required=True)
        bidang = _parse_text(payload.get("bidang"), "bidang", 50, required=True)
        mode_kerja = str(payload.get("mode_kerja") or "").strip()
        if mode_kerja not in MODE_KERJA_VALID:
            raise ValueError("Mode kerja harus salah satu dari: WFO, Hybrid, WFH.")
        uang_saku = _parse_float(payload.get("uang_saku"), "uang_saku", min_val=0.0, max_val=99.99)
        jam_kerja = _parse_int(payload.get("jam_kerja"), "jam_kerja", min_val=1, max_val=168)
        kuota = _parse_int(payload.get("kuota", 1), "kuota", min_val=1, max_val=999)
        status_aktif = 1 if _parse_bool(payload.get("status_aktif"), default=True) else 0

        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "SELECT id_lowongan FROM lowongan_magang WHERE id_lowongan = %s",
                    (id_lowongan,),
                )
                if not cursor.fetchone():
                    return jsonify({"error": "Lowongan tidak ditemukan."}), 404

                cursor.execute(
                    "SELECT id_perusahaan FROM perusahaan WHERE id_perusahaan = %s",
                    (id_perusahaan,),
                )
                if not cursor.fetchone():
                    return jsonify({"error": "Perusahaan yang dipilih tidak ditemukan."}), 400

                cursor.execute(
                    """
                    UPDATE lowongan_magang
                    SET id_perusahaan = %s, judul_posisi = %s, bidang = %s, mode_kerja = %s,
                        uang_saku_juta = %s, jam_kerja_minggu = %s, kuota = %s, status_aktif = %s
                    WHERE id_lowongan = %s
                    """,
                    (
                        id_perusahaan, judul, bidang, mode_kerja,
                        uang_saku, jam_kerja, kuota, status_aktif, id_lowongan,
                    ),
                )

        return jsonify({"status": "ok", "id_lowongan": id_lowongan})
    except ValueError as err:
        return jsonify({"error": str(err)}), 400
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] PUT /api/admin/lowongan/{id_lowongan}: {err}")
        return jsonify({"error": "Gagal memperbarui lowongan."}), 500


@app.route("/api/admin/lowongan/<int:id_lowongan>", methods=["DELETE"])
@admin_required
def admin_delete_lowongan(id_lowongan):
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM lowongan_magang WHERE id_lowongan = %s",
                    (id_lowongan,),
                )
                if cursor.rowcount == 0:
                    return jsonify({"error": "Lowongan tidak ditemukan."}), 404

        return jsonify({"status": "ok", "id_lowongan": id_lowongan})
    except pymysql.err.IntegrityError:
        return jsonify({
            "error": "Lowongan masih direferensikan oleh data bookmark. Nonaktifkan statusnya sebagai alternatif."
        }), 409
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] DELETE /api/admin/lowongan/{id_lowongan}: {err}")
        return jsonify({"error": "Gagal menghapus lowongan."}), 500


# ============================================================
# API ADMIN — PARAMETER KURVA FUZZY
# ============================================================
@app.route("/api/admin/fuzzy-kurva", methods=["GET"])
@admin_required
def admin_list_fuzzy_kurva():
    try:
        return jsonify({"kurva": fetch_fuzzy_kurva_list()})
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] GET /api/admin/fuzzy-kurva: {err}")
        return jsonify({"error": "Gagal mengambil data kurva fuzzy."}), 500


@app.route("/api/admin/fuzzy-kurva/<int:id_var>", methods=["PUT"])
@admin_required
def admin_update_fuzzy_kurva(id_var):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "Request body harus berupa JSON valid."}), 400

    try:
        tipe_kurva = str(payload.get("tipe_kurva") or "").strip()
        if tipe_kurva not in TIPE_KURVA_VALID:
            raise ValueError("Tipe kurva tidak valid.")

        batas_a = _parse_float(payload.get("batas_a"), "batas_a", min_val=-9999.99, max_val=9999.99)
        batas_b = _parse_float(payload.get("batas_b"), "batas_b", min_val=-9999.99, max_val=9999.99)

        if tipe_kurva in ("bahu_kiri", "bahu_kanan"):
            batas_c = None
            batas_d = None
        elif tipe_kurva == "segitiga":
            batas_c = _parse_float(payload.get("batas_c"), "batas_c", min_val=-9999.99, max_val=9999.99)
            batas_d = None
        else:
            batas_c = _parse_float(payload.get("batas_c"), "batas_c", min_val=-9999.99, max_val=9999.99)
            batas_d = _parse_float(payload.get("batas_d"), "batas_d", min_val=-9999.99, max_val=9999.99)

        validasi_parameter_kurva(tipe_kurva, batas_a, batas_b, batas_c, batas_d)

        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute("SELECT id_var FROM fuzzy_variabel WHERE id_var = %s", (id_var,))
                if not cursor.fetchone():
                    return jsonify({"error": "Parameter kurva tidak ditemukan."}), 404

                cursor.execute(
                    """
                    UPDATE fuzzy_variabel
                    SET tipe_kurva = %s, batas_a = %s, batas_b = %s, batas_c = %s, batas_d = %s
                    WHERE id_var = %s
                    """,
                    (tipe_kurva, batas_a, batas_b, batas_c, batas_d, id_var),
                )

        return jsonify({"status": "ok", "id_var": id_var})
    except ValueError as err:
        return jsonify({"error": str(err)}), 400
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] PUT /api/admin/fuzzy-kurva/{id_var}: {err}")
        return jsonify({"error": "Gagal memperbarui parameter kurva fuzzy."}), 500


# ============================================================
# API ADMIN — RIWAYAT PENCARIAN
# ============================================================
@app.route("/api/admin/riwayat", methods=["GET"])
@admin_required
def admin_list_riwayat():
    sql = """
        SELECT
            r.id_riwayat,
            r.id_user,
            u.nama,
            u.email,
            u.role,
            r.kriteria_json,
            r.operator_logika,
            r.jumlah_hasil,
            r.waktu_cari
        FROM riwayat_pencarian r
        LEFT JOIN users u ON r.id_user = u.id_user
        ORDER BY r.waktu_cari DESC, r.id_riwayat DESC
        LIMIT 100
    """
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(sql)
                rows = cursor.fetchall()

        return jsonify({
            "riwayat": [
                {
                    "id_riwayat": int(r["id_riwayat"]),
                    "id_user": int(r["id_user"]) if r["id_user"] is not None else None,
                    "nama_user": r["nama"] or "Pengunjung (Tamu)",
                    "email_user": r["email"],
                    "role_user": r["role"] or "tamu",
                    "kriteria": _safe_json_loads(r["kriteria_json"]),
                    "operator_logika": r["operator_logika"],
                    "jumlah_hasil": int(r["jumlah_hasil"]),
                    "waktu_cari": _format_dt(r["waktu_cari"]),
                }
                for r in rows
            ]
        })
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] GET /api/admin/riwayat: {err}")
        return jsonify({"error": "Gagal mengambil data riwayat pencarian."}), 500


@app.route("/api/admin/riwayat/<int:id_riwayat>", methods=["DELETE"])
@admin_required
def admin_delete_riwayat(id_riwayat):
    try:
        with get_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(
                    "DELETE FROM riwayat_pencarian WHERE id_riwayat = %s",
                    (id_riwayat,),
                )
                if cursor.rowcount == 0:
                    return jsonify({"error": "Riwayat tidak ditemukan."}), 404

        return jsonify({"status": "ok", "id_riwayat": id_riwayat})
    except pymysql.MySQLError as err:
        print(f"[DB ERROR] DELETE /api/admin/riwayat/{id_riwayat}: {err}")
        return jsonify({"error": "Gagal menghapus riwayat pencarian."}), 500


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)