# Email Massal

Mengirim email satu per satu ke banyak penerima dari satu akun Google Workspace. Penerima tidak melihat alamat penerima lain.

Ada dua versi:

- **Versi web**, dibuka lewat tautan tanpa instalasi: lihat [apps-script](apps-script/README.md).
- **Versi komputer**, dijelaskan di bawah ini.

## Pemasangan di komputer baru

1. Pasang Python dari https://www.python.org/downloads/
2. Unduh proyek ini (**Code > Download ZIP**) dan ekstrak.
3. Salin `pengaturan.contoh.json` menjadi `pengaturan.json`. Isi alamat pengirim dan tautan tab spreadsheet mitra.

`pengaturan.json` dan folder `riwayat` berisi data internal dan sengaja tidak ikut ke Git.

## Persiapan akun (sekali saja)

1. Masuk ke akun Google pengirim.
2. Aktifkan **Verifikasi 2 Langkah** di https://myaccount.google.com/security
3. Buka https://myaccount.google.com/apppasswords dan buat sandi bernama "Email Massal". Google menampilkan 16 huruf.
4. Jika halaman itu tidak tersedia, minta admin Google Workspace mengizinkannya.

Jika alamat itu ternyata alias atau Google Group, login tidak bisa dilakukan. Alamatnya harus berupa akun pengguna.

## Cara mengirim

1. Klik dua kali **Buka Aplikasi.bat**. Biarkan jendela hitamnya terbuka.
2. Hubungkan akun dengan Sandi Aplikasi. Sandi tidak disimpan ke berkas, jadi diisi lagi setiap kali aplikasi dibuka.
3. Klik **Pilih mitra**, cari namanya, lalu centang. Nama mitra diambil dari kolom B dan email tujuan dari kolom G tab **Info Perseroan**. Klik **Ambil data terbaru** setelah mengubah spreadsheet. Untuk daftar lain, buka **Atau pakai berkas sendiri** (format: `contoh-penerima.csv`).
4. Tulis subjek dan isi. Klik nama kolom untuk menyisipkan data tiap mitra, misalnya `{{NAMA LENGKAP PERUSAHAN}}` atau `{{DIREKSI}}`.
5. Periksa pratinjau, lalu klik **Kirim uji ke diri sendiri**.
6. Klik **Kirim**.

Semua alamat di satu sel dianggap satu mitra. Mereka menerima satu email yang sama dan saling melihat alamatnya.

## Arti status

| Status | Arti |
|---|---|
| Terkirim | Diterima server Google. Jika alamatnya ternyata tidak ada, pemberitahuannya masuk ke Inbox pengirim. |
| Gagal | Tidak terkirim, bisa dikirim ulang dengan tombol. |
| Tidak pasti | Koneksi putus saat mengirim. Cek folder Terkirim dulu. |

Riwayat setiap pengiriman tersimpan di folder `riwayat`. Tombol kirim ulang hanya berfungsi selama aplikasi terbuka; setelah ditutup, pakai riwayat untuk melihat siapa yang sudah dikirimi.

## Batas

- Daftar mitra hanya bisa diambil selama spreadsheet bisa dibuka lewat tautan. Jika aksesnya ditutup, unduh tab Info Perseroan sebagai CSV dan pakai berkas itu.
- Alamat spreadsheet dan huruf kolomnya diatur di `pengaturan.json`.
- Google Workspace membatasi sekitar 2.000 penerima per hari (akun uji coba lebih rendah). Aplikasi berhenti sendiri jika batas tercapai.
- Lampiran sama untuk semua penerima, total maksimal 18 MB.
- Komputer harus punya Python. Jangan biarkan komputer tidur saat mengirim.
