"""Membaca daftar penerima dari .xlsx, .csv, atau teks yang ditempel dari Excel."""
import csv
import io
import posixpath
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timedelta

NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
FORMAT_BAWAAN = {1: "0", 2: "0.00", 3: "#,##0", 4: "#,##0.00", 9: "0%", 10: "0.00%",
                 14: "d/m/y", 15: "d/m/y", 16: "d/m/y", 17: "d/m/y", 18: "h:mm", 19: "h:mm",
                 20: "h:mm", 21: "h:mm", 22: "d/m/y h:mm", 37: "#,##0", 38: "#,##0",
                 39: "#,##0.00", 40: "#,##0.00", 41: "#,##0", 42: "#,##0", 43: "#,##0.00", 44: "#,##0.00"}


def _angka(teks, fmt, basis):
    """Menulis angka seperti yang terlihat di Excel, memakai format Indonesia."""
    n = float(teks)
    inti = re.sub(r'"[^"]*"|\[[^\]]*\]|\\.|_.', "", fmt.split(";")[0])
    if re.search(r"[dmyhs]", inti, re.I) and "0" not in inti:
        t = basis + timedelta(seconds=round(n * 86400))
        ada_tanggal, ada_jam = re.search(r"[dy]", inti, re.I), re.search(r"h", inti, re.I)
        pola = " ".join(x for x in ("%d/%m/%Y" if ada_tanggal or not ada_jam else "",
                                    "%H:%M" if ada_jam else "") if x)
        return t.strftime(pola)
    desimal = len(m.group(1)) if (m := re.search(r"\.([0#]+)", inti)) else 0
    if "%" in inti:
        return f"{n * 100:.{desimal}f}".replace(".", ",") + "%"
    if "," in inti:
        return f"{n:,.{desimal}f}".translate(str.maketrans(",.", ".,"))
    if re.fullmatch(r"0{2,}", inti.strip()):
        return f"{n:0{len(inti.strip())}.0f}"
    if desimal:
        return f"{n:.{desimal}f}".replace(".", ",")
    return str(int(n)) if n.is_integer() else f"{n:.15g}".replace(".", ",")


def _teks(el):
    """Gabungan teks sel, tanpa panduan fonetik (rPh)."""
    return "".join(t.text or "" for anak in el if anak.tag != NS + "rPh"
                   for t in anak.iter(NS + "t")) if el is not None else ""


def _xlsx(data):
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        buku = ET.fromstring(z.read("xl/workbook.xml"))
        rel = {r.get("Id"): r.get("Target") for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
    except (zipfile.BadZipFile, KeyError, ET.ParseError):
        raise ValueError("Berkas Excel tidak bisa dibaca. Simpan ulang sebagai .xlsx tanpa kata sandi.")
    lembar = next((s for s in buku.iter(NS + "sheet") if s.get("state", "visible") == "visible"), None)
    if lembar is None:
        raise ValueError("Berkas Excel tidak punya lembar yang bisa dibaca.")
    target = rel[lembar.get(REL + "id")]
    jalur = target.lstrip("/") if target.startswith("/") else posixpath.normpath("xl/" + target)

    pr = buku.find(NS + "workbookPr")
    basis = datetime(1904, 1, 1) if pr is not None and pr.get("date1904") in ("1", "true") else datetime(1899, 12, 30)
    bersama = []
    if "xl/sharedStrings.xml" in z.namelist():
        bersama = [_teks(si) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall(NS + "si")]
    gaya = []
    if "xl/styles.xml" in z.namelist():
        st = ET.fromstring(z.read("xl/styles.xml"))
        khusus = {int(f.get("numFmtId")): f.get("formatCode") for f in st.iter(NS + "numFmt")}
        xfs = st.find(NS + "cellXfs")
        gaya = [khusus.get(i, FORMAT_BAWAAN.get(i, "General"))
                for i in (int(x.get("numFmtId", 0)) for x in (xfs if xfs is not None else []))]

    tabel = []
    for row in ET.fromstring(z.read(jalur)).iter(NS + "row"):
        isi = {}
        for urut, c in enumerate(row.findall(NS + "c")):
            huruf = re.match(r"[A-Z]+", c.get("r", ""))
            k = urut
            if huruf:
                k = 0
                for h in huruf.group():
                    k = k * 26 + ord(h) - 64
                k -= 1
            jenis, v = c.get("t", "n"), c.findtext(NS + "v")
            if jenis == "inlineStr":
                nilai = _teks(c.find(NS + "is"))
            elif v is None:
                nilai = ""
            elif jenis == "s":
                nilai = bersama[int(v)]
            elif jenis == "b":
                nilai = "Ya" if v == "1" else "Tidak"
            elif jenis == "n":
                g = int(c.get("s", 0))
                nilai = _angka(v, gaya[g] if g < len(gaya) else "General", basis)
            else:
                nilai = v
            isi[k] = nilai.strip()
        tabel.append([isi.get(i, "") for i in range(max(isi, default=-1) + 1)])
    return tabel


def _csv(data):
    for enc in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            teks = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    baris1 = next((b for b in teks.splitlines() if b.strip()), "")
    pemisah = max("\t;,", key=baris1.count)
    return [[s.strip() for s in b] for b in csv.reader(io.StringIO(teks, newline=""), delimiter=pemisah)]


def baca_tabel(nama, data, semua_kolom=False):
    """Mengembalikan (nama kolom, [ {kolom: nilai} ]). Kolom kosong dibuang kecuali semua_kolom."""
    if nama.lower().endswith(".xls"):
        raise ValueError("Format .xls lama belum didukung. Simpan ulang sebagai .xlsx.")
    tabel = [b for b in (_xlsx(data) if data[:2] == b"PK" else _csv(data)) if any(b)]
    if not tabel:
        raise ValueError("Daftar penerima kosong.")
    lebar = max(map(len, tabel))
    tabel = [b + [""] * (lebar - len(b)) for b in tabel]

    if any("@" in s for s in tabel[0]):  # tidak ada baris judul
        judul = ["Email" if "@" in s else "" for s in tabel[0]]
    else:
        judul = tabel.pop(0)
    kolom = []
    for i, j in enumerate(judul):
        dasar = calon = " ".join(re.sub(r"[{}]", "", j).split()) or f"Kolom {i + 1}"
        n = 2
        while calon.lower() in (k.lower() for k in kolom):
            calon, n = f"{dasar} {n}", n + 1
        kolom.append(calon)
    if not tabel:
        raise ValueError("Hanya ada baris judul, belum ada penerima.")
    pakai = [i for i in range(lebar) if semua_kolom or judul[i] or any(b[i] for b in tabel)]
    return [kolom[i] for i in pakai], [{kolom[i]: b[i] for i in pakai} for b in tabel]
