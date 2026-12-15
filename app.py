import csv
import os
import re
from pathlib import Path

import streamlit as st
from baca_pdf import cari_halaman
from bps import ambil_data, cari_variabel, tanpa_total
from tampilan import angka, diagram, kepala
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
AMBANG = 0.35  # naikkan jika bot sering salah jawab, turunkan jika sering tidak paham
KATA_UMUM = {
    "apa", "apakah", "itu", "bagaimana", "cara", "di", "mana", "dan", "yang",
    "bisa", "saya", "untuk", "bps", "pangkep", "kabupaten", "dong", "ya", "kak",
}


def bersihkan(teks):
    kata = re.findall(r"[a-z0-9]+", teks.lower())
    # kalau semua kata tergolong umum (mis. "apa itu BPS"), pakai kata aslinya
    return " ".join(k for k in kata if k not in KATA_UMUM) or " ".join(kata)


@st.cache_resource
def muat_faq(waktu_ubah):
    with open(Path(__file__).with_name("faq.csv"), encoding="utf-8-sig") as f:
        faq = list(csv.DictReader(f))
    contoh, indeks = [], []
    for i, baris in enumerate(faq):
        for kalimat in [baris["pertanyaan"], *baris["variasi"].split("|")]:
            bersih = bersihkan(kalimat)
            if bersih:
                contoh.append(bersih)
                indeks.append(i)
    # potongan huruf, supaya tahan salah ketik dan imbuhan
    model = TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5))
    matriks = model.fit_transform(contoh)
    return faq, indeks, model, matriks


def jawab(tanya):
    faq, indeks, model, matriks = muat_faq(Path(__file__).with_name("faq.csv").stat().st_mtime)
    skor = cosine_similarity(model.transform([bersihkan(tanya)]), matriks)[0]
    terbaik = skor.argmax()
    if skor[terbaik] < AMBANG:
        return "Maaf, saya belum punya jawabannya. Silakan hubungi petugas PST BPS Pangkep."
    return faq[indeks[terbaik]]["jawaban"]


def jawab_gemini(tanya, data, halaman=(), riwayat=()):
    """Jawaban luwes dari Gemini; pakai cadangan jika tanpa key atau gagal."""
    cadangan = "Berikut data BPS-nya." if data else jawab(tanya)
    if halaman:
        cadangan = "Informasinya mungkin ada di halaman publikasi berikut."
    kutipan = "\n\n".join(f"[{n}, halaman PDF {h}]\n{t}" for n, h, t in halaman)
    if not os.getenv("GEMINI_API_KEY"):
        return cadangan
    faq = muat_faq(Path(__file__).with_name("faq.csv").stat().st_mtime)[0]
    pengetahuan = "\n".join(f"T: {b['pertanyaan']}\nJ: {b['jawaban']}" for b in faq)
    aturan = (
        "Kamu petugas layanan BPS Kabupaten Pangkep yang ramah. Jawab dalam bahasa "
        "Indonesia yang santai tapi sopan, seperti mengobrol. Jangan menyalin kalimat "
        "FAQ mentah-mentah: susun ulang dengan kata-katamu sendiri, ikuti sapaan "
        "pengguna, dan jawab langsung sesuai situasinya dalam 2-4 kalimat. "
        "Faktanya HANYA boleh dari FAQ, DATA BPS, dan HALAMAN PDF di bawah. Jika memakai HALAMAN PDF, sebutkan nama file dan nomor halamannya; jika angka di tabel tidak jelas kolomnya, jangan menebak. Sebutkan tahun data dan salin angka persis. Jangan mengarang angka, "
        "alamat, atau kontak. Jika jawabannya tidak ada, katakan belum tahu "
        "dan arahkan ke petugas PST.\n\nFAQ:\n" + pengetahuan + "\n\nDATA BPS:\n" + data + "\n\nHALAMAN PDF:\n" + kutipan
    )
    try:
        from google import genai

        with genai.Client() as klien:
            hasil = klien.models.generate_content(
                model=MODEL,
                # 6 pesan terakhir sebagai konteks, sapaan pembuka dilewati
                contents=[
                    {"role": "user" if r[0] == "user" else "model", "parts": [{"text": r[1]}]}
                    for r in riwayat[1:][-6:]
                ] + [{"role": "user", "parts": [{"text": tanya}]}],
                config={"system_instruction": aturan},
            )
        print("Dijawab oleh Gemini" if hasil.text else "Gemini kosong, pakai cadangan")
        return hasil.text or cadangan
    except Exception as galat:
        print("Gemini gagal:", galat)  # lihat di terminal
        return cadangan


kepala()
st.caption("Purwarupa magang, bukan layanan resmi BPS. Layanan ini menggunakan API Badan Pusat Statistik (BPS).")

if "riwayat" not in st.session_state:
    st.session_state.riwayat = [("assistant", "Halo, ada yang ingin ditanyakan soal layanan atau data BPS?")]

if tanya := st.chat_input("Tulis pertanyaan, misalnya: bandingkan penduduk tiap kecamatan"):
    try:
        var_id = cari_variabel(tanya)
        # pertanyaan lanjutan ("kalau 2023?") memakai topik data sebelumnya
        lanjutan = re.search(r"\b(kalau|tersebut|tadi|juga|tahun|tren|grafik|diagram|tabel|bandingkan|laki|perempuan)\b|\b20\d\d\b", tanya, re.I)
        if not var_id and lanjutan:
            var_id = st.session_state.get("topik")
        hasil_data = ambil_data(var_id, tanya) if var_id else None
        if var_id:
            st.session_state.topik = var_id
    except Exception as galat:
        print("WebAPI BPS gagal:", type(galat).__name__)
        hasil_data = None
    teks = f"{hasil_data[0]}\n{hasil_data[1].apply(lambda k: k.map(angka)).to_csv()}" if hasil_data else ""
    grafik = bool(re.search(r"banding|grafik|diagram|chart|tren|tahun|sampai|hingga|\bvs\b", tanya, re.I))
    halaman = []
    minta_pdf = re.search(r"pdf|publikasi|dalam angka", tanya, re.I)
    if minta_pdf or (not teks and jawab(tanya).startswith("Maaf")):
        try:
            halaman = cari_halaman(tanya)
        except Exception as galat:
            print("Baca PDF gagal:", galat)
    st.session_state.riwayat += [
        ("user", tanya),
        ("assistant", jawab_gemini(tanya, teks, halaman, st.session_state.riwayat), hasil_data, grafik, halaman),
    ]

for peran, isi, *lampiran in st.session_state.riwayat:
    with st.chat_message(peran):
        st.write(isi)
        if lampiran and lampiran[0] and not lampiran[0][1].empty:
            judul, tabel = lampiran[0]
            st.caption(f"{judul}. Sumber: BPS.")
            st.dataframe(tabel.style.format(angka))
            isi_grafik = tanpa_total(tabel)
            if lampiran[1] and not isi_grafik.empty:
                diagram(isi_grafik)
        for nama, nomor, isi_halaman in lampiran[2] if lampiran else []:
            with st.expander(f"Halaman diperiksa: {nama}, hlm. PDF {nomor}"):
                st.text(isi_halaman)