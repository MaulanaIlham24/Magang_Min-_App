VARIABEL_VALID = ("uang_saku", "jarak_km", "jam_kerja", "rating")
NILAI_ABAIKAN = (None, "", "Abaikan", "Semua")


def validasi_parameter_kurva(tipe_kurva, batas_a, batas_b, batas_c=None, batas_d=None):
    """Memastikan urutan batas kurva valid agar tidak terjadi pembagian dengan nol."""
    a = float(batas_a)
    b = float(batas_b)

    if tipe_kurva in ("bahu_kiri", "bahu_kanan"):
        if a >= b:
            raise ValueError(f"Kurva {tipe_kurva} wajib memenuhi batas_a < batas_b.")
    elif tipe_kurva == "segitiga":
        if batas_c is None:
            raise ValueError("Kurva segitiga wajib memiliki batas_c.")
        c = float(batas_c)
        if not (a < b < c):
            raise ValueError("Kurva segitiga wajib memenuhi batas_a < batas_b < batas_c.")
    elif tipe_kurva == "trapesium":
        if batas_c is None or batas_d is None:
            raise ValueError("Kurva trapesium wajib memiliki batas_c dan batas_d.")
        c = float(batas_c)
        d = float(batas_d)
        if not (a < b <= c < d):
            raise ValueError("Kurva trapesium wajib memenuhi batas_a < batas_b <= batas_c < batas_d.")
    else:
        raise ValueError(f"Tipe kurva tidak dikenali: {tipe_kurva}")


def hitung_keanggotaan(x, tipe_kurva, batas_a, batas_b, batas_c=None, batas_d=None, **_):
    """Menghitung derajat keanggotaan mu(x) dalam rentang [0.0, 1.0]."""
    validasi_parameter_kurva(tipe_kurva, batas_a, batas_b, batas_c, batas_d)
    x = float(x)
    a = float(batas_a)
    b = float(batas_b)

    if tipe_kurva == "bahu_kiri":
        if x <= a:
            return 1.0
        if x >= b:
            return 0.0
        return round((b - x) / (b - a), 4)

    if tipe_kurva == "bahu_kanan":
        if x <= a:
            return 0.0
        if x >= b:
            return 1.0
        return round((x - a) / (b - a), 4)

    if tipe_kurva == "segitiga":
        c = float(batas_c)
        if x <= a or x >= c:
            return 0.0
        if a < x <= b:
            return round((x - a) / (b - a), 4)
        return round((c - x) / (c - b), 4)

    # trapesium
    c = float(batas_c)
    d = float(batas_d)
    if x <= a or x >= d:
        return 0.0
    if b <= x <= c:
        return 1.0
    if a < x < b:
        return round((x - a) / (b - a), 4)
    return round((d - x) / (d - c), 4)


def kumpulkan_leaf_kriteria(node):
    """Mengambil daftar unik pasangan (variabel, himpunan) dari pohon ekspresi."""
    if not isinstance(node, dict):
        raise ValueError("Format ekspresi fuzzy tidak valid.")

    if "var" in node and "set" in node:
        return [(node["var"], node["set"])]

    items = node.get("items")
    if not isinstance(items, list) or len(items) == 0:
        raise ValueError("Node operator harus memiliki list 'items' yang tidak kosong.")

    leaf_unik = []
    for child in items:
        for pair in kumpulkan_leaf_kriteria(child):
            if pair not in leaf_unik:
                leaf_unik.append(pair)
    return leaf_unik


def evaluasi_ekspresi(node, mu_cache):
    """Mengevaluasi pohon ekspresi AND (MIN) / OR (MAX) secara rekursif."""
    if "var" in node and "set" in node:
        return mu_cache[(node["var"], node["set"])]

    op = str(node.get("op", "")).upper()
    items = node.get("items")
    if not isinstance(items, list) or len(items) == 0:
        raise ValueError("Node operator harus memiliki list 'items' yang tidak kosong.")

    nilai_anak = [evaluasi_ekspresi(child, mu_cache) for child in items]
    if op == "AND":
        return min(nilai_anak)
    if op == "OR":
        return max(nilai_anak)
    raise ValueError(f"Operator logika tidak didukung: {op}")


def proses_fuzzy_tahani(daftar_lowongan, rule_kurva, kriteria_fuzzy=None, operator="AND", ekspresi=None):
    """Menjalankan perhitungan Fuzzy Database Model Tahani untuk daftar kandidat."""
    if ekspresi is None:
        kriteria_aktif = {
            var: himpunan
            for var, himpunan in (kriteria_fuzzy or {}).items()
            if himpunan not in NILAI_ABAIKAN
        }
        if not kriteria_aktif:
            raise ValueError("Pilih minimal 1 kriteria fuzzy.")

        op_label = str(operator).upper()
        if op_label not in ("AND", "OR"):
            raise ValueError("Operator harus 'AND' atau 'OR'.")

        ekspresi = {
            "op": op_label,
            "items": [{"var": var, "set": himpunan} for var, himpunan in kriteria_aktif.items()],
        }
    else:
        op_label = "CAMPURAN"

    leaf_kriteria = kumpulkan_leaf_kriteria(ekspresi)
    if not leaf_kriteria:
        raise ValueError("Pilih minimal 1 kriteria fuzzy.")

    for var, himpunan in leaf_kriteria:
        if var not in VARIABEL_VALID:
            raise ValueError(f"Variabel fuzzy tidak dikenal: {var}")
        if (var, himpunan) not in rule_kurva:
            raise ValueError(f"Himpunan '{himpunan}' tidak ditemukan untuk variabel '{var}'.")

    hasil = []
    dieliminasi = []

    for row in daftar_lowongan:
        mu_cache = {}
        detail_mu = {}
        for var, himpunan in leaf_kriteria:
            param = rule_kurva[(var, himpunan)]
            mu_val = hitung_keanggotaan(row[var], **param)
            mu_cache[(var, himpunan)] = mu_val
            key = var if var not in detail_mu else f"{var}__{himpunan}"
            detail_mu[key] = {"himpunan": himpunan, "mu": mu_val}

        kumpulan_mu = [mu_cache[pair] for pair in leaf_kriteria]
        fire_strength = round(evaluasi_ekspresi(ekspresi, mu_cache), 4)
        rata_mu = round(sum(kumpulan_mu) / len(kumpulan_mu), 4)

        if fire_strength > 0:
            penentu = [
                var for var, info in detail_mu.items()
                if info["mu"] == fire_strength
            ]
            hasil.append({
                "id_lowongan": row["id_lowongan"],
                "id_perusahaan": row["id_perusahaan"],
                "nama_perusahaan": row["nama_perusahaan"],
                "judul_posisi": row["judul_posisi"],
                "bidang": row["bidang"],
                "mode_kerja": row["mode_kerja"],
                "kuota": row.get("kuota"),
                "data_crisp": {
                    "uang_saku": row["uang_saku"],
                    "jarak_km": row["jarak_km"],
                    "jam_kerja": row["jam_kerja"],
                    "rating": row["rating"],
                },
                "detail_mu": detail_mu,
                "penentu_fire_strength": penentu,
                "fire_strength": fire_strength,
                "persentase_cocok": round(fire_strength * 100, 2),
                "rata_mu": rata_mu,
            })
        else:
            nol = [
                f"{var} ({info['himpunan']}) = 0.0"
                for var, info in detail_mu.items()
                if info["mu"] == 0.0
            ]
            dieliminasi.append({
                "id_lowongan": row["id_lowongan"],
                "nama_perusahaan": row["nama_perusahaan"],
                "judul_posisi": row["judul_posisi"],
                "alasan": ", ".join(nol) if nol else "Kombinasi kriteria menghasilkan skor 0.0",
                "fire_strength": 0.0,
            })

    # Urutkan menurun: Fire Strength -> rata-rata mu -> rating -> uang saku -> id_lowongan
    hasil.sort(
        key=lambda r: (
            -r["fire_strength"],
            -r["rata_mu"],
            -r["data_crisp"]["rating"],
            -r["data_crisp"]["uang_saku"],
            r["id_lowongan"],
        )
    )
    for idx, item in enumerate(hasil, start=1):
        item["peringkat"] = idx

    return {
        "meta": {
            "total_kandidat_sql": len(daftar_lowongan),
            "total_direkomendasikan": len(hasil),
            "operator": op_label,
            "kriteria_aktif": [f"{var}={himp}" for var, himp in leaf_kriteria],
        },
        "hasil": hasil,
        "dieliminasi": dieliminasi,
    }