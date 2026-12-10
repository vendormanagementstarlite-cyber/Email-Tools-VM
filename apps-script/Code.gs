/**
 * Email Massal versi web (Google Apps Script).
 * Email terkirim dari akun yang men-deploy aplikasi ini.
 *
 * Data internal disimpan di Properti Skrip, bukan di kode:
 *   SPREADSHEET_MITRA  tautan tab daftar mitra (diisi lewat halaman aplikasi)
 *   PENGGUNA           opsional, email rekan yang boleh memakai, dipisahkan koma
 */
const KOLOM_NAMA = 'B';
const KOLOM_EMAIL = 'G';
const MAKS_PENERIMA_PER_EMAIL = 50;
const BATAS_WAKTU_MS = 4 * 60 * 1000; // Apps Script menghentikan proses setelah 6 menit
const UMUR_CATATAN_DETIK = 6 * 60 * 60;
const POLA_ALAMAT = /^[A-Za-z0-9.!#$%&'*+\/=?^_`{|}~-]+@[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+$/;

function doGet() {
  wajibBoleh_();
  return HtmlService.createHtmlOutputFromFile('Index')
    .setTitle('Email Massal')
    // Agar bisa tampil di halaman GitHub Pages. Index.html menolak tampil di situs selain itu.
    .setXFrameOptionsMode(HtmlService.XFrameOptionsMode.ALLOWALL)
    .addMetaTag('viewport', 'width=device-width, initial-scale=1');
}

// Fungsi berakhiran "_" tidak bisa dipanggil dari halaman. Semua yang lain wajib memeriksa pengguna.
function wajibBoleh_() {
  const pemilik = Session.getEffectiveUser().getEmail().toLowerCase();
  const pengguna = Session.getActiveUser().getEmail().toLowerCase();
  const rekan = (PropertiesService.getScriptProperties().getProperty('PENGGUNA') || '')
    .toLowerCase().split(/[,;\s]+/).filter(Boolean);
  if (!pengguna || (pengguna !== pemilik && rekan.indexOf(pengguna) < 0)) {
    throw new Error('Akun Anda tidak punya izin memakai aplikasi ini.');
  }
  return pemilik;
}

function ambilAwal() {
  const pengirim = wajibBoleh_();
  return {
    pengirim: pengirim,
    sisaKuota: MailApp.getRemainingDailyQuota(),
    adaSpreadsheet: !!PropertiesService.getScriptProperties().getProperty('SPREADSHEET_MITRA'),
  };
}

function simpanSpreadsheet(tautan) {
  wajibBoleh_();
  bacaTab_(tautan); // gagal di sini berarti tautannya salah, jadi tidak disimpan
  PropertiesService.getScriptProperties().setProperty('SPREADSHEET_MITRA', tautan);
  return true;
}

function ambilMitra() {
  wajibBoleh_();
  const tautan = PropertiesService.getScriptProperties().getProperty('SPREADSHEET_MITRA');
  if (!tautan) throw new Error('Tautan spreadsheet mitra belum diisi.');
  return { tabel: bacaTab_(tautan), kolomNama: nomorKolom_(KOLOM_NAMA), kolomEmail: nomorKolom_(KOLOM_EMAIL) };
}

function nomorKolom_(huruf) {
  return huruf.split('').reduce(function (n, h) { return n * 26 + h.charCodeAt(0) - 64; }, 0) - 1;
}

function bacaTab_(tautan) {
  const id = /\/spreadsheets\/d\/([\w-]+)/.exec(String(tautan));
  if (!id) throw new Error('Tautan tidak dikenali. Salin alamat lengkap spreadsheet dari browser.');
  const gid = /[?&#]gid=(\d+)/.exec(tautan);
  let berkas;
  try {
    berkas = SpreadsheetApp.openById(id[1]);
  } catch (e) {
    throw new Error('Spreadsheet tidak bisa dibuka. Pastikan akun ini punya aksesnya.');
  }
  const tab = berkas.getSheets().filter(function (s) { return s.getSheetId() === Number(gid ? gid[1] : 0); })[0];
  if (!tab) throw new Error('Tab spreadsheet tidak ditemukan. Buka tab yang benar lalu salin tautannya lagi.');
  return tab.getDataRange().getDisplayValues();
}

function lampiran_(daftar) {
  return (daftar || []).map(function (f) {
    return Utilities.newBlob(Utilities.base64Decode(f.data), f.jenis || 'application/octet-stream', f.nama);
  });
}

/** Gambar di dalam isi email, dirujuk dari HTML sebagai "cid:<id>". */
function gambar_(daftar) {
  const hasil = {};
  (daftar || []).forEach(function (g) {
    hasil[g.id] = Utilities.newBlob(Utilities.base64Decode(g.data), g.jenis, g.id);
  });
  return hasil;
}

function kirimSatu_(pesan, nama, lampiran, gambar) {
  const email = { to: pesan.ke.join(','), subject: pesan.subjek, body: pesan.teks, name: nama, attachments: lampiran };
  if (pesan.html) { // kosong berarti mode teks biasa
    email.htmlBody = pesan.html;
    if (Object.keys(gambar).length) email.inlineImages = gambar;
  }
  MailApp.sendEmail(email);
}

function kirimUji(p) {
  const pemilik = wajibBoleh_();
  kirimSatu_({ ke: [pemilik], subjek: '[UJI] ' + p.pesan.subjek, teks: p.pesan.teks, html: p.pesan.html },
    p.nama, lampiran_(p.lampiran), gambar_(p.gambar));
  return MailApp.getRemainingDailyQuota();
}

/**
 * Mengirim satu kelompok email: {id, nama, lampiran, gambar, pesan: [{no, ke, subjek, teks, html}]}.
 * Status tiap email dicatat sebelum dan sesudah dikirim, sehingga permintaan yang terulang
 * tidak mengirim email yang sama dua kali.
 */
function kirimKelompok(p) {
  wajibBoleh_();
  const kunci = LockService.getScriptLock();
  if (!kunci.tryLock(5000)) throw new Error('Masih ada pengiriman lain yang berjalan. Coba lagi sebentar.');
  const mulai = Date.now();
  const hasil = [];
  const riwayat = [];
  let info = '';
  try {
    const catatan = CacheService.getScriptCache();
    const lampiran = lampiran_(p.lampiran);
    const gambar = gambar_(p.gambar);
    for (const pesan of p.pesan) {
      if (Date.now() - mulai > BATAS_WAKTU_MS) break;
      const k = p.id + ':' + pesan.no;
      const lama = catatan.get(k);
      if (lama === 'terkirim') { hasil.push({ no: pesan.no, status: 'terkirim', catatan: '' }); continue; }
      if (lama === 'mengirim') {
        hasil.push({ no: pesan.no, status: 'tidak pasti', catatan: 'Cek folder Terkirim sebelum mengirim ulang.' });
        continue;
      }
      let status = 'terkirim';
      let alasan = '';
      if (!pesan.ke.length || pesan.ke.length > MAKS_PENERIMA_PER_EMAIL ||
          !pesan.ke.every(function (a) { return POLA_ALAMAT.test(a); })) {
        status = 'gagal';
        alasan = 'Alamat tidak valid atau lebih dari ' + MAKS_PENERIMA_PER_EMAIL + ' penerima.';
      } else if (MailApp.getRemainingDailyQuota() < pesan.ke.length) {
        info = 'Batas kirim harian Google tercapai. Lanjutkan besok.';
        break;
      } else {
        catatan.put(k, 'mengirim', UMUR_CATATAN_DETIK);
        try {
          kirimSatu_(pesan, p.nama, lampiran, gambar);
        } catch (e) {
          status = 'gagal';
          alasan = String(e.message || e);
        }
        catatan.put(k, status, UMUR_CATATAN_DETIK);
      }
      hasil.push({ no: pesan.no, status: status, catatan: alasan });
      riwayat.push([new Date(), pesan.ke.join(', '), pesan.subjek, status, alasan]);
    }
  } finally {
    try {
      catatRiwayat_(riwayat);
    } catch (e) {
      info = (info + ' Riwayat tidak bisa ditulis: ' + e.message).trim();
    }
    kunci.releaseLock();
  }
  return { hasil: hasil, info: info, sisaKuota: MailApp.getRemainingDailyQuota() };
}

/** Dipakai halaman setelah koneksi putus, untuk mengetahui email mana yang sudah terkirim. */
function cekHasil(id, daftarNo) {
  wajibBoleh_();
  const kunci = LockService.getScriptLock();
  if (!kunci.tryLock(1000)) return { berjalan: true };
  kunci.releaseLock();
  const ada = CacheService.getScriptCache().getAll(daftarNo.map(function (n) { return id + ':' + n; }));
  return {
    berjalan: false,
    hasil: daftarNo.map(function (n) { return { no: n, status: ada[id + ':' + n] || 'antre' }; }),
  };
}

function bukaRiwayat_() {
  const prop = PropertiesService.getScriptProperties();
  const id = prop.getProperty('ID_RIWAYAT');
  if (id) {
    try { return SpreadsheetApp.openById(id); } catch (e) { /* sudah dihapus: buat yang baru */ }
  }
  const baru = SpreadsheetApp.create('Riwayat Email Massal');
  baru.getSheets()[0].appendRow(['Waktu', 'Email', 'Subjek', 'Status', 'Keterangan']);
  prop.setProperty('ID_RIWAYAT', baru.getId());
  return baru;
}

function catatRiwayat_(baris) {
  if (!baris.length) return;
  const tab = bukaRiwayat_().getSheets()[0];
  const awal = tab.getLastRow() + 1;
  if (awal + baris.length > tab.getMaxRows()) tab.insertRowsAfter(tab.getMaxRows(), baris.length + 100);
  tab.getRange(awal, 1, baris.length, 1).setNumberFormat('dd/MM/yyyy HH:mm');
  tab.getRange(awal, 2, baris.length, 4).setNumberFormat('@'); // teks, agar isi berawalan "=" tidak jadi rumus
  tab.getRange(awal, 1, baris.length, 5).setValues(baris);
}

/** 200 catatan pengiriman terbaru, yang paling baru di atas. */
function ambilRiwayat() {
  wajibBoleh_();
  const id = PropertiesService.getScriptProperties().getProperty('ID_RIWAYAT');
  if (!id) return [];
  let tab;
  try { tab = SpreadsheetApp.openById(id).getSheets()[0]; } catch (e) { return []; }
  const akhir = tab.getLastRow();
  if (akhir < 2) return [];
  const awal = Math.max(2, akhir - 199);
  return tab.getRange(awal, 1, akhir - awal + 1, 5).getDisplayValues().reverse();
}

function tautanRiwayat() {
  wajibBoleh_();
  return bukaRiwayat_().getUrl();
}
