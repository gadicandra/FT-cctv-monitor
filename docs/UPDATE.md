# Memperbarui Server ke Versi 24/7, Peran Akun, dan HTTPS

Untuk server yang **sudah menjalankan NETRA sampai langkah 4 `DEPLOY.md`** (image
dikirim dari laptop, `.env` terisi, `docker compose up -d`, akun dibuat). Setelah
pembaruan ini:

- Kamera DTNTF menyala 24/7, dinyalakan ulang otomatis, dan dasbor menampilkan
  banner merah bila gagal terus.
- Dua peran akun: `masaiti` = **developer** (semua menu), `sheftugm` = **viewer**
  (hanya Speed Records: filter, unduh Excel dan ZIP).
- Dasbor dibuka dari Wi-Fi/LAN UGM di **`https://<ip-server>`** tanpa port dan
  tanpa SSH, seperti Protect.

Data lama (kamera, kalibrasi, catatan, foto) tetap ada; basis data diperbarui
otomatis saat container menyala.

---

## 1. Siapkan image di laptop

```bash
cd /media/adi/CodingSpace/IT_Things/smart-cctv-monitor
git pull
docker build -t netra:cpu .
docker pull caddy:2.11.7-alpine          # lewati jika sudah ada
```

**Jika `docker build` sangat lambat atau gagal di langkah `apt-get`** (koneksi
lambat), perbarui kodenya saja di atas image `netra:cpu` yang sudah ada; tidak ada
yang diunduh:

```bash
cat > /tmp/Dockerfile.update <<'EOF'
FROM netra:cpu
USER root
RUN find /app -mindepth 1 -maxdepth 1 ! -name netra.egg-info ! -name outputs \
      ! -name models ! -name datasets -exec rm -rf {} +
COPY --chown=netra:netra . /app/
USER netra
EOF
docker build -f /tmp/Dockerfile.update -t netra:cpu .
```

## 2. Kirim ke server (dari laptop)

```bash
docker save netra:cpu caddy:2.11.7-alpine | gzip | ssh <user>@<ip-server> 'gunzip | docker load'
ssh <user>@<ip-server> 'mkdir -p ~/netra/deploy'
scp docker-compose.yml env.example <user>@<ip-server>:~/netra/
scp deploy/Caddyfile <user>@<ip-server>:~/netra/deploy/
```

`caddy` ikut dikirim karena server tidak bisa mengunduh dari Docker Hub.

## 3. Cek port 80 dan 443 kosong (di server)

```bash
ss -ltn | grep -E ':(80|443) ' || echo "port 80/443 kosong"
```

Jika ada yang memakai, hentikan dulu program itu atau tanyakan ke pengelola
server. Container lain yang memakai port lain (mis. `8080`) tidak bentrok, tetapi
**jangan biarkan dua NETRA berjalan bersamaan**: keduanya akan berebut kamera.

## 4. Cari id kamera DTNTF (di server)

```bash
cd ~/netra
docker compose exec speed python -c "from backend.app.db.database import SessionLocal; from backend.app.db.models import Camera; [print(c.id, c.name, c.status) for c in SessionLocal().query(Camera).filter(Camera.is_deleted == False, Camera.helmet_portal.is_(None))]"
```

Catat id kamera DTNTF. Statusnya harus `calibrated`. Jika DTNTF belum ada,
tambahkan dulu lewat dasbor (**Cameras → Add camera**, lalu **Calibrate**) atau
pindahkan basis data dari laptop (bagian "Data lama dari laptop" di `DEPLOY.md`).

## 5. Tambahkan pengaturan baru ke `.env` (di server)

```bash
nano .env
```

Ubah `COMPOSE_PROFILES` dan tambahkan tiga baris lain:

```
COMPOSE_PROFILES=speed,https
NETRA_HOST=<ip-server>
ALWAYS_ON_CAMERA_ID=<id DTNTF dari langkah 4>
ALWAYS_ON_MAX_RETRIES=10
```

Baris lama (token kamera, DISKA) biarkan seperti semula.

## 6. Jalankan versi baru

```bash
docker compose up -d
docker compose ps                         # speed: healthy, https: Up
docker compose logs speed | grep -iE "Running upgrade|Watchdog"
```

Log harus memuat `add users.role` (pembaruan basis data) dan
`Watchdog: keeping camera ... running 24/7`.

## 7. Atur peran akun

Setelah pembaruan, **semua akun lama menjadi developer**. Atur sesuai peran:

```bash
docker compose exec speed python scripts/set_role.py --list
docker compose exec speed python scripts/create_admin.py --username masaiti --role developer
docker compose exec speed python scripts/set_role.py --username sheftugm --role viewer
docker compose exec speed python scripts/set_role.py --list
```

- Jika `sheftugm` belum ada, buat dengan
  `docker compose exec speed python scripts/create_admin.py --username sheftugm --role viewer`.
- Jika `masaiti` sudah ada: `... set_role.py --username masaiti --role developer`.
- Akun lain yang tidak dipakai lagi sebaiknya dijadikan viewer.
- Mengubah peran langsung mengeluarkan akun itu dari sesi yang sedang terbuka.

## 8. Buka dasbor dari Wi-Fi UGM

Di browser laptop atau HP yang tersambung ke Wi-Fi/LAN UGM:

**`https://<ip-server>`**

1. Muncul peringatan sertifikat (sekali per perangkat, sama seperti Protect):
   pilih **Advanced → Proceed**.
2. Login sebagai `masaiti`: semua menu tampil.
3. Login sebagai `sheftugm`: hanya **Speed Records**, tanpa tombol hapus.

Cek cepat dari server sendiri:

```bash
curl -sk https://127.0.0.1/api/health; echo         # {"status":"ok","edition":"speed"}
curl -s -o /dev/null -w "%{http_code}\n" http://127.0.0.1/   # 308 (dialihkan ke https)
```

## 9. Cara kerja 24/7

| Kejadian | Yang terjadi |
|---|---|
| Server/Docker menyala ulang | Kamera DTNTF dinyalakan otomatis |
| Stream putus atau gagal dibuka | Dinyalakan ulang: jeda 30 detik, 1, 2, 4 … menit |
| Gagal `ALWAYS_ON_MAX_RETRIES` kali berturut-turut | **Banner merah di semua halaman** (penyebab dan waktu), lalu tetap dicoba tiap 10 menit |
| Kamera berjalan normal ≥ 2 menit | Hitungan gagal kembali 0, banner hilang |
| Developer menekan **Stop** | Tidak dinyalakan ulang sampai **Start** ditekan |
| DISKA Batch berjalan | Ditunggu; kamera menyala lagi setelah batch selesai |

Melihat riwayatnya: `docker compose logs speed | grep Watchdog`.

---

## Masalah umum

| Gejala | Penyebab dan solusi |
|---|---|
| `https://<ip-server>` tidak terbuka dari Wi-Fi, tetapi `curl` di server berhasil | Akses Wi-Fi UGM ke port 80/443 server diblokir jaringan kampus: minta DSTI membukanya |
| `https` gagal menyala: `port is already allocated` | Port 80/443 dipakai program lain (langkah 3) |
| Browser: `ERR_SSL_PROTOCOL_ERROR` | `NETRA_HOST` di `.env` tidak sama dengan alamat yang diketik; perbaiki lalu `docker compose up -d` |
| Tidak ada log `Watchdog: keeping camera` | `ALWAYS_ON_CAMERA_ID` kosong atau bukan angka; isi lalu `docker compose up -d` |
| Banner: `Camera not found` | Id di `ALWAYS_ON_CAMERA_ID` salah atau kamera sudah dihapus (langkah 4) |
| Banner: `No active calibration` | Kamera belum dikalibrasi; kalibrasi lewat **Calibrate** |
| Banner: `Stream timeout` / `Could not open RTSP` | Kamera/Protect tidak terjangkau atau token salah; sistem tetap mencoba tiap 10 menit |
| Login berhasil tetapi muncul `Developer role required` | Akun itu viewer; ubah dengan `set_role.py` bila memang harus developer |
| Kembali ke versi sebelumnya | Ubah `COMPOSE_PROFILES=speed`, hapus `ALWAYS_ON_CAMERA_ID`, lalu `docker compose up -d` (data tetap) |
