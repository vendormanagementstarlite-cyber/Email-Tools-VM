// Uji dengan layanan Google tiruan. Tidak ada email sungguhan yang terkirim.
//   node uji.mjs           menjalankan uji otomatis
//   node uji.mjs --layani  membuka halaman di http://127.0.0.1:8797 dengan data palsu
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import http from 'node:http';
import vm from 'node:vm';

const baca = f => readFileSync(new URL(f, import.meta.url), 'utf8');
const JUDUL = ['No', 'SINGKATAN', 'NAMA', 'JENIS', 'STATUS MITRA', 'ALAMAT', 'DIREKSI', 'NO HP', 'EMAIL', ''];
const baris = (nama, email, status = 'Aktif', direksi = 'Budi') => ['1', nama, 'PT ' + nama, '', status, '', direksi, '', email, '0'];
const TABEL = [JUDUL, baris('SATU', 'satu@example.com ; dua@example.com'), baris('DUA', 'mailto:tiga@example.com', 'Tidak Aktif', ''),
  baris('KOSONG', ''), baris('SALAH', 'kontak@salah'), baris('GAGAL', 'gagal@example.com'),
  ...Array.from({ length: 20 }, (_, i) => baris('MITRA ' + (i + 1), `m${i + 1}@example.com`))];

function dunia({ pengguna = 'pemilik@example.com', kuota = 1500 } = {}) {
  const prop = {}, cache = {}, d = { terkirim: [], riwayat: [], kuota, prop, cache, terkunci: false };
  const log = { appendRow: r => d.riwayat.push(r), getLastRow: () => d.riwayat.length, getMaxRows: () => 1000,
    getRange: (b, k, n) => ({ setNumberFormat() {}, setValues: v => d.riwayat.push(...v),
      getDisplayValues: () => d.riwayat.slice(b - 1, b - 1 + n).map(r => r.map(String)) }) };
  const berkasLog = { getSheets: () => [log], getId: () => 'LOG', getUrl: () => 'https://example.com/riwayat' };
  const ctx = vm.createContext({
    Session: { getEffectiveUser: () => ({ getEmail: () => 'pemilik@example.com' }), getActiveUser: () => ({ getEmail: () => pengguna }) },
    PropertiesService: { getScriptProperties: () => ({ getProperty: k => prop[k] ?? null, setProperty: (k, v) => { prop[k] = v; } }) },
    CacheService: { getScriptCache: () => ({ get: k => cache[k] ?? null, put: (k, v) => { cache[k] = v; },
      getAll: ks => Object.fromEntries(ks.filter(k => k in cache).map(k => [k, cache[k]])) }) },
    LockService: { getScriptLock: () => ({ tryLock: () => !d.terkunci, releaseLock() {} }) },
    SpreadsheetApp: { create: () => berkasLog, openById: id => {
      if (id === 'LOG') return berkasLog;
      if (id !== 'MITRA') throw Error('x');
      return { getSheets: () => [{ getSheetId: () => 7, getDataRange: () => ({ getDisplayValues: () => TABEL }) }] };
    } },
    Utilities: { base64Decode: s => Buffer.from(s, 'base64'), newBlob: (data, jenis, nama) => ({ data: data.toString(), jenis, nama }) },
    MailApp: { getRemainingDailyQuota: () => d.kuota, sendEmail: m => {
      if (m.to.includes('gagal')) throw Error('Invalid email');
      d.kuota -= m.to.split(',').length;
      d.terkirim.push(m);
    } },
    HtmlService: {},
  });
  vm.runInContext(baca('Code.gs'), ctx);
  // JSON bolak-balik meniru google.script.run
  d.panggil = (f, ...a) => JSON.parse(JSON.stringify(ctx[f](...JSON.parse(JSON.stringify(a))) ?? null));
  return d;
}

function uji() {
  const html = baca('Index.html');
  assert.ok(!html.split('<script>')[1].includes('//'), 'HtmlService bisa memotong baris yang berisi dua garis miring');
  const L = vm.createContext({});
  vm.runInContext(html.split('/* <logika> */')[1].split('/* </logika> */')[0], L);
  const sama = (a, b) => assert.deepEqual(JSON.parse(JSON.stringify(a)), b);

  for (const [t, h] of [['a@x.id ; b@x.id', ['a@x.id', 'b@x.id']], ['a@x.id: b@x.id', ['a@x.id', 'b@x.id']],
    ['Email : a@x.id', ['a@x.id']], ['mailto:a@x.id', ['a@x.id']], ["'a@x.id'", ['a@x.id']],
    ['"PT X" <a@x.id>', ['a@x.id']], ['a@x.id, A@x.id', ['a@x.id']], ['bimsakti', []]]) sama(L.pisahAlamat(t).alamat, h);

  const bingkai = vm.createContext({});
  vm.runInContext(html.match(/const SITUS=.*\nfunction bingkaiSah.*\n/)[0] + 'this.SITUS=SITUS', bingkai);
  const google = ['https://n-abc-0lu-script.googleusercontent.com', 'https://script.google.com'];
  assert.ok(bingkai.bingkaiSah([]) && bingkai.bingkaiSah(google) && bingkai.bingkaiSah([...google, bingkai.SITUS]));
  for (const o of ['https://jahat.com', 'https://script.google.com.jahat.com', 'https://lain.github.io', 'null'])
    assert.ok(!bingkai.bingkaiSah([...google, o]), o);

  const d = dunia();
  assert.equal(d.panggil('ambilAwal').adaSpreadsheet, false);
  assert.throws(() => d.panggil('simpanSpreadsheet', 'https://docs.google.com/spreadsheets/d/LAIN/edit'), /tidak bisa dibuka/);
  assert.throws(() => d.panggil('simpanSpreadsheet', 'https://docs.google.com/spreadsheets/d/MITRA/edit?gid=1'), /Tab/);
  d.panggil('simpanSpreadsheet', 'https://docs.google.com/spreadsheets/d/MITRA/edit?gid=7#gid=7');
  const s = L.bacaMitra(d.panggil('ambilMitra'));
  sama(s.mitra.slice(0, 5).map(m => [m.nama, m.alamat.length, m.masalah]), [['PT SATU', 2, ''], ['PT DUA', 1, ''],
    ['PT KOSONG', 0, 'Belum ada email'], ['PT SALAH', 1, 'Alamat tidak valid: kontak@salah'], ['PT GAGAL', 1, '']]);

  const isi = { html: 'Yth. <b>{{direksi}}</b> {{nama}}', teks: 'Yth. {{direksi}} {{nama}}' };
  s.mitra[0].data.direksi = 'Budi <i>';
  const p1 = L.susun(s.mitra[0], 1, 'Info {{NAMA}}', isi), p2 = L.susun(s.mitra[1], 2, 'Info {{NAMA}}', isi);
  assert.equal(p1.subjek, 'Info PT SATU');
  assert.equal(p2.catatan, 'Kolom direksi kosong');
  assert.ok(p1.html.includes('Yth. <b>Budi &#60;i&#62;</b> PT SATU'), 'data mitra tidak boleh menjadi HTML');
  assert.equal(p1.teks, 'Yth. Budi <i> PT SATU');
  assert.equal(L.susun(s.mitra[0], 1, 'x', { html: '', teks: 'biasa' }).html, '', 'mode teks biasa');
  assert.equal(L.isianTerpecah({ html: '{{NA<b>MA}}</b>', teks: '{{NAMA}}' }), true);
  assert.equal(L.isianTerpecah(isi), false);
  assert.equal(L.susun(s.mitra[1], 1, 'x', { html: 'Yth. {{NAMA MITRA}},', teks: 'Yth. {{NAMA MITRA}},' }).teks, 'Yth. PT DUA,');
  sama(L.kolomAsing('{{NAMA MITRA}}', s.kolom), []);
  sama(L.kolomAsing('{{Nama}} {{Entah}}', s.kolom), ['Entah']);

  const minta = { id: 'k1', nama: 'VM', lampiran: [{ nama: 'a.txt', jenis: 'text/plain', data: Buffer.from('halo').toString('base64') }],
    gambar: [{ id: 'gambar1', jenis: 'image/png', data: Buffer.from('png').toString('base64') }],
    pesan: [p1, p2, L.susun(s.mitra[4], 3, 'x', { html: 'x', teks: 'x' }), { ...p1, no: 4, ke: ['jelek'] }] };
  sama(d.panggil('kirimKelompok', minta).hasil.map(h => h.status), ['terkirim', 'terkirim', 'gagal', 'gagal']);
  assert.equal(d.terkirim[0].to, 'satu@example.com,dua@example.com');
  assert.equal(d.terkirim[0].attachments[0].data, 'halo');
  assert.equal(d.terkirim[0].inlineImages.gambar1.data, 'png');
  assert.equal(d.riwayat.length, 5);
  const riwayat = d.panggil('ambilRiwayat');
  assert.equal(riwayat.length, 4);
  assert.equal(riwayat[0][3], 'gagal', 'yang terbaru di atas');
  assert.equal(dunia().panggil('ambilRiwayat').length, 0);
  d.panggil('kirimKelompok', minta);
  assert.equal(d.terkirim.length, 2, 'permintaan berulang tidak mengirim dobel');
  sama(d.panggil('cekHasil', 'k1', [1, 3, 9]).hasil.map(h => h.status), ['terkirim', 'gagal', 'antre']);
  d.cache['k2:1'] = 'mengirim';
  assert.equal(d.panggil('kirimKelompok', { ...minta, id: 'k2', pesan: [p1] }).hasil[0].status, 'tidak pasti');
  d.terkunci = true;
  assert.throws(() => d.panggil('kirimKelompok', minta), /lain yang berjalan/);
  assert.equal(d.panggil('cekHasil', 'k1', [1]).berjalan, true);

  const q = dunia({ kuota: 2 }).panggil('kirimKelompok', { id: 'q', nama: '', lampiran: [], pesan: [p1, p2] });
  assert.equal(q.hasil.length, 1);
  assert.match(q.info, /Batas kirim/);

  const fungsi = [...baca('Code.gs').matchAll(/^function (\w+)\(/gm)].map(m => m[1]).filter(f => !f.endsWith('_'));
  assert.ok(fungsi.length >= 8);
  for (const asing of ['orang@example.com', '']) {
    for (const f of fungsi.filter(f => f !== 'wajibBoleh_')) {
      assert.throws(() => dunia({ pengguna: asing }).panggil(f, {}, []), /tidak punya izin/, f);
    }
  }
  const rekan = dunia({ pengguna: 'rekan@example.com' });
  rekan.prop.PENGGUNA = 'Rekan@example.com, x@example.com';
  assert.equal(rekan.panggil('ambilAwal').pengirim, 'pemilik@example.com');
  console.log(`Semua uji lolos (${fungsi.length} fungsi publik terlindungi).`);
}

function layani() {
  const d = dunia();
  let putus = false;
  const tiruan = `<script>window.google={script:{run:(function buat(ok,no){return new Proxy({},{get:(_,f)=>
    f==='withSuccessHandler'?g=>buat(g,no):f==='withFailureHandler'?g=>buat(ok,g):
    (...a)=>{fetch('/panggil',{method:'POST',body:JSON.stringify([f,a])}).then(r=>r.json()).then(j=>j.salah?no(Error(j.salah)):ok(j.hasil),no)}})})()}}</script>`;
  http.createServer(async (q, s) => {
    if (q.url === '/putus') { putus = true; return s.end('ok'); }
    if (q.method !== 'POST') {
      s.setHeader('content-type', 'text/html; charset=utf-8');
      return s.end(baca('Index.html').replace(/<body[^>]*>/, b => b + tiruan));
    }
    let t = '';
    for await (const c of q) t += c;
    const [f, a] = JSON.parse(t);
    let j;
    try { j = { hasil: d.panggil(f, ...a) }; } catch (e) { j = { salah: 'Error: ' + e.message }; }
    if (putus && f === 'kirimKelompok') { putus = false; j = { salah: 'NetworkError: koneksi putus' }; } // terkirim, tetapi jawabannya hilang
    s.end(JSON.stringify(j));
  }).listen(8797, '127.0.0.1', () => console.log('http://127.0.0.1:8797'));
}

process.argv.includes('--layani') ? layani() : uji();
