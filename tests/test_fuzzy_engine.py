import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from backend.services.fuzzy_engine import (
    hitung_keanggotaan,
    proses_fuzzy_tahani,
    validasi_parameter_kurva,
)

RULE_KURVA_UJI = {
    ("uang_saku", "Rendah"): {"tipe_kurva": "bahu_kiri",  "batas_a": 1.0,  "batas_b": 2.0},
    ("uang_saku", "Sedang"): {"tipe_kurva": "trapesium",  "batas_a": 1.0,  "batas_b": 2.0,  "batas_c": 2.5,  "batas_d": 3.5},
    ("uang_saku", "Tinggi"): {"tipe_kurva": "bahu_kanan", "batas_a": 2.5,  "batas_b": 3.5},
    ("jarak_km",  "Dekat"):  {"tipe_kurva": "bahu_kiri",  "batas_a": 2.0,  "batas_b": 6.0},
    ("jarak_km",  "Sedang"): {"tipe_kurva": "trapesium",  "batas_a": 2.0,  "batas_b": 6.0,  "batas_c": 8.0,  "batas_d": 12.0},
    ("jarak_km",  "Jauh"):   {"tipe_kurva": "bahu_kanan", "batas_a": 8.0,  "batas_b": 12.0},
    ("jam_kerja", "Ringan"): {"tipe_kurva": "bahu_kiri",  "batas_a": 20.0, "batas_b": 30.0},
    ("jam_kerja", "Normal"): {"tipe_kurva": "trapesium",  "batas_a": 20.0, "batas_b": 30.0, "batas_c": 35.0, "batas_d": 45.0},
    ("jam_kerja", "Padat"):  {"tipe_kurva": "bahu_kanan", "batas_a": 35.0, "batas_b": 45.0},
    ("rating",    "Kurang"): {"tipe_kurva": "bahu_kiri",  "batas_a": 2.5,  "batas_b": 3.5},
    ("rating",    "Cukup"):  {"tipe_kurva": "segitiga",   "batas_a": 2.5,  "batas_b": 3.5,  "batas_c": 4.5},
    ("rating",    "Tinggi"): {"tipe_kurva": "bahu_kanan", "batas_a": 3.5,  "batas_b": 4.5},
}

DATA_UJI = [
    {"id_lowongan": 1, "id_perusahaan": 1, "nama_perusahaan": "PT Nusantara Tech",     "judul_posisi": "Software Engineer Intern", "bidang": "IT",        "mode_kerja": "Hybrid", "uang_saku": 3.2, "jarak_km": 3.0,  "jam_kerja": 25, "rating": 4.6},
    {"id_lowongan": 2, "id_perusahaan": 2, "nama_perusahaan": "CV Kreasi Digital",     "judul_posisi": "UI/UX Designer Intern",    "bidang": "Desain",    "mode_kerja": "WFO",    "uang_saku": 2.8, "jarak_km": 4.0,  "jam_kerja": 20, "rating": 4.2},
    {"id_lowongan": 3, "id_perusahaan": 3, "nama_perusahaan": "PT Maju Bersama",       "judul_posisi": "Data Analyst Intern",      "bidang": "IT",        "mode_kerja": "Hybrid", "uang_saku": 4.0, "jarak_km": 7.0,  "jam_kerja": 40, "rating": 4.4},
    {"id_lowongan": 4, "id_perusahaan": 4, "nama_perusahaan": "Studio Sinar Grafika",  "judul_posisi": "Graphic Designer Intern",  "bidang": "Desain",    "mode_kerja": "WFO",    "uang_saku": 1.5, "jarak_km": 1.5,  "jam_kerja": 24, "rating": 3.8},
    {"id_lowongan": 5, "id_perusahaan": 5, "nama_perusahaan": "PT Awan Mandiri",       "judul_posisi": "Backend Developer Intern", "bidang": "IT",        "mode_kerja": "Hybrid", "uang_saku": 3.0, "jarak_km": 5.0,  "jam_kerja": 32, "rating": 4.0},
    {"id_lowongan": 6, "id_perusahaan": 6, "nama_perusahaan": "Karya Media Nusantara", "judul_posisi": "Social Media Intern",      "bidang": "Marketing", "mode_kerja": "WFO",    "uang_saku": 2.2, "jarak_km": 10.0, "jam_kerja": 38, "rating": 3.2},
]


class TestFuzzyTahani(unittest.TestCase):
    def test_partisi_ruspini_uang_saku(self):
        mu_r = hitung_keanggotaan(3.2, **RULE_KURVA_UJI[("uang_saku", "Rendah")])
        mu_s = hitung_keanggotaan(3.2, **RULE_KURVA_UJI[("uang_saku", "Sedang")])
        mu_t = hitung_keanggotaan(3.2, **RULE_KURVA_UJI[("uang_saku", "Tinggi")])
        self.assertAlmostEqual(mu_r, 0.0, places=4)
        self.assertAlmostEqual(mu_s, 0.3, places=4)
        self.assertAlmostEqual(mu_t, 0.7, places=4)
        self.assertAlmostEqual(mu_r + mu_s + mu_t, 1.0, places=4)

    def test_validasi_kurva_salah(self):
        with self.assertRaises(ValueError):
            validasi_parameter_kurva("bahu_kiri", 5.0, 5.0)
        with self.assertRaises(ValueError):
            validasi_parameter_kurva("segitiga", 2.0, 4.0, 3.0)

    def test_skenario_1_and(self):
        res = proses_fuzzy_tahani(
            DATA_UJI,
            RULE_KURVA_UJI,
            kriteria_fuzzy={"uang_saku": "Tinggi", "jarak_km": "Dekat", "jam_kerja": "Ringan"},
            operator="AND",
        )
        urutan = [(r["nama_perusahaan"], r["fire_strength"]) for r in res["hasil"]]
        self.assertEqual(urutan, [("PT Nusantara Tech", 0.5), ("CV Kreasi Digital", 0.3)])
        self.assertEqual(len(res["dieliminasi"]), 4)

    def test_skenario_2_or_tie_breaker(self):
        res = proses_fuzzy_tahani(
            DATA_UJI,
            RULE_KURVA_UJI,
            kriteria_fuzzy={"uang_saku": "Tinggi", "jarak_km": "Dekat", "jam_kerja": "Ringan"},
            operator="OR",
        )
        urutan = [(r["nama_perusahaan"], r["fire_strength"], r["rata_mu"]) for r in res["hasil"]]
        self.assertEqual(urutan, [
            ("CV Kreasi Digital", 1.0, 0.6),
            ("Studio Sinar Grafika", 1.0, 0.5333),
            ("PT Maju Bersama", 1.0, 0.3333),
            ("PT Nusantara Tech", 0.75, 0.65),
            ("PT Awan Mandiri", 0.5, 0.25),
        ])
        self.assertEqual([d["nama_perusahaan"] for d in res["dieliminasi"]], ["Karya Media Nusantara"])

    def test_skenario_3_filter_crisp_it(self):
        hanya_it = [d for d in DATA_UJI if d["bidang"] == "IT"]
        res = proses_fuzzy_tahani(
            hanya_it,
            RULE_KURVA_UJI,
            kriteria_fuzzy={"uang_saku": "Tinggi", "rating": "Tinggi", "jarak_km": "Dekat"},
            operator="AND",
        )
        urutan = [(r["nama_perusahaan"], r["fire_strength"]) for r in res["hasil"]]
        self.assertEqual(urutan, [("PT Nusantara Tech", 0.7), ("PT Awan Mandiri", 0.25)])
        self.assertEqual([d["nama_perusahaan"] for d in res["dieliminasi"]], ["PT Maju Bersama"])

    def test_skenario_4_campuran(self):
        ekspresi = {
            "op": "AND",
            "items": [
                {
                    "op": "OR",
                    "items": [
                        {"var": "uang_saku", "set": "Tinggi"},
                        {"var": "rating", "set": "Tinggi"},
                    ],
                },
                {"var": "jarak_km", "set": "Dekat"},
            ],
        }
        res = proses_fuzzy_tahani(DATA_UJI, RULE_KURVA_UJI, ekspresi=ekspresi)
        urutan = [(r["nama_perusahaan"], r["fire_strength"]) for r in res["hasil"]]
        self.assertEqual(urutan, [
            ("PT Nusantara Tech", 0.75),
            ("CV Kreasi Digital", 0.5),
            ("Studio Sinar Grafika", 0.3),
            ("PT Awan Mandiri", 0.25),
        ])

    def test_semua_kriteria_diabaikan(self):
        with self.assertRaises(ValueError):
            proses_fuzzy_tahani(DATA_UJI, RULE_KURVA_UJI, kriteria_fuzzy={"uang_saku": "Abaikan"})


if __name__ == "__main__":
    unittest.main(verbosity=2)