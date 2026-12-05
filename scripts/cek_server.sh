#!/usr/bin/env bash
# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
# Pemeriksaan server sebelum memasang NETRA (docs/tutorial_server.md, bagian 2).
# Hanya MEMBACA: tidak memasang apa pun, tidak butuh sudo, tidak mengubah sistem.
#
#   bash scripts/cek_server.sh                       # tanpa cek kamera
#   CAMERA=<ip-protect>:7441 bash scripts/cek_server.sh
#
# Tanpa clone repo:  curl -fsSL <raw-url>/scripts/cek_server.sh | bash
set -u
export LC_ALL=C   # decimal point, not comma, in numbers below
CAMERA="${CAMERA:-}"
ok()   { printf '  \033[32m[OK]\033[0m    %s\n' "$*"; }
warn() { printf '  \033[33m[CEK]\033[0m   %s\n' "$*"; }
bad()  { printf '  \033[31m[GAGAL]\033[0m %s\n' "$*"; }
head_() { printf '\n== %s ==\n' "$*"; }
tcp() { timeout 5 bash -c "exec 3<>/dev/tcp/$1/$2" 2>/dev/null; }

head_ "Sistem"
. /etc/os-release 2>/dev/null && echo "  OS        : ${PRETTY_NAME:-?}"
echo "  Arsitektur: $(uname -m)"
[ "$(uname -m)" = x86_64 ] && ok "x86_64 (image Docker NETRA dibuat untuk arsitektur ini)" \
  || warn "Bukan x86_64: build PyTorch berbeda, beri tahu pengembang"

head_ "CPU, RAM, disk"
CORES=$(nproc)
MODEL=$(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2- | sed 's/^ *//')
RAM_GB=$(awk '/MemTotal/ {printf "%.1f", $2/1048576}' /proc/meminfo)
RAM_AVAIL=$(awk '/MemAvailable/ {printf "%.1f", $2/1048576}' /proc/meminfo)
DISK_GB=$(df -BG --output=avail "$HOME" | tail -1 | tr -dc 0-9)
echo "  CPU       : $MODEL ($CORES thread)"
echo "  RAM       : $RAM_GB GB total, $RAM_AVAIL GB tersedia"
echo "  Disk      : $DISK_GB GB kosong di $HOME"
grep -qw avx2 /proc/cpuinfo && ok "CPU mendukung AVX2" || warn "CPU tanpa AVX2: inferensi jauh lebih lambat"
[ "${DISK_GB:-0}" -ge 15 ] && ok "Disk cukup (butuh ± 15 GB: image, model, data)" \
  || bad "Disk kurang dari 15 GB"

head_ "GPU"
GPU=none
if command -v nvidia-smi >/dev/null 2>&1 && nvidia-smi -L >/dev/null 2>&1; then
  GPU=nvidia; nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader | sed 's/^/  /'
  ok "GPU NVIDIA dengan driver aktif"
elif command -v lspci >/dev/null 2>&1 && lspci | grep -qi 'nvidia'; then
  GPU=nvidia-nodriver; warn "Ada GPU NVIDIA tetapi driver belum terpasang: $(lspci | grep -i nvidia | head -1 | cut -d: -f3-)"
else
  echo "  Tidak ada GPU NVIDIA (CPU saja)"
fi

head_ "Rekomendasi edisi"
RAM_INT=$(awk '/MemTotal/ {printf "%d", $2/1048576 + 0.5}' /proc/meminfo)
if [ "$GPU" = nvidia ] && [ "$RAM_INT" -ge 15 ]; then
  ok "full + GPU (docker-compose.gpu.yml)"
elif [ "$CORES" -ge 8 ] && [ "$RAM_INT" -ge 15 ]; then
  ok "full (CPU). Helm 4K di CPU ± 2 fps per kamera; kecepatan real-time"
elif [ "$CORES" -ge 4 ] && [ "$RAM_INT" -ge 4 ]; then
  ok "speed (kecepatan + DISKA)"
else
  bad "Di bawah kebutuhan minimum edisi speed (4 thread, 4 GB RAM)"
fi

head_ "Jaringan"
IFACE=$(ip route show default 2>/dev/null | awk '/default/ {print $5; exit}')
IPADDR=$(ip -4 -o addr show "$IFACE" 2>/dev/null | awk '{print $4}' | head -1)
echo "  Antarmuka : ${IFACE:-?}  ($IPADDR)"
if [ -n "$IFACE" ] && [ -d "/sys/class/net/$IFACE/wireless" ]; then
  warn "Server memakai Wi-Fi. Lihat tutorial bagian 1.1 (LAN kabel lebih disarankan)"
else
  ok "Server memakai kabel/LAN"
fi
CODE=$(curl -s -o /dev/null -w '%{http_code}' --max-time 6 http://connectivitycheck.gstatic.com/generate_204)
case "$CODE" in
  204) ok "Tidak ada halaman login Wi-Fi (captive portal)";;
  000) bad "Tidak bisa keluar ke internet lewat HTTP";;
  *)   bad "Ada halaman login Wi-Fi/proxy (HTTP $CODE): server akan putus saat sesi habis";;
esac
PUB=$(curl -4 -s --max-time 6 https://www.cloudflare.com/cdn-cgi/trace | awk -F= '/^ip=/ {print $2}')
echo "  IP keluar : ${PUB:-?}  (IP lokal $IPADDR)"
[ -n "$PUB" ] && [ "${IPADDR%/*}" = "$PUB" ] && ok "Server punya IP publik langsung" \
  || warn "Di belakang NAT: akses dari luar butuh Cloudflare Tunnel, VPN, atau port forwarding dari DSTI"

head_ "Akses keluar (HTTPS) yang dibutuhkan"
for h in download.docker.com registry-1.docker.io github.com pypi.org download.pytorch.org \
         huggingface.co diska.ugm.ac.id; do
  if curl -s -o /dev/null --max-time 8 "https://$h"; then ok "$h"; else bad "$h (diblokir atau DNS gagal)"; fi
done

head_ "Kamera Protect (${CAMERA:-tidak diisi})"
if [ -z "$CAMERA" ]; then echo "  Lewati: jalankan dengan CAMERA=<ip-protect>:7441 untuk mengecek"
elif tcp "${CAMERA%:*}" "${CAMERA#*:}"; then ok "Terjangkau: kamera RTSP langsung bisa dipakai"
else warn "Tidak terjangkau: hanya DISKA Batch yang bisa dipakai, atau minta DSTI membuka akses"; fi

head_ "Cloudflare Tunnel (keluar, port 7844)"
CF_IP=""
for r in region1 region2; do
  ip=$(getent ahostsv4 "$r.v2.argotunnel.com" | awk '{print $1; exit}')
  if [ -n "$ip" ]; then ok "DNS $r.v2.argotunnel.com -> $ip"; CF_IP=${CF_IP:-$ip}
  else bad "DNS $r.v2.argotunnel.com tidak bisa di-resolve"; fi
done
if [ -n "$CF_IP" ]; then
  if tcp "$CF_IP" 7844; then ok "TCP 7844 (http2) terbuka"; TCP_OK=1
  else bad "TCP 7844 diblokir"; TCP_OK=0; fi
  if command -v nc >/dev/null 2>&1 && nc -uvz -w 3 "$CF_IP" 7844 >/dev/null 2>&1; then
    warn "UDP 7844 (quic) tidak ditolak (UDP tidak bisa dipastikan dari sini; cloudflared yang memastikan)"
  else
    warn "UDP 7844 (quic) tidak bisa diuji/terlihat diblokir; cloudflared otomatis pakai TCP"
  fi
  [ "${TCP_OK:-0}" = 1 ] && ok "Cloudflare Tunnel kemungkinan besar bisa dipakai" \
    || bad "Cloudflare Tunnel tidak bisa tersambung: minta DSTI membuka keluar TCP/UDP 7844"
fi
if tcp api.cloudflare.com 443; then ok "api.cloudflare.com:443 (pembaruan cloudflared)"
else warn "api.cloudflare.com:443 diblokir (tunnel tetap jalan, hanya pembaruan otomatis gagal)"; fi

head_ "Lain-lain"
command -v docker >/dev/null 2>&1 && ok "Docker sudah terpasang: $(docker --version)" || echo "  Docker belum terpasang (bagian 3)"
sudo -n true 2>/dev/null && ok "Punya sudo tanpa kata sandi" \
  || { groups | grep -qw sudo && ok "Termasuk grup sudo" || warn "Tidak terlihat hak sudo: dibutuhkan untuk memasang Docker"; }
for p in 80 443 8000; do
  ss -ltn 2>/dev/null | awk '{print $4}' | grep -qE "[:.]$p\$" && warn "Port $p sudah dipakai program lain"
done
echo
echo "Selesai. Simpan hasil ini (mis. bash scripts/cek_server.sh | tee cek_server.txt) untuk dikirim ke tim/DSTI."
