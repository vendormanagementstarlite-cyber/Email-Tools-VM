# Email Massal versi web (Google Apps Script)

Dibuka lewat tautan di browser. Tidak perlu Python atau Sandi Aplikasi. Email terkirim dari akun Google yang memasangnya.

## Memasang (sekali saja)

Pakai jendela browser yang **hanya** login ke akun pengirim. Jika ada beberapa akun Google, pakai jendela Samaran supaya tidak tertukar.

1. Buka https://script.google.com lalu klik **Project baru**. Beri nama "Email Massal".
2. Berkas `Code.gs` sudah ada. Hapus isinya, lalu tempel isi [Code.gs](Code.gs).
3. Klik **+** di samping "File" > **HTML**, beri nama `Index` (tanpa .html). Hapus isinya, lalu tempel isi [Index.html](Index.html).
4. Klik ikon roda gigi **Setelan Project**, centang **Tampilkan file manifes "appsscript.json" di editor**. Kembali ke editor, buka `appsscript.json`, ganti isinya dengan isi [appsscript.json](appsscript.json).
5. Simpan dengan Ctrl+S.
6. Klik **Deploy** > **Deployment baru** > ikon roda gigi > **Aplikasi web**. Isi:
   - Jalankan sebagai: **Saya**
   - Yang memiliki akses: **Hanya saya sendiri**
7. Klik **Deploy**, lalu **Izinkan akses** dan setujui izinnya.
8. Salin **URL aplikasi web** yang berakhiran `/exec`, lalu simpan sebagai bookmark.
9. Buka URL itu, tempel tautan tab spreadsheet mitra, klik **Simpan**.

Di GitHub, tombol **Copy raw file** di kanan atas berkas menyalin seluruh isinya.

Izin yang diminta: mengirim email sebagai Anda, membuka dan membuat Google Spreadsheet (membaca daftar mitra dan menulis riwayat), dan melihat alamat email Anda.

## Memperbarui

Tempel kode baru, simpan, lalu **Deploy** > **Kelola deployment** > ikon pensil > Versi: **Versi baru** > **Deploy**. URL-nya tetap sama.

## Memberi akses ke rekan

Siapa pun yang diberi akses bisa mengirim email atas nama akun pengirim.

1. Di **Setelan Project** > **Properti skrip**, tambahkan properti `PENGGUNA` berisi email rekan, dipisahkan koma.
2. Di **Kelola deployment**, ubah akses menjadi semua orang di organisasi Anda. Orang di luar daftar `PENGGUNA` tetap ditolak.

Rekan harus berada di organisasi Google Workspace yang sama.

## Toolbar tulis email

Format teks, lampiran, link, emoji, link Google Drive, foto di dalam isi, tanda tangan, template, layar penuh, teks biasa, cetak, dan periksa ejaan. Draf, tanda tangan, dan template tersimpan di browser yang dipakai, bukan di akun Google.

Isi email baru otomatis diawali "Yth. Bapak/Ibu (nama mitra)," sesuai mitra yang dituju. `{{NAMA KOLOM}}` di subjek atau isi diganti dengan data tiap mitra.

## Batas

- Sekitar 1.500 penerima per hari untuk akun Google Workspace. Sisa kuota terlihat di halaman.
- Lampiran dan foto sama untuk semua mitra, total maksimal 10 MB.
- Halaman harus tetap terbuka sampai pengiriman selesai.
- Nama mitra diambil dari kolom C dan email dari kolom I. Ubah di bagian atas `Code.gs` jika susunannya berbeda.

Riwayat tersimpan di spreadsheet "Riwayat Email Massal" di Google Drive akun pengirim.

## Pengujian

`node uji.mjs` menguji kode dengan layanan Google tiruan. Tidak ada email yang terkirim.
