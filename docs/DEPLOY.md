# Deploy NETRA di Server

Server Ubuntu 22.04/24.04 dengan akses SSH dan `sudo`. Versi lengkap (cek kesiapan server,
jaringan Wi-Fi/LAN kampus, izin Cloudflare, pemantauan resource):
[`tutorial_server.md`](tutorial_server.md). Cek server sebelum memasang:
`CAMERA=<ip-protect>:7441 bash scripts/cek_server.sh` (hanya membaca, tanpa `sudo`).

Pilih **satu** mode:

| Mode | Server | Menu |
|---|---|---|
| **Kecepatan** (`speed`) | CPU ≥ 4 thread, RAM ≥ 4 GB | Kecepatan langsung, DISKA Batch, Upload DISKA |
| **Full** (`full`) | CPU ≥ 8 thread, RAM ≥ 16 GB, atau GPU NVIDIA | Semua menu, termasuk Helm |

---

## Langkah bersama (kedua mode)

**1. Pasang Docker**

```bash
sudo apt update && sudo apt install -y ca-certificates curl git
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc
sudo tee /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF
sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker $USER
```

Logout lalu login SSH lagi.

**2. Ambil kode** (repositori privat: tambahkan SSH key server sebagai *Deploy key*
hanya-baca di GitHub → Settings → Deploy keys)

```bash
git clone git@github.com:gadicandra/FT-cctv-monitor.git ~/netra
cd ~/netra
```

**3. Kirim model dari laptop** (dijalankan di laptop)

```bash
scp models/yolo11n.pt <user>@<server>:~/netra/models/
```

**4. Isi `.env`**

```bash
cp env.example .env && chmod 600 .env && nano .env
```

- Token kamera RTSP: token saja (bagian antara `7441/` dan `?`), bukan URL lengkap.
- DISKA: hapus `#` di baris `DISKA_*` lalu isi (app password khusus server).
- `COMPOSE_PROFILES`: isi sesuai mode di bawah.

---

## Mode Kecepatan

```bash
# .env
COMPOSE_PROFILES=speed
```

```bash
docker compose up -d --build
docker compose exec speed python scripts/create_admin.py --username admin
```

Model yang dibutuhkan: `models/yolo11n.pt` saja.

---

## Mode Full

Kirim juga model helm dari laptop:

```bash
scp models/helm-v1.pt models/helm-v2.pt <user>@<server>:~/netra/models/
```

```bash
# .env
COMPOSE_PROFILES=full
HELMET_MODEL=helm-v2.pt        # kosongkan untuk helm-v1.pt
```

**CPU:**

```bash
docker compose up -d --build
docker compose exec full python scripts/create_admin.py --username admin
```

**GPU NVIDIA** (pasang dulu driver dan
[NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html)):

```bash
TORCH_INDEX=https://download.pytorch.org/whl/cu130 NETRA_IMAGE_TAG=gpu \
  docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
docker compose exec full python scripts/create_admin.py --username admin
```

---

## Membuka dasbor

NETRA hanya mendengarkan di `127.0.0.1:8000` server. Pilih salah satu:

- **Dari laptop lewat SSH** (tanpa membuka ke internet):
  `ssh -L 8000:127.0.0.1:8000 <user>@<server>`, lalu buka <http://127.0.0.1:8000>.
- **Domain kampus** (minta subdomain dan port 80/443 ke DSTI), pasang Caddy:

  ```bash
  sudo apt install -y caddy
  echo 'netra.ft.ugm.ac.id {
      reverse_proxy 127.0.0.1:8000
  }' | sudo tee /etc/caddy/Caddyfile
  sudo systemctl reload caddy
  ```

- **Cloudflare Tunnel** (tanpa IP publik): lihat [Tambahan](#tambahan-cloudflare-tunnel).

Catatan keamanan: jangan ubah port di `docker-compose.yml` menjadi `0.0.0.0` (port
Docker melewati firewall `ufw`); jaringan kamera jangan dibuka ke internet. Semua
halaman wajib login, login dikunci setelah 5 kali gagal per 5 menit, dan token kamera
serta app password DISKA tidak pernah masuk basis data, log, atau browser.

---

## Perintah sehari-hari

| Tugas | Perintah (di `~/netra`) |
|---|---|
| Status | `docker compose ps` |
| Log | `docker compose logs -f --tail 100` |
| Perbarui | `git pull && docker compose up -d --build` |
| Ganti mode | `docker compose down`, ubah `COMPOSE_PROFILES`, `docker compose up -d --build` |
| Matikan | `docker compose down` (data tetap di volume `netra-data`) |

Cadangan dan retensi harian (`crontab -e`; ganti `speed` dengan `full` sesuai mode):

```
0 2 * * * cd ~/netra && docker compose exec -T speed python scripts/backup_database.py
0 3 * * * cd ~/netra && docker compose exec -T speed python scripts/run_retention_cleanup.py
```

---

## Tambahan: Cloudflare Tunnel

Untuk server tanpa IP publik (misalnya di belakang NAT kampus). Tunnel hanya
membuat koneksi keluar, jadi tidak ada port yang dibuka. Butuh domain yang
dikelola di Cloudflare. Beri tahu DSTI dulu: lalu lintas dasbor (termasuk foto
pelanggar) akan melewati Cloudflare.

**1. Pastikan jaringan mengizinkan** (keluar port 7844, TCP atau UDP):

```bash
getent ahostsv4 region1.v2.argotunnel.com | head -1      # harus ada alamat 198.41.x.x
nc -vz -w 3 198.41.192.167 7844                           # harus "succeeded"
```

Jika gagal, minta DSTI membuka keluar TCP/UDP 7844 ke `*.v2.argotunnel.com`.

**2. Buat tunnel** di <https://one.dash.cloudflare.com> → **Networks → Tunnels →
Create a tunnel → Cloudflared**, beri nama `netra`, lalu salin **token** (teks
setelah `--token`).

**3. Jalankan di server**:

```bash
docker run -d --name netra-tunnel --restart unless-stopped --network host \
  cloudflare/cloudflared:latest tunnel --no-autoupdate run --token <TOKEN>
docker logs netra-tunnel | tail          # cari "Registered tunnel connection"
```

**4. Public hostname**: di halaman tunnel, tambahkan hostname (misalnya
`netra.<domain-anda>`), service **HTTP**, URL `127.0.0.1:8000`.

**5. Wajib kunci dengan login email**: **Access → Applications → Add an
application → Self-hosted**, domain `netra.<domain-anda>`, policy **Allow** →
**Emails ending in** `@ugm.ac.id` (atau daftar email tim).

Mematikan tunnel: `docker rm -f netra-tunnel`.
