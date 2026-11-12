# Persiapan Pendaftaran Hak Cipta (Program Komputer)

Dokumen kerja untuk mendaftarkan "Smart CCTV Vehicle Speed Monitor" sebagai
ciptaan jenis **program komputer** di Direktorat Jenderal Kekayaan Intelektual
(DJKI), berdasarkan UU No. 28 Tahun 2014 tentang Hak Cipta.

> Ini bukan nasihat hukum. Persyaratan, formulir, dan biaya bisa berubah:
> **cek ulang di situs resmi DJKI (pendaftaran hak cipta online) dan/atau
> sentra HKI kampus sebelum mengajukan.** Perlindungan hak cipta timbul
> otomatis saat ciptaan diwujudkan (deklaratif); pendaftaran/pencatatan
> berfungsi sebagai bukti, bukan syarat timbulnya hak.

## 1. Keputusan yang harus Anda ambil dulu

1. **Siapa Pemegang Hak Cipta?** Proyek ini akan dipakai di kampus. Jika
   dibuat dalam hubungan dinas/pekerjaan atau memakai fasilitas/dana kampus
   (mis. skripsi, hibah, penugasan), UU Hak Cipta dapat menjadikan institusi
   sebagai pemegang hak, atau kampus punya kebijakan HKI sendiri. Tanyakan ke
   sentra HKI/LPPM/pembimbing **sebelum** mendaftar. Hasilnya menentukan:
   pencipta = Anda; pemegang hak = Anda atau kampus (bisa perlu surat
   pengalihan hak).
2. **Nama pencipta resmi.** Berkas di repo memakai nama GitHub `ZaiskyDNA`.
   Formulir DJKI memakai **nama sesuai KTP** -- isi nama lengkap di sana, dan
   ganti/tambahkan di `LICENSE` bila ingin konsisten.
3. **Lisensi.** `LICENSE` saat ini "hak cipta dilindungi" (tanpa lisensi
   terbuka) -- pilihan paling konservatif. Mengganti ke lisensi terbuka
   adalah keputusan Anda, dan harus mempertimbangkan AGPL Ultralytics
   (lihat `THIRD_PARTY_NOTICES.md`).
4. **Tanggal pengumuman pertama.** Formulir menanyakan kapan ciptaan pertama
   kali diumumkan (mis. dipakai/dipublikasikan di kampus atau GitHub). Isi
   sesuai fakta; jangan menebak.

## 2. Bahan yang biasanya diminta (verifikasi di situs resmi)

- Data pencipta/pemegang hak: nama, alamat, kewarganegaraan, KTP.
- Judul ciptaan, jenis ciptaan (program komputer), tanggal & tempat
  pengumuman pertama, uraian singkat ciptaan (draf di bawah).
- Contoh ciptaan: lazimnya berkas yang menunjukkan ciptaan itu -- untuk
  program komputer, cuplikan kode sumber, tangkapan layar antarmuka, dan/atau
  buku petunjuk. Siapkan: `docs/quickstart.md`, tangkapan layar halaman
  (Cameras, Live View, Speed Records, Calibrate), dan cuplikan kode sumber.
- Surat pernyataan, bukti pembayaran, dan (bila pemegang hak bukan pencipta)
  dokumen pengalihan hak -- ikuti templat di situs resmi.

## 3. Draf uraian ciptaan (untuk diedit)

**Judul:** Smart CCTV Vehicle Speed Monitor

**Jenis:** Program komputer

**Uraian:** Aplikasi web untuk memperkirakan kecepatan kendaraan dari video
kamera CCTV. Sistem mendeteksi dan melacak kendaraan (mobil, sepeda motor,
bus, truk) dengan model visi komputer, memetakan piksel gambar ke jarak nyata
lewat kalibrasi homografi, lalu menghitung kecepatan dari waktu tempuh antara
dua garis acuan. Terdiri dari modul visi komputer (`vision/`), API server
berbasis FastAPI dengan basis data SQLite (`backend/`), dan antarmuka admin
berbasis web (`frontend/`) untuk manajemen kamera, wizard kalibrasi,
tampilan langsung, catatan kecepatan, dan pengaturan retensi data. Dilengkapi
autentikasi admin, penandaan pelanggaran batas kecepatan, dan penyimpanan
snapshot bukti.

**Bagian karya asli:** seluruh kode di `backend/`, `vision/`, `frontend/`,
`scripts/`, `tests/`, dan dokumentasi `docs/`, `PRD.md`.

**Bukan karya asli (komponen pihak ketiga):** lihat `THIRD_PARTY_NOTICES.md`.

## 4. Kondisi repositori yang sudah disiapkan

- `LICENSE` dan `THIRD_PARTY_NOTICES.md` di akar repo.
- Header hak cipta di setiap berkas kode (`.py`, `.js`, `.css`, `.html`).
- Tulisan "(c) 2026 ZaiskyDNA" dengan tautan ke https://github.com/ZaiskyDNA
  di sidebar dan halaman login.
- Riwayat git (commit dengan tanggal dan penulis) bisa dipakai sebagai bukti
  pendukung kapan dan oleh siapa kode dibuat.
- Jangan menyertakan video, bobot model, snapshot, atau data kampus dalam
  contoh ciptaan.

## 4a. Berkas contoh ciptaan (dibuat 2026-11-12)

DJKI meminta contoh ciptaan program komputer berupa **sampul, program, dan manual
penggunaan program**, dalam PDF, maksimal 20 MB ([DJKI – syarat & prosedur](https://www.dgip.go.id/menu-utama/hak-cipta/syarat-prosedur)).
Isi manual yang lazim diminta sentra HKI kampus: sampul, nama pencipta, daftar isi,
langkah penggunaan, dan tangkapan layar program.

| Berkas | Isi | Ukuran |
|---|---|---|
| `manual_book.pdf` | Sampul, daftar isi, 13 bab panduan bahasa awam, 11 tangkapan layar | 22 hlm, ±6 MB |
| `source_code.pdf` | Sampul, pengantar, alur kerja, daftar berkas, 14 berkas kode inti kecepatan + helm dengan penjelasan per berkas | ±30 hlm, ±0,2 MB |

Cakupan: **penegakan kecepatan dan helm**. Listing kode hanya memuat perintah
program (catatan pemrogram tidak dimuat, karena merujuk dokumen proyek lain); isinya
diperiksa otomatis identik dengan program setiap kali PDF dibuat.

Membuat ulang kedua PDF (setelah mengisi nama di sampul atau mengubah kode):

```bash
.venv/bin/python docs/hak_cipta/build_hki.py
```

- Nama di sampul masih `[Nama lengkap ... sesuai KTP]`: ganti di `manual_book.md`
  dan di `COVER` dalam `build_hki.py`, lalu jalankan ulang.
- Kode sumber diambil langsung dari berkasnya, jadi tidak pernah berbeda dari program.
- Tangkapan layar (`gambar/`) diambil dari salinan database sementara dengan akun
  contoh; data asli dan akun asli tidak disentuh. Foto pelanggar helm tidak ikut.
- `gambar/` dan `*.pdf` di-*gitignore* karena memuat gambar kamera kampus.

Bila diminta dalam satu berkas, gabungkan: `pdfunite manual_book.pdf source_code.pdf contoh_ciptaan.pdf`.

## 5. Yang sengaja BELUM dilakukan

- Tidak ada klaim akurasi: kalibrasi belum divalidasi GPS (lihat `CLAUDE.md`).
  Jangan menulis angka akurasi dalam uraian ciptaan.
- Tidak ada perubahan fungsi program demi pendaftaran; perubahan hanya
  menambah pemberitahuan hak cipta dan merapikan tampilan.
