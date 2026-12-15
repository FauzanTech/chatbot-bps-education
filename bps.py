"""Ambil data dari WebAPI BPS.
Cari ID variabel:  python bps.py penduduk
"""
import csv
import os
import re
import sys
from pathlib import Path

import pandas as pd
import requests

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


def ambil_data(var_id):
    """(judul, tabel) tahun terbaru untuk satu variabel, atau None."""
    tahun = semua("th", var=var_id)
    if not tahun:
        return None
    baru = max(tahun, key=lambda t: str(t["th"]))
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
    judul = f"{var['label']} ({var.get('unit', '')}), tahun {baru['th']}"
    return judul, pd.DataFrame.from_dict(baris, orient="index")


def cari_data(tanya):
    """Cocokkan kata kunci di data.csv, lalu ambil angkanya."""
    with open(Path(__file__).with_name("data.csv"), encoding="utf-8-sig") as f:
        for b in csv.DictReader(f):
            kunci = b["kata_kunci"].strip()
            if kunci and b["var_id"].strip() and re.search(rf"\b{re.escape(kunci)}\b", tanya, re.I):
                return ambil_data(b["var_id"].strip())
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