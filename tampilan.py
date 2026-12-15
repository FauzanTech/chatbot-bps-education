"""Format angka, warna diagram, dan gaya tampilan bertema BPS."""
import base64
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

BIRU, TOSCA, HIJAU, JINGGA, PINK = "#005AA9", "#00A6B4", "#6DBE45", "#F7941D", "#E75480"
WARNA = [BIRU, HIJAU, JINGGA, TOSCA, "#5B9BD5", "#A8D89A", "#FFC27A", "#6FD0D8"]


def angka(x):
    """Format Indonesia: 1.234.567 dan 12,50."""
    if pd.isna(x):
        return "-"
    if not isinstance(x, (int, float)):
        return str(x)
    if float(x).is_integer():
        return f"{int(x):,}".replace(",", ".")
    return f"{x:,.2f}".translate(str.maketrans(",.", ".,"))


def diagram(tabel):
    data = tabel.rename_axis("Kategori").reset_index().melt(
        "Kategori", var_name="Seri", value_name="Besaran"
    )
    data["Besaran"] = pd.to_numeric(data["Besaran"], errors="coerce")
    data = data.dropna(subset=["Besaran"])
    data["Jumlah"] = data["Besaran"].map(angka)

    seri = list(tabel.columns)
    # jika hanya satu seri, warnai menurut kategorinya
    dasar = "Seri" if len(seri) > 1 else "Kategori"
    label = seri if len(seri) > 1 else list(tabel.index)
    nama = [str(n).lower() for n in label]
    if all(("laki" in n) != ("perempuan" in n) for n in nama):
        # biru untuk laki-laki, pink untuk perempuan; tahun berikutnya lebih muda/tua
        gradasi = {"laki": [BIRU, "#4A90D9", "#9CC3EC"], "perempuan": [PINK, "#F08CA8", "#F7BDCD"]}
        urut = {"laki": 0, "perempuan": 0}
        warna = []
        for n in nama:
            j = "perempuan" if "perempuan" in n else "laki"
            warna.append(gradasi[j][urut[j] % 3])
            urut[j] += 1
    else:
        warna = [WARNA[i % len(WARNA)] for i in range(len(label))]

    sumbu_y = alt.Axis(labelExpr="replace(replace(replace(format(datum.value, ','), /,/g, '#'), '.', ','), /#/g, '.')")
    grafik = alt.Chart(data).mark_bar().encode(
        x=alt.X("Kategori:N", sort=None, title=None),
        y=alt.Y("Besaran:Q", title=None, axis=sumbu_y),
        color=alt.Color(
            f"{dasar}:N",
            scale=alt.Scale(domain=label, range=warna),
            legend=alt.Legend(orient="top", title=None) if len(seri) > 1 else None,
        ),
        tooltip=["Kategori:N", "Seri:N", "Jumlah:N"],
    )
    if len(seri) > 1:
        grafik = grafik.encode(xOffset=alt.XOffset("Seri:N", sort=seri))
    st.altair_chart(grafik, use_container_width=True)


def kepala():
    logo = Path(__file__).with_name("logo_bps.png")
    st.set_page_config(page_title="Tanya BPS Pangkep", page_icon=str(logo))
    gambar = base64.b64encode(logo.read_bytes()).decode()
    # HTML sengaja tanpa indentasi, agar tidak dibaca sebagai blok kode
    st.markdown(
        "<style>"
        ".kepala {display:flex; align-items:center; gap:1rem; color:#fff;"
        f"background:linear-gradient(100deg,{BIRU},{TOSCA}); padding:1.1rem 1.3rem;"
        f"border-radius:12px; border-bottom:6px solid {HIJAU}; margin-bottom:1rem;}}"
        ".kepala img {width:72px; background:#fff; padding:8px; border-radius:10px;}"
        ".kepala b {font-size:1.6rem; display:block;}"
        f'[data-testid="stChatInput"] {{border:2px solid {TOSCA}; border-radius:12px;}}'
        "</style>"
        f'<div class="kepala"><img src="data:image/png;base64,{gambar}" alt="Logo BPS">'
        "<div><b>Tanya BPS Pangkep</b>"
        "Layanan informasi statistik Kabupaten Pangkajene dan Kepulauan</div></div>",
        unsafe_allow_html=True,
    )