import pymysql
from pymysql.cursors import DictCursor

from backend.config import Config


def get_connection():
    return pymysql.connect(
        host=Config.DB_HOST,
        port=Config.DB_PORT,
        user=Config.DB_USER,
        password=Config.DB_PASSWORD,
        database=Config.DB_NAME,
        charset="utf8mb4",
        cursorclass=DictCursor,
        autocommit=True,
    )


def _to_float_or_none(val):
    return float(val) if val is not None else None


def fetch_fuzzy_rule_map():
    """Mengambil parameter kurva fuzzy sebagai dict {(variabel, himpunan): param}."""
    sql = """
        SELECT id_var, nama_variabel, nama_himpunan, tipe_kurva,
               batas_a, batas_b, batas_c, batas_d
        FROM fuzzy_variabel
        ORDER BY nama_variabel ASC, id_var ASC
    """
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql)
            rows = cursor.fetchall()

    rule_map = {}
    for row in rows:
        key = (row["nama_variabel"], row["nama_himpunan"])
        rule_map[key] = {
            "id_var": int(row["id_var"]),
            "tipe_kurva": row["tipe_kurva"],
            "batas_a": float(row["batas_a"]),
            "batas_b": float(row["batas_b"]),
            "batas_c": _to_float_or_none(row["batas_c"]),
            "batas_d": _to_float_or_none(row["batas_d"]),
        }
    return rule_map


def fetch_fuzzy_kurva_list():
    """Mengambil seluruh parameter kurva fuzzy sebagai list siap JSON."""
    sql = """
        SELECT id_var, nama_variabel, nama_himpunan, tipe_kurva,
               batas_a, batas_b, batas_c, batas_d
        FROM fuzzy_variabel
        ORDER BY nama_variabel ASC, id_var ASC
    """
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql)
            rows = cursor.fetchall()

    return [
        {
            "id_var": int(r["id_var"]),
            "nama_variabel": r["nama_variabel"],
            "nama_himpunan": r["nama_himpunan"],
            "tipe_kurva": r["tipe_kurva"],
            "batas_a": float(r["batas_a"]),
            "batas_b": float(r["batas_b"]),
            "batas_c": _to_float_or_none(r["batas_c"]),
            "batas_d": _to_float_or_none(r["batas_d"]),
        }
        for r in rows
    ]


def fetch_lowongan_candidates(bidang=None, mode_kerja=None, only_active=True):
    """Pre-filtering SQL (crisp) + penyeragaman nama kolom untuk mesin fuzzy."""
    where_clauses = []
    params = []

    if only_active:
        where_clauses.append("l.status_aktif = 1")
    if bidang and bidang != "Semua":
        where_clauses.append("l.bidang = %s")
        params.append(bidang)
    if mode_kerja and mode_kerja != "Semua":
        where_clauses.append("l.mode_kerja = %s")
        params.append(mode_kerja)

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""

    sql = f"""
        SELECT
            l.id_lowongan,
            l.id_perusahaan,
            p.nama_perusahaan,
            p.alamat,
            l.judul_posisi,
            l.bidang,
            l.mode_kerja,
            l.uang_saku_juta AS uang_saku,
            p.jarak_km       AS jarak_km,
            l.jam_kerja_minggu AS jam_kerja,
            p.rating         AS rating,
            l.kuota,
            l.status_aktif
        FROM lowongan_magang l
        JOIN perusahaan p ON l.id_perusahaan = p.id_perusahaan
        {where_sql}
        ORDER BY l.id_lowongan ASC
    """
    with get_connection() as conn:
        with conn.cursor() as cursor:
            cursor.execute(sql, params)
            rows = cursor.fetchall()

    return [
        {
            "id_lowongan": int(r["id_lowongan"]),
            "id_perusahaan": int(r["id_perusahaan"]),
            "nama_perusahaan": r["nama_perusahaan"],
            "alamat": r["alamat"],
            "judul_posisi": r["judul_posisi"],
            "bidang": r["bidang"],
            "mode_kerja": r["mode_kerja"],
            "uang_saku": float(r["uang_saku"]),
            "jarak_km": float(r["jarak_km"]),
            "jam_kerja": int(r["jam_kerja"]),
            "rating": float(r["rating"]),
            "kuota": int(r["kuota"]),
            "status_aktif": bool(r["status_aktif"]),
        }
        for r in rows
    ]