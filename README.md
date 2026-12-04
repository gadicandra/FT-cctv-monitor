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
2. [Kebutuhan sistem](#2-kebutuhan-sistem)
3. [Instalasi](#3-instalasi)
4. [Konfigurasi](#4-konfigurasi)
5. [Menjalankan program](#5-menjalankan-program)
6. [Panduan penggunaan](#6-panduan-penggunaan)
7. [Pemeliharaan](#7-pemeliharaan)
8. [Menjalankan di server](#8-menjalankan-di-server)
9. [Struktur proyek](#9-struktur-proyek)
10. [Masalah umum](#10-masalah-umum)
11. [Hak cipta dan lisensi](#11-hak-cipta-dan-lisensi)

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

## 2. Kebutuhan sistem

| Komponen | Minimum | Disarankan |
|---|---|---|
| Sistem operasi | Linux (diuji di Ubuntu) | Ubuntu 22.04 / 24.04 |
| Python | 3.11 atau 3.12 (bukan 3.13) | 3.12 |
| Prosesor | 8 inti | 8 inti atau lebih |
| Memori (RAM) | 16 GB | 32 GB bila kecepatan dan helm berjalan bersamaan |
| Kartu grafis | Tidak wajib untuk kecepatan | NVIDIA, minimal 8 GB VRAM, untuk helm secara langsung |
| Perangkat lain | `ffmpeg` / `ffprobe` | — |
| Kamera | CCTV yang bisa diakses lewat RTSP, atau berkas rekaman video | — |

Gambaran kecepatan proses pada prosesor 8 inti tanpa kartu grafis:

| Pemantauan | Kecepatan | Memori |
|---|---|---|
| Kecepatan (kamera 720p) | ±10–30 gambar/detik, cukup untuk tayangan langsung | ±1 GB |
| Helm (kamera 4K) | ±2–4 gambar/detik, terlalu lambat untuk tayangan langsung | ±1,2 GB |

Untuk pemeriksaan helm secara langsung, gunakan komputer dengan kartu grafis.

---

## 3. Instalasi

### 3.1 Ambil kode program

```bash
git clone https://github.com/ZaiskyDNA/NETRA_smart-cctv-monitor.git
cd NETRA_smart-cctv-monitor
sudo apt install ffmpeg
```

### 3.2 Buat lingkungan Python

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3.3 Pasang PyTorch sesuai perangkat

PyTorch dipasang lebih dulu dan terpisah, karena versi untuk prosesor (CPU) dan untuk
kartu grafis (CUDA) berasal dari sumber unduhan yang berbeda.

**Tanpa kartu grafis NVIDIA:**

```bash
pip install torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cpu
```

**Dengan kartu grafis NVIDIA:**

```bash
pip install torch==2.14.0 torchvision==0.29.0 --index-url https://download.pytorch.org/whl/cu130
```

Periksa hasilnya: akhiran `+cpu` berarti versi prosesor, `+cu130` versi kartu grafis.

```bash
python -c "import torch; print(torch.__version__)"
```

Pilihan versi terbaru ada di <https://pytorch.org/get-started/locally/>.

### 3.4 Pasang paket lainnya

```bash
pip install -e .
```

### 3.5 Siapkan model kecerdasan buatan

Model tidak disimpan di repositori. Unduh keduanya ke folder `models/`:

```bash
# Model kecepatan (mobil dan sepeda motor)
python scripts/download_model.py

# Model helm (repositori privat; butuh akses dari pencipta)
pip install -U huggingface_hub
hf auth login
hf download Adicandra/helm-v1 helm-v1.pt --local-dir models
```

| Berkas | Untuk | Sumber |
|---|---|---|
| `models/yolo11n.pt` | Kecepatan | Ultralytics YOLO11n (bobot siap pakai) |
| `models/helm-v1.pt` | Helm | Model khusus, repositori privat Hugging Face `Adicandra/helm-v1` |

Model helm **tidak tersedia untuk umum**. Untuk memperoleh akses, hubungi pencipta;
setelah akses diberikan, unduh dengan perintah di atas memakai akun Hugging Face yang
diberi akses.

### 3.6 Siapkan basis data dan akun

```bash
cd backend && python -m alembic upgrade head && cd ..
python scripts/create_admin.py --username admin
```

Kata sandi diminta secara tersembunyi. Tidak ada akun bawaan dan tidak ada halaman
daftar: akun hanya bisa dibuat lewat perintah ini.

---

## 4. Konfigurasi

Semua rahasia dan pengaturan disimpan di berkas `.env` di folder utama proyek.

```bash
cp env.example .env
chmod 600 .env
```

Buka `.env`, lalu isi **kunci kamera**: satu variabel per kamera RTSP.

```bash
ROAD_CAMERA_TOKEN=xxxxxxxxxxxxxxxx
```

- **Nama variabel** dipakai di kolom *Credential ref* saat mendaftarkan kamera.
- **Isinya hanya token**, yaitu bagian alamat kamera di antara `7441/` dan `?`,
  bukan alamat `rtsps://` lengkap. Alamat lengkap di sini adalah penyebab paling
  umum kamera gagal menyala.
- `.env` tidak ikut tersimpan di git. Jangan pernah menyebarkan isinya.
- Setelah mengubah `.env`, **jalankan ulang server**.

Pengaturan opsional lainnya (lokasi basis data, lokasi foto bukti, lokasi cadangan,
akses lintas alamat) beserta nilai bawaannya tercantum di `env.example`.

---

## 5. Menjalankan program

```bash
source .venv/bin/activate
uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Buka <http://127.0.0.1:8000> di peramban, lalu masuk dengan akun dari langkah 3.6.

---

## 6. Panduan penggunaan

### 6.1 Menu

| Menu | Kegunaan |
|---|---|
| **Cameras** | Daftar kamera, menambah kamera, memulai pemantauan |
| **Live View** | Tayangan langsung kamera kecepatan beserta angka kecepatannya |
| **Speed Records** | Catatan kecepatan dan pelanggar kecepatan |
| **Helmet Violations** | Tayangan langsung kamera gerbang dan daftar pelanggaran helm |
| **Settings** | Lama penyimpanan data |

### 6.2 Mendaftarkan kamera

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

### 6.3 Kalibrasi kamera kecepatan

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
python scripts/import_calibration.py configs/cameras/<kamera>.json --name "<Nama Kamera>"
```

### 6.4 Memantau kecepatan

1. **Cameras → Start monitoring** pada kamera kecepatan.
2. Buka **Live View**: kotak tiap kendaraan, garis masuk (biru), garis keluar
   (merah), dan angka kecepatan setelah kendaraan melewati kedua garis.
3. Kolom *Recent detections* tetap diperbarui walaupun tayangan video tersendat.
4. Berhenti: **Cameras → Stop**.

### 6.5 Catatan kecepatan

**Speed Records**: saring menurut kamera, jenis kendaraan, waktu, dan rentang
kecepatan; centang **Overspeed only** untuk melihat pelanggar saja.

- **Export Excel**: tabel sesuai saringan.
- **Download snapshots (ZIP)**: foto bukti pelanggar sesuai saringan.
- **Delete**: menghapus catatan sesuai saringan, setelah konfirmasi.

### 6.6 Memantau helm

1. **Helmet Violations**, lalu **Start** pada gerbang yang diinginkan. Tunggu sekitar
   satu menit saat pertama dinyalakan, karena model perlu dimuat.
2. Garis kuning di tayangan menunjukkan area lajur gerbang.
3. Setiap temuan berstatus **Pending**. Buka fotonya, lalu klik **Confirm** (benar
   tanpa helm) atau **Reject** (program keliru). Temuan asli program tidak diubah.
4. Tabel bisa disaring dan diekspor ke Excel.

Satu kamera helm berjalan dalam satu waktu. Pemantauan helm dan kecepatan bisa
berjalan bersamaan.

### 6.7 Lama penyimpanan

**Settings**:

| Pengaturan | Bawaan | Keterangan |
|---|---|---|
| Snapshot retention | 30 hari | Foto bukti kecepatan dan helm. Foto memuat wajah, jadi jangan disimpan terlalu lama |
| Speed record retention | 365 hari | Catatan tanpa foto |

---

## 7. Pemeliharaan

Kedua tugas ini tidak berjalan sendiri; jadwalkan dengan `crontab -e`.

```cron
# Hapus data yang melewati masa simpan, setiap hari pukul 03.00
0 3 * * * cd /path/ke/NETRA_smart-cctv-monitor && .venv/bin/python scripts/run_retention_cleanup.py

# Cadangkan basis data, setiap hari pukul 02.00 (menyimpan 30 hari terakhir)
0 2 * * * cd /path/ke/NETRA_smart-cctv-monitor && .venv/bin/python scripts/backup_database.py
```

Basis data berjalan dalam mode WAL, jadi cadangkan dengan skrip di atas, bukan dengan
menyalin berkasnya.

---

## 8. Menjalankan di server

### 8.1 Dengan Docker

Dua mode dalam satu image; pilih satu per server lewat `COMPOSE_PROFILES` di `.env`:

| Mode | Server | Menu | Model |
|---|---|---|---|
| `speed` | CPU ≥ 4 thread, RAM ≥ 4 GB | Kecepatan, DISKA Batch, Upload DISKA | `yolo11n.pt` |
| `full` | CPU ≥ 8 thread, RAM ≥ 16 GB, atau GPU NVIDIA | Semua, termasuk Helm | `yolo11n.pt`, `helm-v1.pt`/`helm-v2.pt` |

```bash
cp env.example .env && chmod 600 .env     # isi token, DISKA, COMPOSE_PROFILES
docker compose up -d --build
docker compose exec speed python scripts/create_admin.py --username admin   # atau "full"
```

Langkah lengkap per mode (Docker, model, GPU, akses dasbor, Cloudflare Tunnel):
[`docs/DEPLOY.md`](docs/DEPLOY.md).

### 8.2 Keamanan server

- **HTTPS.** Program berbicara HTTP biasa. Pasang *reverse proxy* yang menangani HTTPS
  di depannya, misalnya [Caddy](https://caddyserver.com/):

  ```caddyfile
  # Dengan nama domain
  cctv.contoh.ac.id {
      reverse_proxy 127.0.0.1:8000
  }

  # Hanya alamat IP internal
  192.168.1.20:443 {
      tls internal
      reverse_proxy 127.0.0.1:8000
  }
  ```

- **Ikat ke `127.0.0.1`**, bukan `0.0.0.0`, supaya hanya proxy yang bisa menjangkau
  program secara langsung.
- **Jalankan sebagai layanan** (Docker dengan `restart: unless-stopped` sudah
  melakukannya, atau systemd tanpa Docker), supaya program menyala lagi setelah
  komputer dinyalakan ulang.
- **Jaringan kamera** sebaiknya tidak bisa dijangkau dari internet; hanya server ini
  yang perlu mengaksesnya.
- **Keamanan bawaan:** semua halaman dan API wajib masuk, kecuali halaman masuk; masuk
  dibatasi 5 kali gagal per 5 menit per pengguna; kata sandi disimpan dengan Argon2id;
  token kamera tidak pernah disimpan di basis data dan tidak pernah tercatat di log.

---

## 9. Struktur proyek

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
docs/            Panduan deploy server dan panduan DISKA
tests/           Pengujian otomatis
Dockerfile, docker-compose*.yml   Menjalankan di server (docs/DEPLOY.md)
```

Menjalankan pengujian:

```bash
python -m pytest -q tests
```

Beberapa pengujian membutuhkan rekaman video contoh di `datasets/videos/`. Rekaman
tidak disimpan di repositori; bila tidak ada, pengujian tersebut dilewati.

---

## 10. Masalah umum

| Gejala | Penyebab dan solusi |
|---|---|
| Kamera RTSP tidak menyala / tayangan kosong | Isi variabel di `.env` berupa alamat lengkap, bukan token saja; atau nama *Credential ref* tidak sama dengan nama variabel. Perbaiki, lalu jalankan ulang server |
| `Environment variable '...' is not set` | Variabel belum ada di `.env`, atau server belum dijalankan ulang |
| Kamera berhenti setelah beberapa detik | Sumbernya berkas video yang pendek; berkas video berhenti saat habis |
| Start ditolak: *calibration_required* | Kamera kecepatan belum dikalibrasi (6.3) |
| Start helm ditolak karena ukuran gambar | Kamera helm harus stream 4K (3840×2160) |
| *smaller than* / *different aspect ratio* | Sumber video lebih kecil atau berbeda rasio dari gambar kalibrasi; kalibrasi ulang di sumber ini |
| *Zone distance* jauh dari ukuran di jalan | Lebar dan panjang tertukar saat kalibrasi |
| Tayangan helm patah-patah | Normal tanpa kartu grafis (±2–4 gambar/detik) |
| `alembic upgrade head` gagal | Jalankan dari dalam folder `backend/` |

---

## 11. Hak cipta dan lisensi

Hak Cipta © 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak
dilindungi — lihat `LICENSE`.

Program ini memakai komponen pihak ketiga yang tetap di bawah lisensinya masing-masing,
termasuk Ultralytics YOLO (AGPL-3.0); lihat `THIRD_PARTY_NOTICES.md`. Model helm
`helm-v1` juga ciptaan yang dilindungi dan hanya boleh dipakai dengan izin tertulis
pencipta.
