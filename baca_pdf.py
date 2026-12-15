"""Cari halaman yang relevan di semua PDF dalam folder dokumen/."""
from pathlib import Path

import pdfplumber
import streamlit as st
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

FOLDER = Path(__file__).with_name("dokumen")
ABAIKAN = ("apa apakah berapa bagaimana dan yang di ke dari itu ini pada untuk dengan "
           "menurut tahun pangkep pangkajene kepulauan kabupaten bps data jumlah").split()


@st.cache_resource(show_spinner="Membaca dokumen PDF (lama hanya saat pertama)...")
def muat_halaman(sidik):
    halaman = []
    for nama, _ in sidik:
        with pdfplumber.open(FOLDER / nama) as pdf:
            for nomor, hlm in enumerate(pdf.pages, 1):
                teks = hlm.extract_text(layout=False) or ""
                # lewati halaman kosong dan daftar isi
                if len(teks) > 100 and teks.count(".....") < 5:
                    halaman.append((nama, nomor, teks))
                hlm.close()
    if not halaman:
        return [], None, None
    model = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, stop_words=ABAIKAN)
    return halaman, model, model.fit_transform(h[2] for h in halaman)


def cari_halaman(tanya, k=3):
    sidik = tuple(sorted((p.name, p.stat().st_mtime) for p in FOLDER.glob("*.pdf")))
    if not sidik:
        return []
    halaman, model, matriks = muat_halaman(sidik)
    if not halaman:
        return []
    skor = cosine_similarity(model.transform([tanya]), matriks)[0]
    return [halaman[i] for i in skor.argsort()[::-1][:k] if skor[i] > 0.05]
