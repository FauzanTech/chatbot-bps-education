"""Ambil data dari WebAPI BPS.
Cari ID variabel:  python bps.py penduduk
"""
import csv
import os
import re
import sys
from pathlib import Path
from dotenv import load_dotenv

import pandas as pd
import requests

load_dotenv()

DOMAIN = "7309"  # Kabupaten Pangkep
DASAR = "https://webapi.bps.go.id/v1/api/list"


def panggil(model, **param):
    jalur = "".join(f"/{k}/{v}" for k, v in param.items())
    url = f"{DASAR}/model/{model}/domain/{DOMAIN}{jalur}/key/{os.environ['BPS_API_KEY']}/"
    r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
    if not r.ok:  # jangan cetak URL, karena berisi key
        raise RuntimeError(f"WebAPI BPS menolak: HTTP {r.status_code}")
    return r.json()


def semua(model, **param):
    halaman, total, hasil = 1, 1, []
    while halaman <= total:
        isi = panggil(model, page=halaman, **param)
        if isi.get("data-availability") != "available":
            break
        total = isi["data"][0]["pages"]
        hasil += isi["data"][1]
        halaman += 1
    return hasil


def rapikan(teks):
    """Buang tag HTML dan tanda yang mengganggu grafik."""
    return re.sub(r"[.:\[\]]", "", re.sub(r"<[^>]+>", "", str(teks))).strip()


def ambil_satu_tahun(var_id, baru):
    """(label variabel, tabel) untuk satu tahun, atau None."""
    d = panggil("data", var=var_id, th=baru["th_id"])
    if d.get("data-availability") != "available":
        return None
    var = d["var"][0]
    baris = {}
    for v in d["vervar"]:
        for tv in d.get("turvar") or [{"val": 0, "label": ""}]:
            for tt in d.get("turtahun") or [{"val": 0, "label": ""}]:
                kunci = f"{v['val']}{var['val']}{tv['val']}{baru['th_id']}{tt['val']}"
                if kunci in d["datacontent"]:
                    rinci = [rapikan(tv["label"]), rapikan(tt["label"])]
                    kolom = ", ".join(x for x in rinci if x and x not in ("Tidak ada", "Tahun"))
                    baris.setdefault(rapikan(v["label"]), {})[kolom or "Nilai"] = d["datacontent"][kunci]
    if not baris:
        return None
    judul = f"{var['label']} ({var.get('unit', '')})"
    return judul, pd.DataFrame.from_dict(baris, orient="index")


def pilih_tahun(tanya, ada):
    """Tahun yang diminta. ada = daftar tahun tersedia, urut naik."""
    disebut = re.findall(r"\b(?:19|20)\d{2}\b", tanya)
    if len(disebut) == 2 and re.search(r"sampai|hingga|s\.?d\.?|\d\s*-\s*\d", tanya, re.I):
        awal, akhir = sorted(map(int, disebut))
        return [str(t) for t in range(awal, akhir + 1)]
    if disebut:
        return sorted(set(disebut))
    if re.search(r"tren|per tahun|antar ?tahun|tiap tahun|dari tahun ke tahun", tanya, re.I):
        return ada[-5:]
    return ada[-1:]


def ambil_data(var_id, tanya=""):
    """(judul, tabel); kolom menjadi tahun jika lebih dari satu tahun diminta."""
    daftar = {str(t["th"]): t for t in semua("th", var=var_id)}
    if not daftar:
        return None
    ada = sorted(daftar)
    diminta = pilih_tahun(tanya, ada)
    hasil, judul = {}, ""
    for th in diminta:
        satu = ambil_satu_tahun(var_id, daftar[th]) if th in daftar else None
        if satu:
            judul, hasil[th] = satu
    kosong = [th for th in diminta if th not in hasil]
    catatan = f". Belum tersedia: {', '.join(kosong)}" if kosong else ""
    if not hasil:
        return f"Data belum tersedia{catatan}. Tahun yang ada: {', '.join(ada)}", pd.DataFrame()
    if len(hasil) == 1:
        th, tabel = next(iter(hasil.items()))
        return f"{judul}, tahun {th}{catatan}", tabel
    rinci = re.search(r"laki|perempuan|kelamin", tanya, re.I)
    bagian = []
    for th, tabel in hasil.items():
        total = [k for k in tabel.columns if re.match(r"(?i)(jumlah|total)|laki.*perempuan", k)]
        if total and not rinci:  # cukup kolom total agar mudah dibaca
            tabel = tabel[total[:1]].set_axis([th], axis=1)
        else:
            tabel = tabel.set_axis([th if k == "Nilai" else f"{k} {th}" for k in tabel.columns], axis=1)
        bagian.append(tabel)
    return f"{judul}, tahun {', '.join(hasil)}{catatan}", pd.concat(bagian, axis=1, sort=False)


def cari_data(tanya):
    """Cocokkan kata kunci di data.csv, lalu ambil angkanya."""
    with open(Path(__file__).with_name("data.csv"), encoding="utf-8-sig") as f:
        for b in csv.DictReader(f):
            kunci = b["kata_kunci"].strip()
            if kunci and b["var_id"].strip() and re.search(rf"\b{re.escape(kunci)}\b", tanya, re.I):
                return ambil_data(b["var_id"].strip(), tanya)
    return None


def tanpa_total(tabel):
    """Buang baris dan kolom total supaya diagram tidak timpang."""
    pola = r"(?i)^(?:jumlah|total)|pangkajene|pangkep|laki.*perempuan"
    return tabel.loc[~tabel.index.str.contains(pola), ~tabel.columns.str.contains(pola)]


if __name__ == "__main__":
    kata = " ".join(sys.argv[1:]).lower()
    for v in semua("var"):
        if kata in v["title"].lower():
            print(v["var_id"], "-", v["title"])