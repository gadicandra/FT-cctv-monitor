# Deploy NETRA di Server

Server: VM Ubuntu 26.04, 4 vCPU (tanpa AVX2), RAM 3,3 GB, tanpa GPU, LAN kampus.
Akun SSH tanpa `sudo`, tetapi sudah anggota grup `docker` (Docker dan Compose
terpasang). Server menjangkau kamera Protect, DISKA, PyTorch, dan Hugging Face,
tetapi **GitHub, PyPI, dan Docker Hub diblokir** sehingga image dibangun di laptop.

Mode yang dipakai: **Kecepatan** (`speed`). Mode Full (helm) butuh RAM ≥ 16 GB atau GPU.

---

## 1. Build image di laptop dan kirim ke server

```bash
cd /media/adi/CodingSpace/IT_Things/smart-cctv-monitor
git pull
docker build -t netra:cpu .
docker save netra:cpu | gzip | ssh <user>@<server> 'gunzip | docker load'
```

## 2. Kirim berkas pendukung

```bash
ssh <user>@<server> 'mkdir -p ~/netra/models'
scp docker-compose.yml env.example <user>@<server>:~/netra/
scp models/yolo11n.pt <user>@<server>:~/netra/models/
```

## 3. Isi `.env` (di server)

```bash
cd ~/netra
cp env.example .env && chmod 600 .env && nano .env
```

```
COMPOSE_PROFILES=speed
DTNTF_RTSP_TOKEN=<token saja, bagian antara 7441/ dan ?>
DISKA_BASE_URL=https://diska.ugm.ac.id/remote.php/dav/files/<USERNAME>
DISKA_USER=<USERNAME>
DISKA_APP_PASSWORD=<app password khusus server>
DISKA_INPUT_DIR="<folder video>"
DISKA_OUTPUT_DIR="<folder hasil>"
```

## 4. Jalankan (di server)

Pastikan tidak ada NETRA lain yang berjalan di server yang sama (`docker ps`); dua
NETRA akan berebut kamera dan CPU.

```bash
docker compose up -d                 # tanpa --build: memakai image dari langkah 1
docker compose ps                    # STATUS: healthy
docker compose exec speed python scripts/create_admin.py --username admin
```

Data lama dari laptop (kamera, kalibrasi, akun, catatan), opsional:

```bash
# laptop
python scripts/backup_database.py
scp ~/.smart-cctv-monitor/db-backups/<berkas-terbaru>.db <user>@<server>:~/netra/smart_cctv.db
# server
docker compose stop speed && docker compose cp smart_cctv.db speed:/data/smart_cctv.db
docker compose start speed && rm smart_cctv.db
```

## 5. Buka dasbor

Dasbor hanya mendengarkan di `127.0.0.1:8000` server. Dari laptop di jaringan
kampus (atau lewat VPN UGM):

```bash
ssh -L 8000:127.0.0.1:8000 <user>@<server>
```

Lalu buka <http://127.0.0.1:8000>.

Di VM ini, pemantauan langsung mungkin tidak mengikuti fps kamera. Jika di Live View
*Processing FPS* jauh di bawah *Video FPS*, gunakan **DISKA Batch** (setiap frame
tetap dibaca, hanya lebih lambat dari waktu nyata).

---

## Memperbarui

```bash
# laptop
git pull && docker build -t netra:cpu .
docker save netra:cpu | gzip | ssh <user>@<server> 'gunzip | docker load'
scp docker-compose.yml <user>@<server>:~/netra/
# server
cd ~/netra && docker compose up -d
```

## Perintah sehari-hari (di server, `~/netra`)

| Tugas | Perintah |
|---|---|
| Status | `docker compose ps` |
| Log | `docker compose logs -f --tail 100` |
| Beban CPU/RAM | `docker stats --no-stream` |
| Mulai ulang | `docker compose restart` |
| Matikan | `docker compose down` (data tetap di volume `netra-data`) |

Cadangan dan retensi harian (`crontab -e`):

```
0 2 * * * cd ~/netra && docker compose exec -T speed python scripts/backup_database.py
0 3 * * * cd ~/netra && docker compose exec -T speed python scripts/run_retention_cleanup.py
```

---

## Permintaan ke DSTI

1. **Tipe CPU VM diubah ke `host`** (mengaktifkan AVX2; pengaruh terbesar ke kecepatan).
2. **RAM dinaikkan** ke minimal 4 GB, idealnya 8 GB.
3. **Akses keluar dibuka** ke `github.com`, `pypi.org`, `files.pythonhosted.org`,
   `registry-1.docker.io`, `auth.docker.io`, `production.cloudflare.docker.com`
   (atau alamat proxy yang harus dipakai). Setelah dibuka, build bisa langsung di
   server: `git clone` lalu `docker compose up -d --build`.
4. **Akses dasbor dari luar kampus**: VPN UGM, atau subdomain dengan HTTPS
   (Cloudflare Tunnel tidak bisa: port 7844 diblokir).

Catatan keamanan: jangan ubah port di `docker-compose.yml` menjadi `0.0.0.0`; port
Docker melewati firewall. Semua halaman wajib login, dan token kamera serta app
password DISKA tidak pernah masuk basis data, log, atau browser.
