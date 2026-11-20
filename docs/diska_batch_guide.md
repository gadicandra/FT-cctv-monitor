# Panduan: Memproses Rekaman Kecepatan dari DISKA

PRD §6.10 (FR-31–FR-35). Rekaman kamera jalan yang diunggah tim SHE ke DISKA
diproses langsung dari DISKA (tanpa diunduh manual), lalu daftar pelanggar
dan fotonya diunggah kembali ke DISKA.

```
Tim SHE  ── unggah video 4K ──▶  DISKA: …/Video CCTV
                                      │  dibaca langsung (streaming)
Server smart-cctv  ◀──────────────────┘
  4K → 1280×720 → deteksi → lacak → kecepatan (kalibrasi kamera)
  ── unggah hasil ──▶  DISKA: …/Hasil Penangkapan/<tanggal>/
Tim SHE berjaga membuka folder Hasil Penangkapan
```

**Hasilnya bukan siaran langsung** — pelanggar diketahui setelah rekaman
diunggah dan diproses. Angka kecepatan belum divalidasi GPS (CLAUDE.md,
"Calibration debt"), jadi hasil adalah gambaran, bukan bukti sanksi.

## 1. Sekali saja: akses DISKA

DISKA = Nextcloud 29, login lewat SSO UGM. Program tidak bisa memakai kata
sandi SSO, jadi dibutuhkan **app password**.

**Alamat WebDAV** (akun yang menerima folder bersama):
1. Masuk ke <https://diska.ugm.ac.id> lewat SSO UGM.
2. **Files** → **Files settings** (roda gigi kiri bawah) → bagian **WebDAV**.
3. Salin alamatnya: `https://diska.ugm.ac.id/remote.php/dav/files/<USERNAME>/`.
   `<USERNAME>` di situ yang dipakai program (bisa berbeda dari nama SSO).

**App password:**
1. Avatar (kanan atas) → **Personal settings** → **Security**.
2. Paling bawah (**Devices & sessions**): isi `smart-cctv-server`, klik
   **Create new app password**.
3. Salin — hanya muncul sekali. Bisa dicabut di daftar yang sama.

**Folder bersama** harus dibagikan ke akun itu dengan izin **edit** (agar
hasil bisa diunggah). Folder yang dibagikan bisa muncul di tempat lain di
akun penerima — samakan path dengan yang terlihat di Files.

## 2. Konfigurasi di server (`.env`)

Semua pengaturan disimpan di file `.env` di root repo. Server, skrip, dan
cron membacanya sendiri saat mulai, jadi tidak perlu `export` di setiap
terminal.

```bash
cp env.example .env
chmod 600 .env          # hanya pemilik akun yang bisa membaca
nano .env               # isi DISKA_USER, DISKA_BASE_URL, DISKA_APP_PASSWORD
```

Bagian DISKA di `.env`:

```bash
DISKA_BASE_URL=https://diska.ugm.ac.id/remote.php/dav/files/<USERNAME>
DISKA_USER=<USERNAME>
DISKA_APP_PASSWORD=<app password dari langkah 1>
DISKA_INPUT_DIR="AmbassadorSHE/Penangkapan Kecepatan/Video CCTV"
DISKA_OUTPUT_DIR="AmbassadorSHE/Penangkapan Kecepatan/Hasil Penangkapan"
DISKA_RESULT_RETENTION_DAYS=60
```

- Path yang mengandung spasi **wajib** diberi tanda kutip.
- `.env` sudah diabaikan git (`.env*` di `.gitignore`). Jangan commit,
  kirim lewat chat, atau salin ke DISKA.
- Setelah mengubah `.env`, **restart server**. File hanya dibaca saat start.
- Variabel yang sudah di-`export` atau diset lewat systemd `Environment=`
  tetap menang atas isi `.env`.

Cek akses (hanya mencetak nama file):

```bash
python scripts/run_diska_batch.py --list
```

## 3. Kamera dan kalibrasi

Batch memakai **kalibrasi kamera kecepatan yang sudah ada** — tidak ada
kalibrasi baru khusus DISKA.

- Rekaman ekspor hanya 4K (3840×2160). Setiap frame diperkecil ke ukuran
  frame kalibrasi (mis. 1280×720) sebelum deteksi (FR-32). Rasio sisi harus
  sama (16:9); kalau tidak, video ditolak sebelum diproses.
- **Syarat:** sudut pandang rekaman 4K harus sama dengan stream tempat
  kalibrasi dibuat. Cek sekali: buka **Live View** atau satu snapshot hasil,
  lihat apakah garis ENTRY/EXIT jatuh di posisi jalan yang sama. Kalau
  meleset, kalibrasi ulang lewat wizard.
- Kalibrasi lama yang tidak menyimpan ukuran frame tidak bisa memperkecil
  otomatis; simpan ulang kalibrasinya lewat wizard (`frame_width/height`
  ikut tersimpan) atau ekspor video di resolusi yang sama.

## 4. Nama file video

Jam pelanggaran diambil dari **nama file**, bukan dari waktu proses (FR-33).
Dua bentuk diterima:

| Bentuk | Contoh |
|---|---|
| Kesepakatan (jam WIB) | `DTNTF_20261105_0700.mp4`, `DTNTF_20261105_070030.mp4` |
| Nama ekspor UniFi Protect apa adanya | `DTNTF 11-5-2026, 07.00.00 GMT+7 - 11-5-2026, 07.29.59 GMT+7.mp4` |

Nama lain ditolak dengan pesan "rename it to CAMERA_YYYYMMDD_HHMM.mp4" dan
dicoba lagi pada run berikutnya setelah diganti nama.

## 4a. Mengunggah video besar ke DISKA

Unggah lewat situs DISKA sering gagal untuk berkas besar. Gunakan skrip ini
(memakai `.env` yang sama); berkas dikirim per potongan 50 MB, potongan yang
putus dicoba ulang, dan bila tetap gagal cukup jalankan perintah yang sama
lagi -- potongan yang sudah ada di DISKA dilewati.

```bash
python scripts/upload_diska.py "/path/Portal Keluar ... .mp4"     # ke DISKA_INPUT_DIR
python scripts/upload_diska.py ~/exports/*.mp4                    # banyak berkas
python scripts/upload_diska.py video.mp4 --dest "Folder/Lain"     # folder lain
```

Berkas dengan nama dan ukuran sama yang sudah ada di DISKA dilewati.

## 5. Menjalankan

**Dari dashboard:** menu **DISKA Batch** → pilih kamera kecepatan → **Process
DISKA folder**. Kemajuan per video (persen, fps) dan tabel status tampil di
halaman yang sama.

**Dari terminal / cron:**

```bash
python scripts/run_diska_batch.py --camera-id <ID_KAMERA>
```

Aturan:
- Satu video sekali, urut nama. Video yang sudah `done` dilewati; video yang
  diunggah ulang (ETag berubah) diproses lagi; yang `error` dicoba lagi.
- Batch dan kamera kecepatan live **berbagi satu slot** — tidak bisa jalan
  bersamaan (409).
- Video yang terputus di tengah (jaringan) ditandai `error`, hasilnya tidak
  diunggah.

Perkiraan lama: ±22 fps pada laptop pengembang (CPU, dekode 4K + YOLO 720p),
jadi 1 jam rekaman 24 fps ≈ 65 menit.

## 6. Hasil di DISKA

```
Hasil Penangkapan/
  2026-11-05/                         # tanggal rekaman (WIB)
    DTNTF_20261105_0700_pelanggar.xlsx  # selalu ada; "Tidak ada pelanggar" bila nol
    DTNTF_20261105_0700_foto.zip        # hanya bila ada pelanggar
```

Kolom Excel: ID, kamera, video, tanggal, jam (WIB), kelas, kecepatan, batas,
arah, kualitas (`plausible`/`implausible`), nama foto.

Rekaman yang sama juga ada di **Speed Records** dashboard.

## 7. Retensi 60 hari

`scripts/run_retention_cleanup.py` (cron harian yang sudah ada) juga menghapus
folder tanggal di `Hasil Penangkapan` yang lebih tua dari
`DISKA_RESULT_RETENTION_DAYS` (bawaan 60). Folder yang **bukan** bernama
tanggal (mis. catatan tim) tidak disentuh. Bila variabel DISKA tidak diset,
langkah ini dilewati.

Foto bukti lokal di server mengikuti halaman **Settings** (bawaan 30 hari).

**Privasi (PRD §15.3):** foto dengan plat terbaca adalah data pribadi.
Folder hasil hanya untuk tim SHE; jangan dibagikan ulang atau dikirim lewat
WhatsApp.

## 8. Masalah umum

| Gejala | Penyebab |
|---|---|
| `DISKA is not configured: set …` | `.env` belum ada, belum diisi, atau server belum di-restart setelah diubah |
| `HTTP 401` | Username/app password salah, atau app password dicabut |
| `HTTP 404` pada daftar | Path folder tidak cocok dengan yang terlihat di Files akun ini |
| `HTTP 403` saat unggah | Folder dibagikan tanpa izin edit |
| `different aspect ratio` / `smaller than the calibration frame` | Video bukan rekaman kamera itu, atau resolusinya lain |
| `remote video ended early` | Koneksi putus di tengah; jalankan lagi |
| `has no recording start time` | Ganti nama file (§4) |

## 9. Serah terima

Saat pemilik app password berganti (mis. masa magang selesai): buat app
password dari akun penerus, bagikan folder ke akun itu, ganti `DISKA_USER`,
`DISKA_BASE_URL`, `DISKA_APP_PASSWORD` di `.env`, lalu restart server. Tidak ada
perubahan kode. Cabut app password lama.
