"""Kirim email massal lewat akun Google Workspace.

Hanya memakai pustaka bawaan Python. Jalankan: py app.py
"""
import base64
import csv
import html
import json
import mimetypes
import os
import re
import secrets
import smtplib
import ssl
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime
from email.message import EmailMessage
from email.policy import SMTP as SMTP_POLICY
from email.utils import formataddr, formatdate, make_msgid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from tabel import baca_tabel

SMTP_HOST, SMTP_PORT = "smtp.gmail.com", 465
# Hanya untuk pengujian: "127.0.0.1:2525" mengalihkan semua email ke server tiruan.
SMTP_UJI = os.environ.get("EMAIL_MASSAL_SMTP_UJI")

FOLDER = Path(__file__).resolve().parent


def baca_pengaturan():
    """Pengaturan asli ada di pengaturan.json, yang sengaja tidak ikut diunggah ke Git."""
    berkas = FOLDER / "pengaturan.json"
    if not berkas.exists():
        if not SMTP_UJI:
            raise SystemExit("Salin pengaturan.contoh.json menjadi pengaturan.json, lalu isi alamat pengirimnya.")
        berkas = FOLDER / "pengaturan.contoh.json"
    return json.loads(berkas.read_text("utf-8-sig"))


def tautan_csv(tautan):
    """Mengubah tautan Google Spreadsheet biasa menjadi tautan unduhan CSV untuk tab yang sama."""
    m = re.search(r"/spreadsheets/d/([\w-]+)", tautan)
    if not m:
        return ""
    gid = re.search(r"[?&#]gid=(\d+)", tautan)
    return f"https://docs.google.com/spreadsheets/d/{m[1]}/export?format=csv&gid={gid[1] if gid else 0}"


ATUR = baca_pengaturan()
PENGIRIM = ATUR["pengirim"]
SHEET_MITRA = tautan_csv(ATUR.get("spreadsheet_mitra", ""))
KOLOM_NAMA, KOLOM_EMAIL = ATUR.get("kolom_nama", "B"), ATUR.get("kolom_email", "G")
RIWAYAT = FOLDER / "riwayat"
MAKS_LAMPIRAN = 18 * 1024 * 1024  # Gmail membatasi 25 MB setelah lampiran di-encode
MAKS_PERMINTAAN = 40 * 1024 * 1024
MAKS_GAGAL_BERUNTUN = 3

TOKEN = secrets.token_urlsafe(24)
POLA_EMAIL = re.compile(r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+")
POLA_ISIAN = re.compile(r"\{\{\s*(.+?)\s*\}\}")


class Salah(Exception):
    """Kesalahan yang pesannya ditampilkan ke pengguna."""


# ---------- Menyusun pesan ----------

def isi_template(teks, baris, catatan):
    data = {k.strip().lower(): v for k, v in baris.items()}

    def ganti(m):
        nilai = data.get(m.group(1).lower(), "")
        if not nilai.strip():
            catatan.add(f"Kolom {m.group(1)} kosong")
        return nilai

    return POLA_ISIAN.sub(ganti, teks)


def ke_html(teks):
    aman = html.escape(teks)
    aman = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", aman)
    aman = re.sub(r"(https?://[^\s<]+[^\s<.,;:!?)])", r'<a href="\1">\1</a>', aman)
    return ('<div style="font-family:Arial,sans-serif;font-size:14px;line-height:1.5">'
            + aman.replace("\n", "<br>\n") + "</div>")


def pisah_alamat(teks):
    """Memecah isi sel menjadi (alamat, sisa teks yang bukan alamat).

    Menerima bentuk seperti 'a@x.id ; b@x.id', 'mailto:a@x.id', dan '"PT X" <a@x.id>'.
    """
    potongan = [t.strip("'.") for t in re.split(r'[;,:<>"()\s]+', teks)]
    alamat, sisa = [], []
    for t in filter(None, potongan):
        if "@" not in t:
            if t.lower() not in ("mailto", "email", "e-mail"):
                sisa.append(t)
        elif t.lower() not in (a.lower() for a in alamat):
            alamat.append(t)
    return alamat, " ".join(sisa)


def siapkan(p):
    """Menghasilkan daftar pesan; dipakai sama persis untuk pratinjau dan pengiriman."""
    kolom, baris_semua = p["kolom"], p["baris"]
    kolom_email = p["kolomEmail"]
    subjek, isi = p["subjek"], p["isi"].replace("\r\n", "\n")
    dikenal = {k.strip().lower() for k in kolom}
    asing = sorted({m for m in POLA_ISIAN.findall(subjek + "\n" + isi) if m.lower() not in dikenal})

    hasil, sudah = [], set()
    for nomor, baris in enumerate(baris_semua, 1):
        alamat, sisa = pisah_alamat(baris.get(kolom_email, ""))
        catatan, siap = set(), True
        if sisa:
            catatan.add(f"Bukan alamat, diabaikan: {sisa}")
        salah = [a for a in alamat if not POLA_EMAIL.fullmatch(a)]
        kunci = tuple(sorted(a.lower() for a in alamat))
        if not alamat:
            siap, alasan = False, f"Alamat tidak valid: {sisa}" if sisa else "Alamat email kosong"
        elif salah:
            siap, alasan = False, "Alamat tidak valid: " + ", ".join(salah)
        elif p.get("lewatiGanda", True) and kunci in sudah:
            siap, alasan = False, "Alamat ganda"
        else:
            alasan = ""
            sudah.add(kunci)
        s = " ".join(isi_template(subjek, baris, catatan).split())
        b = isi_template(isi, baris, catatan)
        hasil.append({"no": nomor, "ke": alamat, "subjek": s, "isi": b, "siap": siap,
                      "catatan": alasan or "; ".join(sorted(catatan))})
    return hasil, asing


def baca_lampiran(daftar):
    lampiran = [(f["nama"], base64.b64decode(f["data"])) for f in daftar]
    if sum(len(d) for _, d in lampiran) > MAKS_LAMPIRAN:
        raise Salah("Total lampiran melebihi 18 MB. Kecilkan berkas atau kirim tautan Google Drive.")
    return lampiran


def buat_email(nama_pengirim, ke, subjek, isi, lampiran):
    m = EmailMessage(policy=SMTP_POLICY)
    m["From"] = formataddr((" ".join(nama_pengirim.split()), PENGIRIM))
    m["To"] = ", ".join(ke)
    m["Subject"] = subjek
    m["Date"] = formatdate(localtime=True)
    m["Message-ID"] = make_msgid(domain=PENGIRIM.split("@")[1])
    m.set_content(re.sub(r"\*\*(.+?)\*\*", r"\1", isi))
    m.add_alternative(ke_html(isi), subtype="html")
    for nama, data in lampiran:
        jenis = (mimetypes.guess_type(nama)[0] or "application/octet-stream").split("/")
        m.add_attachment(data, maintype=jenis[0], subtype=jenis[1], filename=nama)
    return m


# ---------- Server email ----------

def sambung(sandi):
    if SMTP_UJI:
        host, port = SMTP_UJI.split(":")
        return smtplib.SMTP(host, int(port), timeout=30)
    s = smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=60, context=ssl.create_default_context())
    try:
        s.login(PENGIRIM, sandi)
    except Exception:
        s.close()
        raise
    return s


def jelaskan(e):
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return ("Google menolak login. Pakai Sandi Aplikasi (16 huruf), bukan sandi email biasa, "
                "dan pastikan dibuat dari akun " + PENGIRIM + ".")
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return "Alamat ditolak server: " + "; ".join(
            f"{a} ({k} {t.decode(errors='replace')})" for a, (k, t) in e.recipients.items())
    if isinstance(e, smtplib.SMTPResponseException):
        t = e.smtp_error
        return f"{e.smtp_code} {t.decode(errors='replace') if isinstance(t, bytes) else t}"
    if isinstance(e, OSError):
        return f"Tidak bisa terhubung ke server email ({e}). Periksa internet atau firewall."
    return str(e)


def kena_batas(e):
    if isinstance(e, smtplib.SMTPRecipientsRefused):
        return any(b"5.4.5" in t for _, t in e.recipients.values())
    return isinstance(e, smtplib.SMTPResponseException) and (e.smtp_code == 421 or "5.4.5" in jelaskan(e))


# ---------- Pekerjaan pengiriman ----------

class Pekerjaan:
    def __init__(self, pesan, nama_pengirim, lampiran, jeda):
        self.pesan = [dict(p, status="antre", catatan="", waktu="") for p in pesan]
        self.nama_pengirim, self.lampiran, self.jeda = nama_pengirim, lampiran, jeda
        self.berhenti = threading.Event()
        self.berjalan = False
        self.info = ""
        RIWAYAT.mkdir(exist_ok=True)
        self.log = RIWAYAT / f"kirim-{datetime.now():%Y%m%d-%H%M%S}.csv"
        with self.log.open("w", newline="", encoding="utf-8-sig") as f:
            csv.writer(f, delimiter=";").writerow(["Waktu", "Email", "Subjek", "Status", "Keterangan"])

    def mulai(self):
        self.berhenti.clear()
        self.berjalan, self.info = True, ""
        threading.Thread(target=self._jalan, daemon=True).start()

    def _catat(self, p, status, catatan=""):
        p["waktu"] = f"{datetime.now():%d/%m/%Y %H:%M:%S}"
        p["status"], p["catatan"] = status, catatan
        try:
            with self.log.open("a", newline="", encoding="utf-8-sig" if not self.log.exists() else "utf-8") as f:
                csv.writer(f, delimiter=";").writerow(
                    [p["waktu"], ", ".join(p["ke"]), p["subjek"], status, catatan])
        except OSError as e:  # mis. berkas sedang dibuka di Excel; pengiriman tetap lanjut
            self.info = f"Riwayat tidak bisa ditulis ({e.strerror}). Tutup berkasnya di Excel."

    def _jalan(self):
        server, beruntun = None, 0
        antrean = [p for p in self.pesan if p["status"] in ("antre", "gagal")]
        try:
            for i, p in enumerate(antrean):
                if i and self.berhenti.wait(self.jeda):
                    break
                if self.berhenti.is_set():
                    break
                try:
                    email = buat_email(self.nama_pengirim, p["ke"], p["subjek"], p["isi"], self.lampiran)
                    if server:
                        try:
                            if server.noop()[0] != 250:
                                raise smtplib.SMTPServerDisconnected()
                        except (smtplib.SMTPException, OSError):
                            server.close()
                            server = None
                    if not server:
                        server = sambung(SESI["sandi"])
                except smtplib.SMTPAuthenticationError as e:
                    self._catat(p, "gagal", jelaskan(e))
                    self.info = "Pengiriman dihentikan: " + jelaskan(e)
                    break
                except Exception as e:
                    server = None
                    self._catat(p, "gagal", jelaskan(e))
                    beruntun += 1
                else:
                    p["status"] = "mengirim"
                    try:
                        ditolak = server.send_message(email, PENGIRIM, p["ke"])
                        self._catat(p, "terkirim", "Ditolak untuk: " + ", ".join(ditolak) if ditolak else "")
                        beruntun = 0
                    except (smtplib.SMTPServerDisconnected, OSError) as e:
                        # SMTPException turunan OSError; hanya putus koneksi yang hasilnya tidak pasti.
                        if isinstance(e, smtplib.SMTPException) and not isinstance(e, smtplib.SMTPServerDisconnected):
                            self._catat(p, "gagal", jelaskan(e))
                            if kena_batas(e):
                                self.info = "Pengiriman dihentikan: batas kirim Google tercapai. Lanjutkan besok."
                                break
                            # Alamat yang salah bukan tanda server bermasalah.
                            if not isinstance(e, smtplib.SMTPRecipientsRefused):
                                beruntun += 1
                        else:
                            server.close()
                            server = None
                            self._catat(p, "tidak pasti",
                                        "Koneksi putus saat mengirim. Cek folder Terkirim sebelum mengirim ulang.")
                            beruntun += 1
                    except Exception as e:
                        self._catat(p, "gagal", jelaskan(e))
                        beruntun += 1
                if beruntun >= MAKS_GAGAL_BERUNTUN:
                    self.info = f"Pengiriman dihentikan: {beruntun} email gagal berturut-turut. Periksa keterangannya."
                    break
            if self.berhenti.is_set() and not self.info:
                self.info = "Pengiriman dihentikan."
        finally:
            if server:
                try:
                    server.quit()
                except (smtplib.SMTPException, OSError):
                    pass
            self.berjalan = False

    def ringkas(self):
        return {"berjalan": self.berjalan, "info": self.info, "log": f"riwayat/{self.log.name}",
                "pesan": [{k: p[k] for k in ("no", "ke", "status", "catatan", "waktu")} for p in self.pesan]}


SESI = {"sandi": None, "kerja": None}
KUNCI = threading.Lock()


# ---------- API ----------

def wajib_login():
    if not SESI["sandi"]:
        raise Salah("Hubungkan akun email dulu di langkah 1.")


def siap_kirim(p):
    wajib_login()
    if not p["subjek"].strip() or not p["isi"].strip():
        raise Salah("Subjek dan isi email wajib diisi.")
    pesan, asing = siapkan(p)
    if asing:
        raise Salah("Kolom tidak ada di daftar penerima: " + ", ".join(asing))
    pesan = [m for m in pesan if m["siap"]]
    if not pesan:
        raise Salah("Belum ada penerima yang siap dikirimi.")
    return pesan


def api_login(p):
    sandi = re.sub(r"\s+", "", p["sandi"])
    if not sandi:
        raise Salah("Isi Sandi Aplikasi dulu.")
    try:
        sambung(sandi).quit()
    except (smtplib.SMTPException, OSError) as e:
        raise Salah(jelaskan(e))
    SESI["sandi"] = sandi
    return {}


def api_tabel(p):
    try:
        kolom, baris = baca_tabel(p.get("nama", ""), base64.b64decode(p["data"]))
    except ValueError as e:
        raise Salah(str(e))
    return {"kolom": kolom, "baris": baris}


def api_mitra(p):
    """Mengambil daftar mitra terbaru dari Google Spreadsheet."""
    if not SHEET_MITRA:
        raise Salah("Spreadsheet mitra belum diatur di pengaturan.json. Pakai berkas sendiri di bawah.")
    try:
        with urllib.request.urlopen(SHEET_MITRA, timeout=30) as r:
            if "text/csv" not in r.headers.get("Content-Type", ""):
                raise PermissionError
            data = r.read()
    except (PermissionError, urllib.error.HTTPError):
        raise Salah("Spreadsheet mitra tidak bisa dibuka lewat tautan. Unduh tab Info Perseroan sebagai CSV, "
                    "lalu pilih berkasnya di bawah.")
    except OSError as e:
        raise Salah(f"Spreadsheet mitra gagal diambil. Periksa internet ({e}).")
    try:
        kolom, baris = baca_tabel("mitra.csv", data, semua_kolom=True)
        nama, surel = (kolom[ord(h) - 65] for h in (KOLOM_NAMA, KOLOM_EMAIL))
    except (ValueError, IndexError):
        raise Salah("Susunan spreadsheet mitra berubah atau kosong.")
    status = next((k for k in kolom if "status" in k.lower()), None)
    baris = [b for b in baris if b[nama]]
    mitra = []
    for b in baris:
        alamat, sisa = pisah_alamat(b[surel])
        salah = [a for a in alamat if not POLA_EMAIL.fullmatch(a)] or ([] if alamat or not sisa else [sisa])
        mitra.append({"nama": b[nama], "status": b[status] if status else "", "alamat": alamat,
                      "masalah": "Alamat tidak valid: " + ", ".join(salah) if salah
                      else "" if alamat else "Belum ada email"})
    if not any(m["alamat"] for m in mitra):
        raise Salah(f"Kolom {KOLOM_EMAIL} di spreadsheet mitra tidak berisi alamat email. Susunannya mungkin berubah.")
    return {"kolom": kolom, "baris": baris, "kolomNama": nama, "kolomEmail": surel, "mitra": mitra}


def api_pratinjau(p):
    pesan, asing = siapkan(p)
    pilih = min(max(int(p.get("pilih", 0)), 0), len(pesan) - 1) if pesan else None
    contoh = None
    if pilih is not None:
        contoh = dict(pesan[pilih], html=ke_html(pesan[pilih]["isi"]))
    return {"asing": asing, "contoh": contoh,
            "pesan": [{k: m[k] for k in ("no", "ke", "siap", "catatan")} for m in pesan]}


def api_uji(p):
    pesan = siap_kirim(p)[0]
    try:
        s = sambung(SESI["sandi"])
        s.send_message(buat_email(p["namaPengirim"], [PENGIRIM], "[UJI] " + pesan["subjek"],
                                  pesan["isi"], baca_lampiran(p["lampiran"])))
        s.quit()
    except (smtplib.SMTPException, OSError) as e:
        raise Salah(jelaskan(e))
    return {}


def api_kirim(p):
    pesan = siap_kirim(p)
    if len(pesan) != p["jumlah"]:
        raise Salah("Daftar penerima berubah. Periksa lagi lalu kirim ulang.")
    lampiran = baca_lampiran(p["lampiran"])
    with KUNCI:
        if SESI["kerja"] and SESI["kerja"].berjalan:
            raise Salah("Masih ada pengiriman yang berjalan.")
        SESI["kerja"] = Pekerjaan(pesan, p["namaPengirim"], lampiran, min(max(float(p["jeda"]), 0), 60))
        SESI["kerja"].mulai()
    return SESI["kerja"].ringkas()


def api_lanjut(p):
    wajib_login()
    with KUNCI:
        k = SESI["kerja"]
        if not k or k.berjalan:
            raise Salah("Tidak ada pengiriman yang bisa dilanjutkan.")
        k.mulai()
    return k.ringkas()


def api_berhenti(p):
    if SESI["kerja"]:
        SESI["kerja"].berhenti.set()
    return {}


def api_status(p):
    k = SESI["kerja"]
    return {"login": bool(SESI["sandi"]), "kerja": k.ringkas() if k else None}


API = {"/api/login": api_login, "/api/tabel": api_tabel, "/api/mitra": api_mitra, "/api/pratinjau": api_pratinjau,
       "/api/uji": api_uji, "/api/kirim": api_kirim, "/api/lanjut": api_lanjut,
       "/api/berhenti": api_berhenti, "/api/status": api_status}


class Penangan(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _balas(self, kode, isi, jenis="application/json; charset=utf-8"):
        self.send_response(kode)
        self.send_header("Content-Type", jenis)
        self.send_header("Content-Length", str(len(isi)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Frame-Options", "DENY")
        self.end_headers()
        self.wfile.write(isi)

    def _host_sah(self):
        return self.headers.get("Host") == f"127.0.0.1:{self.server.server_port}"

    def do_GET(self):
        if not self._host_sah() or self.path != "/":
            return self._balas(404, b"{}")
        hal = (FOLDER / "tampilan.html").read_text("utf-8")
        hal = (hal.replace("__TOKEN__", TOKEN).replace("__PENGIRIM__", PENGIRIM)
               .replace("__UJI__", "true" if SMTP_UJI else "false"))
        self._balas(200, hal.encode(), "text/html; charset=utf-8")

    def do_POST(self):
        # Token + pemeriksaan Host mencegah situs lain di browser memakai aplikasi ini.
        if not self._host_sah() or not secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN):
            return self._balas(403, json.dumps({"salah": "Muat ulang halaman ini (F5)."}).encode())
        fungsi = API.get(self.path)
        panjang = int(self.headers.get("Content-Length", 0))
        if not fungsi:
            return self._balas(404, b"{}")
        if panjang > MAKS_PERMINTAAN:
            self.close_connection = True
            return self._balas(413, json.dumps({"salah": "Berkas terlalu besar."}).encode())
        try:
            kode, hasil = 200, fungsi(json.loads(self.rfile.read(panjang) or b"{}"))
        except Salah as e:
            kode, hasil = 400, {"salah": str(e)}
        except Exception as e:
            kode, hasil = 500, {"salah": f"Terjadi kesalahan: {type(e).__name__}: {e}"}
        self._balas(kode, json.dumps(hasil).encode())


def main():
    port = int(os.environ.get("EMAIL_MASSAL_PORT", 8765))
    try:
        server = ThreadingHTTPServer(("127.0.0.1", port), Penangan)
    except OSError:
        server = ThreadingHTTPServer(("127.0.0.1", 0), Penangan)
    alamat = f"http://127.0.0.1:{server.server_port}/"
    print(f"Aplikasi berjalan di {alamat}\nBiarkan jendela ini terbuka. Tutup jendela untuk keluar.", flush=True)
    if not os.environ.get("EMAIL_MASSAL_TANPA_BROWSER"):
        webbrowser.open(alamat)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
