"""Uji otomatis dengan server email tiruan. Tidak ada email sungguhan yang terkirim. Jalankan: py uji.py"""
import base64, email, email.policy, io, os, socketserver, tempfile, threading, time, unittest, zipfile
from pathlib import Path

KOTAK = []


class Tiruan(socketserver.StreamRequestHandler):
    def handle(self):
        k = lambda s: self.wfile.write(s.encode() + b"\r\n")
        k("220 tiruan"); ke = []
        while (b := self.rfile.readline()):
            p = b.decode().strip(); c = p.upper()
            if c.startswith("EHLO"): k("250 tiruan")
            elif c.startswith("RCPT"):
                if "tolak" in p: k("550 5.1.1 tidak ada")
                else: ke.append(p[p.index("<") + 1:p.index(">")]); k("250 ok")
            elif c == "DATA":
                k("354 lanjut"); isi = b""
                while (x := self.rfile.readline()) != b".\r\n": isi += x[1:] if x.startswith(b"..") else x
                if any("putus" in a for a in ke): return
                if any("batas" in a for a in ke): k("550 5.4.5 Daily user sending limit exceeded")
                else: KOTAK.append((ke, email.message_from_bytes(isi, policy=email.policy.default))); k("250 ok")
                ke = []
            elif c == "QUIT": k("221 dah"); return
            elif c == "RSET": ke = []; k("250 ok")
            else: k("250 ok")


class Server(socketserver.ThreadingTCPServer):
    daemon_threads = True; allow_reuse_address = True


def mulai_tiruan(port=0):
    s = Server(("127.0.0.1", port), Tiruan)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s.server_address[1]


if __name__ == "__main__":
    os.environ["EMAIL_MASSAL_SMTP_UJI"] = f"127.0.0.1:{mulai_tiruan()}"
import app
from tabel import baca_tabel


def data(emails, **k):
    d = dict(kolom=["Nama", "Email"], baris=[{"Nama": f"PT {i} & <b>", "Email": e} for i, e in enumerate(emails)],
             kolomEmail="Email", subjek="Halo {{nama}}", isi="Yth. **{{Nama}}**\nhttps://example.com/a.",
             namaPengirim="Vendor Management", lampiran=[], jeda=0)
    return d | k


def kirim(d):
    KOTAK.clear()
    app.api_kirim(d | {"jumlah": len([m for m in app.siapkan(d)[0] if m["siap"]])})
    return tunggu()


def tunggu():
    while app.SESI["kerja"].berjalan: time.sleep(.02)
    return [p["status"] for p in app.SESI["kerja"].pesan]


class Uji(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(); app.RIWAYAT = Path(cls.tmp.name)
        app.api_login({"sandi": "uji"})

    @classmethod
    def tearDownClass(cls): cls.tmp.cleanup()

    def test_personalisasi_dan_lampiran(self):
        lam = [{"nama": "Surat é.pdf", "data": base64.b64encode(b"%PDF-isi").decode()}]
        self.assertEqual(kirim(data(["a@example.com", "b@example.com; c@example.com"], lampiran=lam)), ["terkirim"] * 2)
        ke, m = KOTAK[0]
        self.assertEqual(ke, ["a@example.com"]); self.assertEqual(m["To"], "a@example.com")
        self.assertIn(app.PENGIRIM, m["From"]); self.assertEqual(m["Subject"], "Halo PT 0 & <b>")
        self.assertIn("<strong>PT 0 &amp; &lt;b&gt;</strong>", m.get_body(("html",)).get_content())
        self.assertIn('href="https://example.com/a"', m.get_body(("html",)).get_content())
        a = next(m.iter_attachments()); self.assertEqual((a.get_filename(), a.get_content()), ("Surat é.pdf", b"%PDF-isi"))
        self.assertEqual(KOTAK[1][0], ["b@example.com", "c@example.com"])

    def test_alamat_salah_ganda_dan_kolom_asing(self):
        h, asing = app.siapkan(data(["a@example.com", "A@example.com", "salah", "", "x@a.com\r\nBcc: y@a.com"], isi="{{Entah}}"))
        self.assertEqual([m["siap"] for m in h], [True, False, False, False, True]); self.assertEqual(asing, ["Entah"])
        self.assertEqual(h[4]["ke"], ["x@a.com", "y@a.com"]); self.assertIn("Bcc", h[4]["catatan"])
        self.assertIsNone(app.buat_email("V", h[4]["ke"], "s", "i", [])["Bcc"])

    def test_bentuk_alamat_di_spreadsheet(self):
        for teks, harap in [("a@x.id ; b@x.id", ["a@x.id", "b@x.id"]), ("a@x.id: b@x.id", ["a@x.id", "b@x.id"]),
                            ("mailto:a@x.id", ["a@x.id"]), ("Email : a@x.id", ["a@x.id"]), ("'a@x.id'", ["a@x.id"]),
                            ('"PT X" <a@x.id>', ["a@x.id"]), ("a@x.id; A@x.id", ["a@x.id"]), ("bimsakti", [])]:
            self.assertEqual(app.pisah_alamat(teks)[0], harap, teks)
        h, _ = app.siapkan(data(["bimsakti", "kontak@gaisar"]))
        self.assertEqual([m["siap"] for m in h], [False, False])

    def test_mitra_memakai_kolom_b_dan_g(self):
        with tempfile.TemporaryDirectory() as t:
            f = Path(t, "m.csv")
            f.write_text("MITRA,NAMA,C,D,E,F,SUREL,KONTAK,STATUS MITRA\nx,PT A,,,,,a@x.id ; b@x.id,z@z.id,Aktif\n"
                         "y,PT B,,,,,,,Aktif\n", "utf-8")
            class R(io.BytesIO): headers = {"Content-Type": "text/csv"}
            asli = app.urllib.request.urlopen
            app.SHEET_MITRA = "https://contoh"
            app.urllib.request.urlopen = lambda *a, **k: R(f.read_bytes())
            try: h = app.api_mitra({})
            finally: app.urllib.request.urlopen = asli
        self.assertEqual((h["kolomNama"], h["kolomEmail"]), ("NAMA", "SUREL"))
        self.assertEqual([(m["nama"], m["alamat"], m["masalah"]) for m in h["mitra"]],
                         [("PT A", ["a@x.id", "b@x.id"], ""), ("PT B", [], "Belum ada email")])

    def test_gagal_lalu_lanjut_tanpa_kirim_dobel(self):
        self.assertEqual(kirim(data(["a@example.com", "tolak@example.com", "putus@example.com", "d@example.com"])),
                         ["terkirim", "gagal", "tidak pasti", "terkirim"])
        n = len(KOTAK); app.api_lanjut({}); tunggu(); self.assertEqual(len(KOTAK), n)

    def test_berhenti_saat_batas_google(self):
        self.assertEqual(kirim(data(["batas@example.com", "b@example.com"])), ["gagal", "antre"])
        self.assertIn("batas kirim", app.SESI["kerja"].info)

    def test_tombol_berhenti(self):
        app.api_kirim(data(["a@example.com", "b@example.com"], jeda=30) | {"jumlah": 2})
        while app.SESI["kerja"].pesan[0]["status"] != "terkirim": time.sleep(.02)
        app.api_berhenti({}); self.assertEqual(tunggu(), ["terkirim", "antre"])

    def test_tautan_spreadsheet(self):
        self.assertEqual(app.tautan_csv("https://docs.google.com/spreadsheets/d/AbC-1_x/edit?gid=42#gid=42"),
                         "https://docs.google.com/spreadsheets/d/AbC-1_x/export?format=csv&gid=42")
        self.assertEqual(app.tautan_csv(""), "")

    def test_csv(self):
        k, b = baca_tabel("a.csv", "Nama;Email\nPT \"A\";a@x.id\n\n".encode("utf-8-sig"))
        self.assertEqual((k, len(b), b[0]["Email"]), (["Nama", "Email"], 1, "a@x.id"))
        self.assertEqual(baca_tabel("", b"PT A\ta@x.id")[0], ["Kolom 1", "Email"])


if __name__ == "__main__":
    unittest.main()
