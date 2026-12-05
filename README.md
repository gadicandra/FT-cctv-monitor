# NETRA (Neural Traffic Analytics)

Sistem pemantau pelanggaran kecepatan kendaraan dan penggunaan helm berbasis kamera
CCTV yang sudah terpasang. NETRA menangani dua jenis pelanggaran:

| Pemantauan | Apa yang dilakukan |
|---|---|
| **Batas kecepatan** | Mengenali mobil dan sepeda motor di kamera jalan, mengukur kecepatannya, lalu menandai kendaraan yang melebihi batas |
| **Penggunaan helm** | Memeriksa pengendara dan penumpang sepeda motor di kamera gerbang, lalu menandai orang yang tidak memakai helm |

Setiap pelanggaran disimpan bersama **foto bukti**, dan semuanya dikelola lewat
dashboard web. Tidak ada alat tambahan di jalan seperti radar atau sensor: program
hanya membaca gambar dari kamera.

> **Penting.** Hasil program adalah alat bantu bagi petugas, **bukan bukti hukum**.
> Angka kecepatan adalah perkiraan dari gambar kamera, dan setiap temuan helm wajib
> diperiksa petugas sebelum dianggap pelanggaran. Program tidak mengenali identitas
> orang: tidak membaca wajah dan tidak membaca pelat nomor.

---

## Daftar isi

1. [Cara kerja](#1-cara-kerja)
2. [Instalasi dan menjalankan](#2-instalasi-dan-menjalankan)
3. [Panduan penggunaan](#3-panduan-penggunaan)
4. [Struktur proyek](#4-struktur-proyek)
5. [Masalah umum](#5-masalah-umum)
6. [Hak cipta dan lisensi](#6-hak-cipta-dan-lisensi)

---

## 1. Cara kerja

### Kecepatan

1. **Kalibrasi sekali per kamera.** Petugas menandai sepetak jalan pada gambar kamera
   dan memasukkan ukuran aslinya dalam meter. Program lalu bisa mengubah posisi di
   gambar menjadi posisi di jalan, walaupun benda yang jauh tampak lebih kecil.
2. **Dua garis di jalan.** Garis **masuk** dan garis **keluar**, dengan jarak nyata
   yang sudah diketahui.
3. **Deteksi dan pelacakan.** Kecerdasan buatan (YOLO11) mengenali kendaraan, dan
   pelacak (ByteTrack) memberi setiap kendaraan nomor tetap dari gambar ke gambar.
4. **Hitung kecepatan.** Kecepatan = jarak antargaris ÷ waktu tempuh. Kendaraan di
   atas batas ditandai *overspeed*, dan foto buktinya disimpan.

### Helm

1. **Area lajur gerbang** sudah ditentukan per gerbang; hanya motor di dalam lajur
   yang diperiksa.
2. **Model helm** mengenali empat hal: helm, kepala tanpa helm, pengendara, dan motor.
3. **Setiap kepala dipasangkan** ke orangnya, dan orang ke motornya, termasuk
   penumpang. Pejalan kaki tidak ikut diperiksa.
4. **Keputusan dari banyak gambar.** Seseorang dinyatakan tanpa helm hanya bila
   sebagian besar gambar lintasannya menunjukkan hal itu. Satu orang dicatat paling
   banyak satu kali per lintasan, dengan tiga foto bukti.
5. **Petugas memeriksa** setiap temuan: *Confirm* atau *Reject*.

---

## 2. Instalasi dan menjalankan

NETRA dijalankan di server dengan Docker, dalam salah satu dari dua mode:

| Mode | Server | Isi |
|---|---|---|
| **Kecepatan** (`speed`) | CPU ≥ 4 thread, RAM ≥ 4 GB | Pemantauan kecepatan, DISKA Batch, Upload DISKA |
| **Full** (`full`) | CPU ≥ 8 thread, RAM ≥ 16 GB, atau GPU NVIDIA | Semua fitur, termasuk pemeriksaan helm |

Langkah deploy ke server yang dipakai (mode Kecepatan; image dibangun di laptop
karena server tidak bisa mengakses GitHub, PyPI, dan Docker Hub) ada di
**[`docs/DEPLOY.md`](docs/DEPLOY.md)**. Mode Full di server lain: isi
`COMPOSE_PROFILES=full` dan model helm, lalu `docker compose up -d --build`.

Kamera RTSP hanya bisa dipakai bila server berada di jaringan yang menjangkau kamera.
Model kecerdasan buatan tidak disimpan di repositori: `yolo11n.pt` (kecepatan) dan
model helm privat (`helm-v1.pt`/`helm-v2.pt`, hanya dengan izin pencipta).

---

## 3. Panduan penggunaan

### 3.1 Menu

| Menu | Kegunaan |
|---|---|
| **Cameras** | Daftar kamera, menambah kamera, memulai pemantauan |
| **Live View** | Tayangan langsung kamera kecepatan beserta angka kecepatannya |
| **Speed Records** | Catatan kecepatan dan pelanggar kecepatan |
| **Helmet Violations** | Tayangan langsung kamera gerbang dan daftar pelanggaran helm (mode full) |
| **DISKA Batch** | Memproses rekaman kecepatan dari folder DISKA; hasil (Excel + foto) diunggah kembali ke DISKA |
| **Upload DISKA** | Mengunggah video besar ke DISKA per potongan 50 MB, bisa dilanjutkan bila terputus |
| **Settings** | Lama penyimpanan data |

**Peran akun:** `developer` memakai semua menu; `viewer` hanya melihat **Speed
Records** (memfilter, unduh Excel dan ZIP foto). Peran diatur dengan
`scripts/create_admin.py --role` dan `scripts/set_role.py`.

### 3.2 Mendaftarkan kamera

**Cameras → + Add camera**, lalu isi:

| Kolom | Isi |
|---|---|
| Camera name, Location | Nama dan lokasi kamera |
| Analytic | **Speed monitoring** untuk kamera jalan; **Helmet violations — portal MSK / KEL** untuk kamera gerbang |
| Source type | **RTSP stream** untuk kamera langsung, **Video file** untuk rekaman di `datasets/videos/` |
| Source URL | Alamat kamera dengan kata `{credential}` di tempat token, misalnya `rtsps://192.168.1.10:7441/{credential}?enableSrtp` |
| Credential ref | Nama variabel di `.env`, misalnya `ROAD_CAMERA_TOKEN` |
| Speed limit (km/h) | Batas kecepatan (kamera kecepatan saja) |
| Direction A / B | Nama arah, misalnya `masuk` / `keluar` (kamera kecepatan saja) |

Kamera helm memakai stream **4K (3840×2160)**, karena area lajurnya dibuat pada
ukuran itu, dan tidak perlu kalibrasi.

### 3.3 Kalibrasi kamera kecepatan

Dilakukan **sekali** per kamera, dan diulang bila kamera bergeser. Siapkan ukuran
asli sepetak jalan yang terlihat di kamera, diukur langsung di lokasi dengan meteran.

1. Di kartu kamera, klik **Calibrate**, lalu **Capture reference frame**.
2. Klik **empat sudut** sepetak jalan secara berurutan: **P1** kiri-jauh, **P2**
   kanan-jauh, **P3** kanan-dekat, **P4** kiri-dekat. Semua titik harus di permukaan
   jalan.
3. Klik dua titik untuk **garis masuk**, lalu dua titik untuk **garis keluar**.
4. Isi ukuran asli:
   - **World width** = **lebar** jalan, yaitu panjang sisi P1–P2.
   - **World height** = **panjang** jalan, yaitu jarak dari sisi P1–P2 ke sisi P4–P3.
5. Klik **Compute & save calibration**.

**Cek hasilnya:** angka *Zone distance* harus hampir sama dengan jarak antara kedua
garis bila diukur di jalan. Kalau jauh berbeda, lebar dan panjang kemungkinan
tertukar; ulangi langkah 4.

Kalibrasi menyimpan ukuran gambar tempat titik diklik. Bila kamera nanti dipakai pada
resolusi lebih tinggi dengan sudut pandang sama (misalnya 4K, padahal kalibrasi dibuat
di 720p), gambar diperkecil otomatis.

Kalibrasi yang sudah ada dalam berkas JSON bisa dimasukkan tanpa klik ulang:

```bash
docker compose exec speed python scripts/import_calibration.py configs/cameras/<kamera>.json --name "<Nama Kamera>"
```

### 3.4 Memantau kecepatan

1. **Cameras → Start monitoring** pada kamera kecepatan.
2. Buka **Live View**: kotak tiap kendaraan, garis masuk (biru), garis keluar
   (merah), dan angka kecepatan setelah kendaraan melewati kedua garis.
3. Kolom *Recent detections* tetap diperbarui walaupun tayangan video tersendat.
4. Berhenti: **Cameras → Stop**.

### 3.5 Catatan kecepatan

**Speed Records**: saring menurut kamera, jenis kendaraan, waktu, dan rentang
kecepatan; centang **Overspeed only** untuk melihat pelanggar saja.

- **Export Excel**: tabel sesuai saringan.
- **Download snapshots (ZIP)**: foto bukti pelanggar sesuai saringan.
- **Delete**: menghapus catatan sesuai saringan, setelah konfirmasi.

### 3.6 Memantau helm

1. **Helmet Violations**, lalu **Start** pada gerbang yang diinginkan. Tunggu sekitar
   satu menit saat pertama dinyalakan, karena model perlu dimuat.
2. Garis kuning di tayangan menunjukkan area lajur gerbang.
3. Setiap temuan berstatus **Pending**. Buka fotonya, lalu klik **Confirm** (benar
   tanpa helm) atau **Reject** (program keliru). Temuan asli program tidak diubah.
4. Tabel bisa disaring dan diekspor ke Excel.

Satu kamera helm berjalan dalam satu waktu. Pemantauan helm dan kecepatan bisa
berjalan bersamaan.

### 3.7 Lama penyimpanan

**Settings**:

| Pengaturan | Bawaan | Keterangan |
|---|---|---|
| Snapshot retention | 30 hari | Foto bukti kecepatan dan helm. Foto memuat wajah, jadi jangan disimpan terlalu lama |
| Speed record retention | 365 hari | Catatan tanpa foto |

---

## 4. Struktur proyek

```
backend/         Server dan API (FastAPI, SQLite)
  app/api/         Alamat API: kamera, kalibrasi, catatan, helm, pengaturan, masuk
  app/services/    Pekerja pemantauan, bukti foto, kalibrasi, retensi
  app/db/          Tabel basis data
  alembic/         Perubahan struktur basis data
vision/          Pengolahan gambar (tanpa ketergantungan web)
  detection/       Pengenal kendaraan
  tracking/        Pelacak kendaraan
  calibration/     Kalibrasi: gambar ke meter
  speed/           Perhitungan kecepatan dari lintasan garis
  helmet/          Area lajur, pemasangan kepala-orang-motor, keputusan helm
  video/           Membaca kamera/berkas, anotasi, penyesuaian ukuran
frontend/        Dashboard web (HTML, CSS, JavaScript)
configs/         Kalibrasi contoh, area lajur gerbang, pengaturan pelacak
scripts/         Membuat akun, mengunduh model, retensi, cadangan, impor kalibrasi, DISKA
docs/            Panduan deploy server (DEPLOY.md) dan panduan DISKA
tests/           Pengujian otomatis
Dockerfile, docker-compose*.yml   Menjalankan di server (docs/DEPLOY.md)
```

---

## 5. Masalah umum

| Gejala | Penyebab dan solusi |
|---|---|
| Kamera RTSP tidak menyala / tayangan kosong | Isi variabel di `.env` berupa alamat lengkap, bukan token saja; atau nama *Credential ref* tidak sama dengan nama variabel. Perbaiki, lalu `docker compose up -d` |
| `Environment variable '...' is not set` | Variabel belum ada di `.env`, atau container belum dibuat ulang (`docker compose up -d`) |
| Kamera berhenti setelah beberapa detik | Sumbernya berkas video yang pendek; berkas video berhenti saat habis |
| Start ditolak: *calibration_required* | Kamera kecepatan belum dikalibrasi (3.3) |
| Start helm ditolak karena ukuran gambar | Kamera helm harus stream 4K (3840×2160) |
| *smaller than* / *different aspect ratio* | Sumber video lebih kecil atau berbeda rasio dari gambar kalibrasi; kalibrasi ulang di sumber ini |
| *Zone distance* jauh dari ukuran di jalan | Lebar dan panjang tertukar saat kalibrasi |
| Tayangan helm patah-patah | Normal tanpa kartu grafis (±2–4 gambar/detik); pakai server GPU |
| Kamera RTSP `Stream timeout` | Server tidak menjangkau jaringan kamera (Protect); pastikan server di jaringan yang diizinkan, atau pakai DISKA Batch |

---

## 6. Hak cipta dan lisensi

Hak Cipta © 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak
dilindungi — lihat `LICENSE`.

Program ini memakai komponen pihak ketiga yang tetap di bawah lisensinya masing-masing,
termasuk Ultralytics YOLO (AGPL-3.0); lihat `THIRD_PARTY_NOTICES.md`. Model helm
(`helm-v1`, `helm-v2`) juga ciptaan yang dilindungi dan hanya boleh dipakai dengan izin tertulis
pencipta.
