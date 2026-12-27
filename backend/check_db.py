import os
import sys

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.db import fetch_fuzzy_rule_map, fetch_lowongan_candidates, get_connection


def main():
    print("=== 1. Cek Jumlah Baris di XAMPP ===")
    with get_connection() as conn:
        with conn.cursor() as cursor:
            for tbl in ("perusahaan", "lowongan_magang", "fuzzy_variabel"):
                cursor.execute(f"SELECT COUNT(*) AS total FROM {tbl}")
                print(f"- {tbl}: {cursor.fetchone()['total']} baris")

    print("\n=== 2. Cek Baca Data & Tipe Data ===")
    rules = fetch_fuzzy_rule_map()
    candidates = fetch_lowongan_candidates(only_active=True)
    sample = candidates[0]
    print(f"- Rule kurva terbaca: {len(rules)} baris (seharusnya 12)")
    print(f"- Lowongan aktif: {len(candidates)} baris (seharusnya 28)")
    print(f"- Contoh #1: {sample['nama_perusahaan']} - {sample['judul_posisi']}")
    print(f"- uang_saku={sample['uang_saku']} ({type(sample['uang_saku']).__name__})")
    print(f"- jarak_km={sample['jarak_km']} ({type(sample['jarak_km']).__name__})")
    print(f"- rating={sample['rating']} ({type(sample['rating']).__name__})")


if __name__ == "__main__":
    main()