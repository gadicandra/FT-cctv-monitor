# Tutorial Menjalankan NETRA di Server (via SSH)

Panduan dari saat akses SSH diterima sampai dasbor NETRA bisa dibuka dari
internet dengan aman. Asumsi server: **Ubuntu Server 22.04/24.04** (64-bit).
Perintah dijalankan di terminal laptop Anda (bagian 1) lalu di server lewat SSH
(bagian 2 dst.).

> Versi ringkas: [`DEPLOY.md`](DEPLOY.md). Dokumen ini versi lengkap, termasuk
> pengecekan server (`scripts/cek_server.sh`), jaringan kampus, dan pemantauan resource.

| Edisi | Untuk server | Isi |
|---|---|---|
| `speed` | Biasa (CPU 4 inti, RAM ≥ 4 GB) | Kecepatan langsung, DISKA Batch, Upload DISKA |
| `full` | Kuat (CPU ≥ 8 inti, RAM ≥ 16 GB, atau GPU NVIDIA) | Semua menu, termasuk pemeriksaan helm |

Pilih satu edisi per server. Edisi bisa diganti kapan saja tanpa kehilangan data
(bagian 9).

---

## Daftar isi

1. [Data yang perlu diminta ke pengelola server](#1-data-yang-perlu-diminta-ke-pengelola-server) (termasuk [jaringan server](#11-jaringan-server-hindari-wi-fi-dengan-sso-pribadi))
2. [Masuk lewat SSH dan amankan](#2-masuk-lewat-ssh-dan-amankan) (termasuk [periksa server](#24-periksa-kemampuan-dan-jaringan-server) dan [pantau resource](#25-memantau-pemakaian-resource-setelah-berjalan))
3. [Pasang Docker](#3-pasang-docker)
4. [Ambil kode program](#4-ambil-kode-program)
5. [Kirim model ke server](#5-kirim-model-ke-server)
6. [Isi pengaturan `.env`](#6-isi-pengaturan-env)
7. [Jalankan NETRA](#7-jalankan-netra)
8. [Akses dari internet](#8-akses-dari-internet)
9. [Pemeliharaan](#9-pemeliharaan)
10. [Masalah umum](#10-masalah-umum)

---

## 1. Data yang perlu diminta ke pengelola server

| Data | Contoh | Untuk |
|---|---|---|
| Alamat server (IP atau nama) | `10.1.2.3` / `netra.ft.ugm.ac.id` | SSH |
| Port SSH | `22` | SSH |
| Username | `netra` | SSH |
| Kata sandi **atau** izin memasang SSH key | | Login |
| Hak `sudo` | | Memasang Docker |
| Apakah server **bisa menjangkau jaringan kamera** (`<ip-protect>:7441`) | | Kamera RTSP langsung |
| Apakah server **bisa keluar ke internet** (HTTPS) | | Mengunduh paket, DISKA, Cloudflare Tunnel |
| Apakah server **dapat IP publik / port 443 dibuka** | | Pilihan akses internet (bagian 8) |
| Apakah server memakai **GPU NVIDIA** | | Edisi `full` dengan GPU |
| Apakah server butuh **VPN kampus** untuk diakses | | SSH dari luar kampus |

Kamera RTSP hanya bisa dipakai jika server berada di jaringan yang sama dengan
kamera. Jika tidak, edisi apa pun tetap bisa memproses rekaman lewat **DISKA
Batch**.

### 1.1 Jaringan server: hindari Wi-Fi dengan SSO pribadi

Server yang tersambung ke Wi-Fi UGM dengan akun SSO pribadi cukup untuk uji
coba, **tidak untuk pemakaian sehari-hari**:

| Masalah | Akibat untuk NETRA |
|---|---|
| Akun terikat ke satu orang | Server putus saat kata sandi diganti, akun dikunci, atau pemiliknya lulus |
| Kata sandi SSO tersimpan di server | Kata sandi yang sama membuka email, SIMASTER, dan DISKA; jika server dibobol, semuanya ikut terbuka. Akun pribadi untuk perangkat bersama biasanya juga menyalahi aturan TI kampus |
| Login lewat halaman web (*captive portal*) | Server tanpa browser; sesi habis berkala sehingga server bisa putus dan tidak tersambung lagi sendiri |
| Jaringan Wi-Fi terpisah dari kamera | Kamera Protect (`<ip-protect>`) mungkin tidak terjangkau; hanya DISKA Batch yang berfungsi |
| Sesama perangkat Wi-Fi diisolasi | Laptop di Wi-Fi yang sama mungkin tetap tidak bisa SSH ke server |
| Wi-Fi kurang stabil | Stream RTSP lebih sering putus dan tersambung ulang |

**Urutan yang disarankan:**

1. **LAN kabel dari DSTI (paling disarankan).** Minta port LAN dengan IP tetap,
   akses ke kamera Protect `<ip-protect>:7441`, dan akses keluar HTTPS (DISKA,
   unduhan paket, Cloudflare). Akses dari luar lewat subdomain kampus atau VPN
   UGM (bagian 8.B/8.C).
2. **Jika terpaksa Wi-Fi: jaringan WPA2-Enterprise (802.1X), bukan yang memakai
   halaman login.** Jaringan 802.1X tersambung otomatis tanpa browser. Syaratnya:
   gunakan **akun layanan dari DSTI** (bukan akun pribadi), **wajib pasang
   sertifikat CA kampus** (tanpa itu, Wi-Fi palsu bernama sama bisa mencuri kata
   sandi), dan simpan konfigurasi dengan izin root saja. Contoh netplan; SSID,
   metode EAP, dan berkas CA ditanyakan ke DSTI:

   ```yaml
   # /etc/netplan/60-wifi.yaml   (sudo chmod 600 /etc/netplan/60-wifi.yaml)
   network:
     version: 2
     wifis:
       wlp2s0:                      # nama antarmuka Wi-Fi: lihat `ip link`
         dhcp4: true
         access-points:
           "<SSID dari DSTI>":
             auth:
               key-management: eap
               method: peap         # atau ttls, sesuai info DSTI
               phase2-auth: mschapv2
               identity: "<akun-layanan>@ugm.ac.id"
               password: "<kata sandi akun layanan>"
               ca-certificate: /etc/ssl/certs/<ca-ugm>.pem
   ```

   Terapkan dengan `sudo netplan try`: perubahan dibatalkan otomatis jika
   sambungan SSH Anda putus dan tidak dikonfirmasi dalam 120 detik.
3. **Hindari Wi-Fi berhalaman login web.** Mengotomatiskan login dengan skrip
   berarti menyimpan kata sandi SSO di server, dan skrip itu rusak setiap kali
   tampilan halaman login berubah.

**Jika server tetap di Wi-Fi** (tanpa IP publik atau terisolasi), gunakan
**Cloudflare Tunnel** (bagian 8.A) untuk akses dari luar: tunnel hanya membuat
koneksi keluar, jadi tetap berjalan di balik NAT dan isolasi Wi-Fi. Pastikan
dulu jaringan kampus mengizinkan koneksi keluar cloudflared (port 7844).

**Pertanyaan untuk DSTI:**

- Bisakah server diberi LAN kabel dengan IP tetap, di jaringan yang menjangkau
  kamera Protect?
- Jika harus Wi-Fi: SSID 802.1X mana, metode EAP apa, di mana sertifikat CA-nya,
  dan bisakah dibuatkan akun layanan untuk server?
- Untuk akses dari luar: bisakah dibuatkan subdomain dengan port 443 terbuka,
  atau akses VPN UGM?
- Jika memilih Cloudflare Tunnel: apakah koneksi keluar ke Cloudflare diizinkan?

---

## 2. Masuk lewat SSH dan amankan

### 2.1 Login pertama (dari laptop)

```bash
ssh netra@10.1.2.3            # ganti username dan alamat
# port selain 22:  ssh -p 2222 netra@10.1.2.3
```

Saat pertama kali muncul *Are you sure you want to continue connecting*, ketik
`yes`. Masukkan kata sandi dari pengelola.

### 2.2 Pakai SSH key, bukan kata sandi (dari laptop)

```bash
ssh-keygen -t ed25519 -C "netra-laptop"     # Enter saja untuk lokasi bawaan; beri passphrase
ssh-copy-id netra@10.1.2.3                   # sekali saja
ssh netra@10.1.2.3                           # sekarang tanpa kata sandi server
```

Opsional, agar cukup mengetik `ssh netra`: tambahkan di `~/.ssh/config` laptop

```
Host netra
    HostName 10.1.2.3
    User netra
    Port 22
```

### 2.3 Perbarui server dan pasang firewall (di server)

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y git ufw unattended-upgrades
sudo ufw allow OpenSSH
sudo ufw enable                                  # jawab y
```

Jangan menutup sesi SSH sebelum memastikan login baru masih bisa (buka terminal
kedua dan coba `ssh netra`). Jika server dikelola tim lain, tanyakan dulu sebelum
mengubah firewall; mereka mungkin punya aturan sendiri.

### 2.4 Periksa kemampuan dan jaringan server

Lakukan ini **sebelum** memasang apa pun, untuk memilih edisi dan mengetahui apa
yang perlu diminta ke DSTI.

**Cara cepat (satu perintah).** Skrip `scripts/cek_server.sh` hanya membaca, tidak
memasang apa pun dan tidak butuh `sudo`. Karena repositori belum di-clone, kirim
dari laptop lalu jalankan di server:

```bash
# di laptop
scp scripts/cek_server.sh netra@10.1.2.3:~
# di server
bash ~/cek_server.sh | tee ~/cek_server.txt
# kamera lain:  CAMERA=<ip-protect>:7441 bash ~/cek_server.sh
```

Hasilnya diberi tanda `[OK]`, `[CEK]` (perlu diperhatikan), atau `[GAGAL]`, beserta
**rekomendasi edisi**. Kirim `cek_server.txt` ke tim atau DSTI jika ada yang gagal.

| Bagian | Yang diperiksa | Jika gagal |
|---|---|---|
| CPU, RAM, disk | Jumlah thread, RAM, ruang kosong (≥ 15 GB), dukungan AVX2 | Minta server lebih besar atau pakai edisi `speed` |
| GPU | GPU NVIDIA dan driver | Edisi `full` tetap jalan di CPU, lebih lambat |
| Jaringan | Kabel atau Wi-Fi, halaman login Wi-Fi, IP publik atau di belakang NAT | Bagian 1.1 dan 8 |
| Akses keluar HTTPS | Docker, GitHub, PyPI, PyTorch, Hugging Face, DISKA | Minta DSTI membuka domain tersebut |
| Kamera Protect | Port `7441` kamera terjangkau | Hanya DISKA Batch yang bisa dipakai |
| Cloudflare Tunnel | DNS `argotunnel.com`, keluar TCP/UDP `7844`, `api.cloudflare.com:443` | Bagian 8.A tidak bisa dipakai; pilih 8.B/8.C atau minta DSTI membuka port 7844 |

**Cara manual** (jika ingin memeriksa satu per satu):

```bash
# CPU, RAM, disk, GPU
nproc; lscpu | grep -E 'Model name|Thread|Core'
free -h
df -h ~
nvidia-smi                       # hanya jika ada GPU NVIDIA
lspci | grep -iE 'vga|nvidia'

# Kabel atau Wi-Fi, IP lokal dan IP keluar
ip -br addr
ip route show default
curl -4 -s https://www.cloudflare.com/cdn-cgi/trace | grep ^ip=

# Halaman login Wi-Fi (captive portal): harus 204
curl -s -o /dev/null -w '%{http_code}\n' http://connectivitycheck.gstatic.com/generate_204

# Akses keluar yang dibutuhkan
for h in download.docker.com registry-1.docker.io github.com pypi.org \
         download.pytorch.org huggingface.co diska.ugm.ac.id; do
  curl -s -o /dev/null --max-time 8 "https://$h" && echo "OK   $h" || echo "GAGAL $h"
done

# Kamera Protect
timeout 5 bash -c 'exec 3<>/dev/tcp/<ip-protect>/7441' && echo "kamera OK" || echo "kamera tidak terjangkau"
```

Pengecekan Cloudflare Tunnel manual ada di bagian 8.A langkah 0.

**Pedoman memilih edisi:**

| Hasil | Edisi |
|---|---|
| GPU NVIDIA + RAM ≥ 16 GB | `full` + GPU |
| CPU ≥ 8 thread + RAM ≥ 16 GB | `full` (CPU; helm 4K ± 2 fps per kamera) |
| CPU ≥ 4 thread + RAM ≥ 4 GB | `speed` |
| Di bawah itu | Tidak disarankan; pakai DISKA Batch dari komputer lain |

### 2.5 Memantau pemakaian resource setelah berjalan

Setelah NETRA berjalan (bagian 7), periksa beban server, terutama saat kamera aktif
atau DISKA Batch memproses video 4K:

```bash
docker stats --no-stream                     # CPU % dan memori tiap container
uptime                                       # load average; jangan terus di atas jumlah thread
free -h                                      # sisa RAM; swap yang terus naik = RAM kurang
df -h ~ /var/lib/docker                      # disk; foto bukti dan image memakan ruang
docker system df                             # ruang yang dipakai Docker
nvidia-smi                                   # GPU: utilisasi dan memori (server GPU)
curl -s 127.0.0.1:8000/api/cameras/status    # fps kamera kecepatan (perlu login; lebih mudah lihat Live View)
```

Untuk pemantauan interaktif, pasang `htop` (`sudo apt install -y htop`) lalu
jalankan `htop`. Tanda server kurang kuat: fps di Live View jauh di bawah fps kamera,
`docker stats` CPU terus mendekati 100% × jumlah thread, atau container berulang kali
mulai ulang (`docker compose ps` menunjukkan *Restarting*).

---

## 3. Pasang Docker

Sesuai dokumentasi resmi Docker untuk Ubuntu:

```bash
sudo apt install -y ca-certificates curl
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

**Logout lalu login SSH lagi** (agar grup `docker` aktif), kemudian periksa:

```bash
docker run --rm hello-world
docker compose version
```

> **Penting soal firewall:** port yang dibuka Docker melewati aturan `ufw`.
> Itulah sebabnya NETRA hanya membuka port di `127.0.0.1` (lihat
> `docker-compose.yml`); jangan diubah menjadi `0.0.0.0`.

### Hanya untuk server GPU NVIDIA (edisi `full`)

Pasang driver NVIDIA dan **NVIDIA Container Toolkit** mengikuti
<https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html>,
lalu periksa:

```bash
docker run --rm --gpus all ubuntu nvidia-smi
```

---

## 4. Ambil kode program

Repositori privat, jadi server butuh izin baca. Cara paling aman: **deploy key**
(hanya-baca, khusus satu repositori).

```bash
ssh-keygen -t ed25519 -f ~/.ssh/netra_deploy -N "" -C "netra-server"
cat ~/.ssh/netra_deploy.pub
```

Salin baris yang tampil ke GitHub: repositori **FT-cctv-monitor → Settings →
Deploy keys → Add deploy key** (jangan centang *Allow write access*). Lalu:

```bash
cat >> ~/.ssh/config <<'EOF'
Host github-netra
    HostName github.com
    User git
    IdentityFile ~/.ssh/netra_deploy
EOF
git clone github-netra:gadicandra/FT-cctv-monitor.git ~/netra
cd ~/netra
```

Semua perintah berikutnya dijalankan dari `~/netra`.

---

## 5. Kirim model ke server

Model tidak ada di repositori dan tidak dimasukkan ke image Docker. Kirim dari
laptop (jalankan **di laptop**, bukan di server):

```bash
cd /media/adi/CodingSpace/IT_Things/smart-cctv-monitor
scp models/yolo11n.pt netra@10.1.2.3:~/netra/models/            # wajib, kedua edisi
scp models/helm-v1.pt models/helm-v2.pt netra@10.1.2.3:~/netra/models/   # hanya edisi full
```

Model helm yang dipakai dipilih lewat `HELMET_MODEL` di `.env` (bagian 6);
bawaannya `helm-v1.pt`.

Periksa di server: `ls -la ~/netra/models`.

> Model helm bersifat privat. Hanya kirim ke server yang Anda percayai, dan
> jangan bagikan isi folder `models/`.

---

## 6. Isi pengaturan `.env`

```bash
cp env.example .env
chmod 600 .env
nano .env
```

Isi yang diperlukan:

- **Token kamera** (jika server menjangkau kamera): satu baris per kamera, hanya
  token (bagian antara `7441/` dan `?`), misalnya `DTNTF_RTSP_TOKEN=AbCdEf123456`.
- **DISKA** (untuk DISKA Batch / Upload DISKA): hapus `#` di baris `DISKA_*` lalu
  isi. Sebaiknya buat **app password baru khusus server** (`netra-server`) agar
  bisa dicabut terpisah dari laptop.
- **HELMET_MODEL** (edisi full): `helm-v2.pt` untuk memakai model v2; kosongkan untuk v1.
- **COMPOSE_PROFILES**: hapus `#` lalu isi edisi server ini, `speed` atau `full`.
  Dengan ini semua perintah `docker compose` di bawah tidak perlu `--profile`.

Simpan dengan Ctrl+O, Enter, lalu keluar Ctrl+X.

---

## 7. Jalankan NETRA

### 7.1 Build dan nyalakan

```bash
docker compose up -d --build        # edisi sesuai COMPOSE_PROFILES di .env
```

Server GPU NVIDIA (edisi `full`):

```bash
TORCH_INDEX=https://download.pytorch.org/whl/cu130 NETRA_IMAGE_TAG=gpu \
  docker compose -f docker-compose.yml -f docker-compose.gpu.yml --profile full up -d --build
```

Build pertama 5–15 menit (mengunduh PyTorch). Periksa:

```bash
docker compose ps                                  # STATUS harus "healthy"
curl -s 127.0.0.1:8000/api/health                  # {"status":"ok","edition":"speed"}
```

### 7.2 Buat akun login

```bash
docker compose exec speed python scripts/create_admin.py --username admin
# edisi full: ganti "speed" dengan "full"
```

### 7.3 Pindahkan data dari laptop (opsional)

Agar kamera, kalibrasi, akun, dan catatan lama ikut pindah. Di **laptop**, buat
cadangan yang konsisten lalu kirim:

```bash
cd /media/adi/CodingSpace/IT_Things/smart-cctv-monitor && source .venv/bin/activate
python scripts/backup_database.py                 # cetak lokasi berkas cadangan
scp ~/.smart-cctv-monitor/db-backups/<berkas-terbaru>.db netra@10.1.2.3:~/netra/smart_cctv.db
```

Di **server**:

```bash
docker compose stop speed
docker compose cp ./smart_cctv.db speed:/data/smart_cctv.db
docker compose start speed                         # migrasi berjalan otomatis
rm ./smart_cctv.db
```

Foto bukti lama tidak ikut; Excel dan ZIP hasil tetap ada di DISKA.

### 7.4 Coba dari laptop tanpa membuka ke internet

```bash
ssh -L 8000:127.0.0.1:8000 netra@10.1.2.3
```

Biarkan terminal terbuka, lalu buka <http://127.0.0.1:8000> di browser laptop.
Ini cara paling aman untuk memakai dasbor jika akses internet tidak diperlukan.

---

## 8. Akses dari internet

Dasbor berisi wajah dan pelat nomor, jadi **jangan membuka port 8000 langsung**.
Pilih satu cara:

| Cara | Butuh | Kelebihan | Kekurangan |
|---|---|---|---|
| **A. Cloudflare Tunnel** (disarankan) | Domain di Cloudflare (bisa domain murah sendiri) | Tanpa IP publik, tanpa buka port, HTTPS otomatis, bisa ditambah login email | Lalu lintas lewat Cloudflare |
| **B. Domain kampus + Caddy** | IP publik + port 80/443 dibuka DSTI, subdomain `*.ugm.ac.id` | Resmi, tanpa pihak ketiga | Perlu izin dan koordinasi DSTI |
| **C. Tanpa internet** (VPN kampus / SSH tunnel 7.4) | Akses VPN UGM | Paling aman | Harus VPN dulu |

Untuk sistem yang menyimpan data pribadi, **cara B atau C** paling mudah
dipertanggungjawabkan ke kampus. Cara A praktis untuk uji coba atau jika DSTI
tidak bisa membuka port.

### 8.A Cloudflare Tunnel

0. **Pastikan jaringan server mengizinkan Cloudflare Tunnel.** `cloudflared`
   hanya membuat koneksi **keluar** ke Cloudflare di port **7844** (UDP untuk
   QUIC atau TCP untuk HTTP/2; cukup salah satu) dan ke `api.cloudflare.com:443`
   untuk pembaruan. Uji dari server, sesuai panduan resmi Cloudflare:

   ```bash
   # DNS harus mengembalikan alamat 198.41.x.x
   getent ahostsv4 region1.v2.argotunnel.com | head -3
   getent ahostsv4 region2.v2.argotunnel.com | head -3

   # TCP 7844 (http2): harus "succeeded"
   nc -vz -w 3 198.41.192.167 7844
   # UDP 7844 (quic): "succeeded" hanya berarti tidak ditolak, belum pasti diterima
   nc -uvz -w 3 198.41.192.167 7844

   # pembaruan cloudflared (tidak wajib)
   nc -vz -w 3 api.cloudflare.com 443
   ```

   Ganti `198.41.192.167` dengan salah satu alamat dari hasil `getent`. Jika `nc`
   belum ada: `sudo apt install -y netcat-openbsd`.

   | Hasil | Arti |
   |---|---|
   | DNS gagal | DNS kampus memblokir domain Cloudflare; minta DSTI membuka `*.argotunnel.com` |
   | TCP dan UDP gagal | Port 7844 keluar diblokir; tunnel tidak akan tersambung. Minta DSTI membuka keluar TCP/UDP 7844 ke `region1/region2.v2.argotunnel.com`, atau pilih cara 8.B/8.C |
   | Salah satu berhasil | Tunnel bisa dipakai; `cloudflared` otomatis memilih protokol yang terbuka |
   | Firewall memeriksa SNI | Minta DSTI juga mengizinkan `cftunnel.com`, `h2.cftunnel.com`, `quic.cftunnel.com` port 7844 |

   Bukti akhir paling pasti: setelah langkah 5, log tunnel harus berisi
   `Registered tunnel connection`. `cloudflared` versi baru juga mencetak tabel
   pemeriksaan (DNS, UDP, TCP, API) setiap kali menyala.

   **Izin, bukan hanya teknis:** menempatkan dasbor kampus di belakang layanan
   pihak ketiga sebaiknya diberitahukan ke DSTI terlebih dulu, karena lalu lintas
   (termasuk foto pelanggar) melewati Cloudflare.

1. Daftar di <https://dash.cloudflare.com> dan tambahkan domain Anda (ikuti
   petunjuk mengganti *nameserver* di tempat membeli domain).
2. Buka **Zero Trust → Networks → Tunnels → Create a tunnel** → pilih
   **Cloudflared** → beri nama `netra`.
3. Di langkah instalasi, pilih **Docker**. Salin **token** saja (teks panjang
   setelah `--token`). Jangan simpan token di repositori.
4. Lanjut ke **Public Hostname**: subdomain `netra`, domain Anda, **Service
   type** `HTTP`, **URL** `127.0.0.1:8000`. Simpan.
5. Jalankan `cloudflared` sebagai container terpisah di server:

   ```bash
   docker run -d --name netra-tunnel --restart unless-stopped --network host \
     cloudflare/cloudflared:latest tunnel --no-autoupdate run --token <TOKEN>
   docker logs netra-tunnel | tail                  # cari "Registered tunnel connection"
   ```

   Mematikan: `docker rm -f netra-tunnel`.

6. **Wajib: kunci dengan login email.** **Zero Trust → Access → Applications →
   Add an application → Self-hosted**, domain `netra.<domain-anda>`, lalu policy
   **Allow** dengan **Emails** berisi alamat email tim (atau **Emails ending in**
   `@ugm.ac.id` / `@mail.ugm.ac.id`). Sekarang siapa pun harus memasukkan kode
   dari email dulu sebelum melihat halaman login NETRA.

Buka `https://netra.<domain-anda>`. Port 8000 tetap tertutup dari luar.

### 8.B Domain kampus + Caddy

Minta ke DSTI: subdomain (misalnya `netra.ft.ugm.ac.id`) yang mengarah ke IP
server, serta port 80 dan 443 dibuka. Lalu di server:

```bash
sudo apt install -y caddy
sudo tee /etc/caddy/Caddyfile <<'EOF'
netra.ft.ugm.ac.id {
    reverse_proxy 127.0.0.1:8000
}
EOF
sudo systemctl reload caddy
sudo ufw allow 80,443/tcp
```

Caddy mengurus sertifikat HTTPS otomatis. Untuk menambah lapisan keamanan,
minta DSTI membatasi akses hanya dari jaringan atau VPN kampus.

### Keamanan yang sudah ada di NETRA

Semua halaman wajib login; login dikunci setelah 5 kali gagal per 5 menit; kata
sandi disimpan dengan Argon2id; token kamera dan app password tidak pernah masuk
basis data, log, atau browser. Tambahan yang disarankan: akun terpisah per
petugas, kata sandi panjang, dan hapus akun yang tidak dipakai.

---

## 9. Pemeliharaan

| Tugas | Perintah (di `~/netra`) |
|---|---|
| Lihat log | `docker compose logs -f --tail 100` |
| Status | `docker compose ps` |
| Mulai ulang | `docker compose restart` |
| Perbarui program | `git pull && docker compose up -d --build` |
| Ganti edisi | `docker compose down`, ubah `COMPOSE_PROFILES` di `.env`, lalu `docker compose up -d --build` (data tetap) |
| Matikan | `docker compose down` (data tetap di volume) |
| Bersihkan image lama | `docker image prune -f` |

### Tugas harian (retensi dan cadangan)

`crontab -e`, tambahkan (ganti `speed` dengan `full` jika perlu):

```
0 2 * * * cd ~/netra && docker compose exec -T speed python scripts/backup_database.py >> ~/netra-backup.log 2>&1
0 3 * * * cd ~/netra && docker compose exec -T speed python scripts/run_retention_cleanup.py >> ~/netra-retensi.log 2>&1
```

Cadangan tersimpan di volume (`/data/db-backups`). Salin sesekali ke luar server:

```bash
docker compose cp speed:/data/db-backups ./cadangan-$(date +%F)
```

### Mengganti model helm (edisi full)

Kirim berkas baru ke `~/netra/models/` (misalnya `helm-v3.pt`), ubah
`HELMET_MODEL=helm-v3.pt` di `.env`, lalu `docker compose up -d` (container dibuat
ulang agar `.env` terbaca). Setiap pelanggaran mencatat nama model yang menilainya,
jadi hasil model lama dan baru tetap bisa dibedakan. Kembali ke model lama cukup
dengan mengganti `HELMET_MODEL` lagi.

---

## 10. Masalah umum

| Gejala | Penyebab dan solusi |
|---|---|
| `Permission denied (publickey)` saat SSH | Key belum terpasang; ulangi `ssh-copy-id`, atau minta pengelola memasang isi `~/.ssh/id_ed25519.pub` |
| `permission denied ... docker.sock` | Belum logout/login setelah `usermod -aG docker` |
| `git clone` → `Repository not found` | Deploy key belum ditambahkan, atau `~/.ssh/config` salah nama host |
| Container `unhealthy` / berhenti | `docker compose logs speed`; biasanya `.env` belum ada atau salah format |
| `AI model libraries...` / model tidak ditemukan | Berkas di `~/netra/models/` belum dikirim (bagian 5) |
| Kamera `Could not open RTSP stream` | Server tidak menjangkau jaringan kamera, atau token salah. Uji: `nc -vz <ip-protect> 7441` |
| Tunnel `Unauthorized` / tidak tersambung | Token di `.env` salah atau terpotong; salin ulang dari dashboard |
| Halaman Cloudflare `502 Bad Gateway` | URL service bukan `127.0.0.1:8000`, atau container NETRA mati |
| Build gagal `No space left on device` | `docker system df`, lalu `docker image prune -f` / `docker builder prune -f` |
| Edisi full lambat | Normal di CPU (helm 4K ± 2 fps). Gunakan server GPU atau edisi speed |
| Server di Wi-Fi tiba-tiba tidak bisa diakses | Sesi login Wi-Fi habis atau akun SSO berubah. Pindah ke LAN kabel atau 802.1X dengan akun layanan (bagian 1.1) |
| Laptop tidak bisa SSH ke server di Wi-Fi yang sama | Isolasi antarperangkat Wi-Fi. Gunakan LAN kabel, VPN UGM, atau SSH lewat Cloudflare Tunnel |
| `netplan try` gagal tersambung ke Wi-Fi 802.1X | SSID, metode EAP, atau sertifikat CA salah; cek `journalctl -u wpa_supplicant -e` dan konfirmasi ke DSTI |
