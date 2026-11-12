<section class="cover">
<p class="cover-kind">BUKU PANDUAN PENGGUNAAN PROGRAM KOMPUTER</p>
<p class="cover-title">SMART CCTV MONITOR</p>
<p class="cover-sub">Sistem Pemantau Pelanggaran Batas Kecepatan Kendaraan<br>dan Pelanggaran Penggunaan Helm Berbasis Kamera CCTV</p>
<p class="cover-label">Pencipta</p>
<p class="cover-name">Muhammad Zakiyyuddin Abdul Adhiim<br>Garjita Adicandra</p>
<p class="cover-label">Pemegang Hak Cipta</p>
<p class="cover-name">Muhammad Zakiyyuddin Abdul Adhiim<br>Garjita Adicandra</p>
<p class="cover-year">2026</p>
</section>

# DAFTAR ISI

<div class="toc">

1. Tentang Program Ini
2. Cara Kerja Program dengan Bahasa Sederhana
3. Yang Dibutuhkan untuk Menjalankan Program
4. Masuk ke Program
5. Mengenal Tampilan Utama
6. Mendaftarkan Kamera
7. Mengukur Jalan (Kalibrasi) untuk Kamera Kecepatan
8. Memantau Kecepatan Secara Langsung
9. Melihat dan Mengunduh Catatan Kecepatan
10. Memantau Pelanggaran Helm
11. Mengatur Lama Penyimpanan Data
12. Hal yang Perlu Diperhatikan
13. Daftar Istilah

</div>

# 1. TENTANG PROGRAM INI

**Smart CCTV Monitor** adalah program komputer yang membantu petugas keamanan memantau dua jenis pelanggaran lalu lintas lewat kamera CCTV yang sudah terpasang:

1. **Pelanggaran batas kecepatan.** Program mengukur kecepatan setiap mobil dan sepeda motor yang lewat di depan kamera jalan, lalu menandai kendaraan yang melaju lebih cepat dari batas yang ditentukan.
2. **Pelanggaran penggunaan helm.** Program memeriksa pengendara dan penumpang sepeda motor yang lewat di gerbang (portal) kampus, lalu menandai orang yang tidak memakai helm.

Setiap pelanggaran disertai **foto bukti**. Petugas cukup membuka program lewat peramban internet (*browser*) seperti Google Chrome, tanpa perlu memasang aplikasi di komputernya.

Program ini **tidak membutuhkan alat tambahan** di jalan seperti radar atau sensor. Program hanya memakai gambar dari kamera CCTV yang sudah ada.

## Siapa penggunanya

| Pengguna | Yang dilakukan |
|---|---|
| Petugas keamanan | Memantau tayangan langsung, melihat daftar pelanggaran, memeriksa foto bukti |
| Pengelola sistem | Mendaftarkan kamera, mengukur jalan (kalibrasi), mengatur batas kecepatan dan lama penyimpanan data |

# 2. CARA KERJA PROGRAM DENGAN BAHASA SEDERHANA

## 2.1 Mengukur kecepatan

Cara kerjanya mirip dengan mengukur waktu lari seseorang di lapangan.

1. **Dua garis dibuat di jalan pada gambar kamera.** Garis pertama disebut **garis masuk**, garis kedua **garis keluar**. Jarak asli kedua garis di jalan sudah diketahui, misalnya 14 meter.
2. **Program mengenali setiap kendaraan.** Program memakai "otak buatan" (kecerdasan buatan) yang sudah terlatih mengenali mobil dan sepeda motor di dalam gambar.
3. **Program mengikuti kendaraan dari gambar ke gambar.** Setiap kendaraan diberi nomor, supaya kendaraan yang sama tidak tertukar dengan kendaraan lain.
4. **Program mencatat waktu.** Program mencatat kapan kendaraan melewati garis masuk dan kapan melewati garis keluar.
5. **Program menghitung kecepatan.** Kecepatan = jarak antargaris ÷ waktu tempuh. Contoh: 14 meter ditempuh dalam 1,4 detik = 10 meter per detik = **36 km/jam**.
6. **Kalau melebihi batas,** kendaraan ditandai sebagai pelanggar dan fotonya disimpan.

> Kenapa jalan perlu "diukur" dulu? Pada gambar kamera, benda yang jauh terlihat kecil dan benda yang dekat terlihat besar. Satu meter di dekat kamera tampak jauh lebih panjang daripada satu meter di ujung jalan. Karena itu, petugas memberi tahu program ukuran asli sepetak jalan, supaya program bisa mengubah ukuran di gambar menjadi meter yang sebenarnya. Langkah ini disebut **kalibrasi** (Bab 7).

## 2.2 Memeriksa helm

1. **Area lajur ditandai di gambar kamera gerbang.** Hanya motor yang berada di dalam area lajur gerbang yang diperiksa.
2. **Program mengenali empat hal:** sepeda motor, orang yang mengendarai, kepala yang memakai helm, dan kepala tanpa helm.
3. **Program memasangkan kepala dengan orangnya, dan orang dengan motornya.** Dengan begitu, pejalan kaki yang kebetulan lewat tanpa helm tidak ikut dianggap pelanggar. Penumpang yang dibonceng tetap diperiksa sendiri-sendiri.
4. **Keputusan diambil dari banyak gambar, bukan satu.** Seorang pengendara terlihat di banyak gambar selama melewati gerbang. Program hanya menyatakannya "tanpa helm" bila sebagian besar gambar menunjukkan hal itu. Cara ini mengurangi kesalahan akibat satu gambar yang buram.
5. **Setiap orang dicatat paling banyak satu kali** per lintasan, dengan tiga foto bukti: wajah/kepala, pengendara beserta motor, dan suasana gerbang.
6. **Petugas memeriksa setiap temuan** dan menyatakannya *benar* atau *salah*. Program **tidak pernah memutuskan sendiri** bahwa seseorang bersalah.

# 3. YANG DIBUTUHKAN UNTUK MENJALANKAN PROGRAM

| Kebutuhan | Keterangan |
|---|---|
| Komputer server | Satu komputer yang menjalankan program dan terhubung ke jaringan kamera. Minimal prosesor 8 inti dan memori (RAM) 16 GB |
| Kartu grafis | **Tidak wajib** untuk pemeriksaan kecepatan. **Sangat disarankan** untuk pemeriksaan helm secara langsung, karena tanpa kartu grafis pemeriksaan helm berjalan lambat |
| Kamera CCTV | Kamera jalan untuk kecepatan dan kamera gerbang untuk helm, yang bisa diakses lewat jaringan |
| Komputer petugas | Komputer, laptop, atau tablet apa pun dengan peramban internet (Google Chrome, Firefox, atau Edge) di jaringan yang sama |
| Akun pengguna | Nama pengguna dan kata sandi dari pengelola sistem |

# 4. MASUK KE PROGRAM

1. Buka peramban internet, lalu ketik alamat program yang diberikan pengelola sistem.
2. Isi **Username** (nama pengguna) dan **Password** (kata sandi).
3. Klik tombol kuning **Log in**.

![Halaman masuk](gambar/01_login.png)

Gambar 4.1 Halaman masuk

Ikon mata di kolom kata sandi dipakai untuk menampilkan atau menyembunyikan kata sandi yang sedang diketik. Akun baru hanya bisa dibuat oleh pengelola sistem.

# 5. MENGENAL TAMPILAN UTAMA

Setelah masuk, di sebelah kiri layar ada **menu** berwarna biru tua.

| Menu | Kegunaan |
|---|---|
| **Cameras** | Daftar semua kamera, menambah kamera, memulai pemantauan |
| **Live View** | Tayangan langsung kamera kecepatan beserta angka kecepatannya |
| **Speed Records** | Daftar catatan kecepatan dan pelanggar kecepatan |
| **Helmet Violations** | Tayangan langsung kamera gerbang dan daftar pelanggaran helm |
| **Settings** | Mengatur berapa lama data disimpan |

Di bagian bawah menu ada nama pengguna yang sedang masuk, tombol **Log out** untuk keluar, dan tombol bulan/matahari untuk mengganti tampilan gelap atau terang.

![Halaman daftar kamera](gambar/02_kamera.png)

Gambar 5.1 Halaman *Cameras*

Setiap kamera tampil sebagai kartu. Label di kartu menunjukkan keadaan kamera:

| Label | Arti |
|---|---|
| **Needs calibration** | Kamera kecepatan belum diukur jalannya. Belum bisa dipakai |
| **Calibrated** | Kamera kecepatan sudah diukur dan siap dipakai |
| **Helmet · MSK / KEL** | Kamera gerbang untuk pemeriksaan helm (MSK = gerbang masuk, KEL = gerbang keluar) |

# 6. MENDAFTARKAN KAMERA

1. Di halaman **Cameras**, klik tombol kuning **+ Add camera** di kanan atas.
2. Isi formulir yang muncul.

![Formulir tambah kamera](gambar/03_tambah_kamera.png)

Gambar 6.1 Formulir *Add camera*

| Kolom | Isi |
|---|---|
| **Camera name** | Nama kamera yang mudah dikenali, misalnya "Kamera Jalan Lingkar Selatan" |
| **Location** | Lokasi kamera |
| **Analytic** | Pilih **Speed monitoring** untuk kamera kecepatan, atau **Helmet** + nama gerbang untuk kamera helm |
| **Source type** | **RTSP stream** untuk kamera langsung, atau **Video file** untuk rekaman |
| **Speed limit (km/h)** | Batas kecepatan, misalnya 30. Hanya untuk kamera kecepatan |
| **Source URL** | Alamat kamera dari pengelola jaringan. Kata sandi kamera **tidak ditulis di sini**, melainkan diganti tulisan `{credential}` |
| **Credential ref** | Nama "kunci" yang menyimpan kata sandi kamera di komputer server. Diberikan pengelola sistem |
| **Direction A / B label** | Nama arah lalu lintas, misalnya "masuk" dan "keluar" |

3. Klik **Save**. Kamera baru muncul di daftar.

> Kata sandi kamera sengaja tidak pernah ditampilkan di layar dan tidak disimpan di dalam data program. Kata sandi hanya tersimpan di komputer server, supaya tidak bisa dicuri lewat program.

Kamera helm **tidak perlu kalibrasi**. Area lajurnya sudah disiapkan untuk setiap gerbang, sehingga kamera helm bisa langsung dipakai (Bab 10).

# 7. MENGUKUR JALAN (KALIBRASI) UNTUK KAMERA KECEPATAN

Langkah ini cukup dilakukan **sekali** untuk setiap kamera kecepatan, dan diulang hanya bila kamera digeser atau diganti.

**Siapkan dulu:** ukuran asli sepetak jalan yang terlihat di kamera, diukur langsung di lokasi dengan meteran. Biasanya dipakai garis atau marka di permukaan jalan sebagai patokan.

1. Di kartu kamera, klik **Calibrate**.
2. Klik **Capture reference frame**. Program mengambil satu gambar dari kamera.

![Gambar acuan kalibrasi](gambar/04a_kalibrasi_frame.png)

Gambar 7.1 Gambar acuan dari kamera

3. **Klik empat sudut sepetak jalan secara berurutan:**
   - **P1** kiri-jauh,
   - **P2** kanan-jauh,
   - **P3** kanan-dekat,
   - **P4** kiri-dekat.

   Keempat titik harus berada di permukaan jalan, bukan di atas pohon, tiang, atau kendaraan. Program menggambar kotak kuning yang menghubungkan keempat titik.

![Empat titik kalibrasi](gambar/04b_kalibrasi_titik.png)

Gambar 7.2 Empat sudut sepetak jalan ditandai kotak kuning

4. **Klik dua titik untuk garis masuk**, lalu **dua titik untuk garis keluar**. Kendaraan diukur waktunya di antara kedua garis ini, jadi buat garis yang melintang jalan.
5. Isi ukuran asli jalan:
   - **World width** = **lebar** jalan, yaitu panjang sisi P1–P2.
   - **World height** = **panjang** jalan, yaitu jarak dari sisi P1–P2 ke sisi P4–P3.

![Mengisi ukuran jalan](gambar/04c_kalibrasi_garis.png)

Gambar 7.3 Garis masuk (biru), garis keluar (merah), dan ukuran asli jalan

6. Klik **Compute & save calibration**. Program menampilkan **Zone distance**, yaitu jarak antara garis masuk dan garis keluar menurut perhitungan program.

![Hasil kalibrasi](gambar/04d_kalibrasi_hasil.png)

Gambar 7.4 Kalibrasi tersimpan, dengan jarak zona hasil perhitungan

**Cara memastikan kalibrasi benar:** bandingkan *Zone distance* dengan jarak antara kedua garis bila diukur langsung di jalan. Keduanya harus hampir sama. Kalau berbeda jauh, kemungkinan **lebar dan panjang tertukar**. Ulangi langkah 5 dengan angka yang benar.

Setelah tersimpan, label kamera berubah menjadi **Calibrated**.

# 8. MEMANTAU KECEPATAN SECARA LANGSUNG

1. Di halaman **Cameras**, klik **Start monitoring** pada kamera kecepatan.
2. Buka menu **Live View**.

![Tayangan langsung kecepatan](gambar/05_live.png)

Gambar 8.1 Tayangan langsung pemantauan kecepatan

Yang terlihat di layar:

- **Kotak berwarna** di sekeliling setiap kendaraan, dengan nomor kendaraan dan jenisnya (*car* = mobil, *motorcycle* = sepeda motor).
- **Area jalan berwarna kuning**, **garis masuk** (biru), dan **garis keluar** (merah).
- **Angka kecepatan** muncul di samping kendaraan setelah ia melewati kedua garis. Angka dengan latar berbeda warna menandakan hasil yang **tidak wajar** (di luar 3–150 km/jam), misalnya karena kendaraan tertukar; hasil seperti ini tetap dicatat tapi tidak dihitung sebagai pelanggaran.
- Status pelanggar (**Overspeed**) dilihat di halaman **Speed Records** (Bab 9).
- Kolom **Recent detections** di sebelah kanan berisi kecepatan kendaraan terbaru. Kolom ini tetap diperbarui walaupun tayangan video tersendat.
- Tombol **Fullscreen** untuk memperbesar tayangan ke layar penuh.

Untuk berhenti, kembali ke halaman **Cameras** dan klik **Stop**.

# 9. MELIHAT DAN MENGUNDUH CATATAN KECEPATAN

Buka menu **Speed Records**.

![Daftar catatan kecepatan](gambar/06_catatan_kecepatan.png)

Gambar 9.1 Halaman *Speed records*

**Menyaring data.** Di bagian atas, pilih kamera, jenis kendaraan, rentang waktu (*From* – *To*), atau rentang kecepatan. Centang **Overspeed only** untuk menampilkan pelanggar saja.

**Membaca tabel.** Setiap baris adalah satu kendaraan:

| Kolom | Arti |
|---|---|
| ID | Nomor catatan |
| Camera | Kamera yang merekam |
| Date / Time | Tanggal dan jam kendaraan lewat |
| Class | Jenis kendaraan |
| Speed | Kecepatan / batas kecepatan, dalam km/jam |
| Status | **OK** = di bawah batas; **Overspeed** = melebihi batas |
| Snapshot | Foto bukti, hanya ada untuk pelanggar |

**Mengunduh.**

- **Export Excel**: mengunduh tabel sesuai saringan yang aktif, dalam format Excel.
- **Download snapshots (ZIP)**: mengunduh semua foto pelanggar sesuai saringan, dalam satu berkas ZIP.

**Menghapus.** **Delete** menghapus catatan sesuai saringan yang aktif. Sebelum menghapus, program menanyakan konfirmasi beserta jumlah data yang akan dihapus.

# 10. MEMANTAU PELANGGARAN HELM

Buka menu **Helmet Violations**.

![Pemantauan pelanggaran helm](gambar/07_helm.png)

Gambar 10.1 Halaman *Helmet violations*

1. Di kotak **Helmet cameras** sebelah kanan, klik **Start** pada gerbang yang ingin dipantau. Labelnya berubah menjadi **Running**.
2. Tayangan gerbang muncul di sebelah kiri. Garis kuning menunjukkan **area lajur** gerbang, yaitu area tempat motor diperiksa. Tunggu sekitar satu menit pada saat pertama dinyalakan, karena program perlu memuat "otak buatan" pemeriksa helm.
3. Setiap pelanggaran yang ditemukan muncul di tabel **Violations**, lengkap dengan foto kepala, lajur, waktu, dan peran (pengendara atau penumpang).

**Memeriksa temuan (wajib).** Setiap temuan berstatus **Pending** sampai diperiksa petugas. Buka foto buktinya, lalu tandai:

- klik **Confirm** bila orang tersebut memang tidak memakai helm (status menjadi **Confirmed**);
- klik **Reject** bila program keliru, misalnya helm berwarna gelap terbaca sebagai rambut (status menjadi **Rejected**).

Pemeriksaan ini tidak mengubah temuan asli program. Program hanya mencatat keputusan petugas.

**Lainnya.** Tabel bisa disaring menurut kamera, lajur, status pemeriksaan, dan waktu. Tombol **Export Excel** mengunduh tabel, dan **Delete** menghapus data sesuai saringan.

Hanya **satu kamera helm** yang bisa dipantau dalam satu waktu. Pemantauan helm dan pemantauan kecepatan bisa berjalan bersamaan.

# 11. MENGATUR LAMA PENYIMPANAN DATA

Buka menu **Settings**.

![Pengaturan](gambar/08_pengaturan.png)

Gambar 11.1 Halaman *Settings*

| Pengaturan | Arti | Bawaan |
|---|---|---|
| **Snapshot retention (days)** | Berapa hari foto bukti disimpan. Foto memuat wajah orang, jadi sebaiknya tidak disimpan terlalu lama | 30 hari |
| **Speed record retention (days)** | Berapa hari catatan kecepatan (tanpa foto) disimpan | 365 hari |

Ubah angkanya, lalu klik **Save**. Data yang lebih tua dari batas ini dihapus otomatis oleh program penghapus terjadwal yang dipasang pengelola sistem.

# 12. HAL YANG PERLU DIPERHATIKAN

1. **Hasil program adalah alat bantu, bukan bukti hukum.** Angka kecepatan adalah perkiraan berdasarkan gambar kamera, dan temuan helm wajib diperiksa petugas. Keputusan tindakan tetap di tangan petugas.
2. **Program tidak mengenali identitas orang.** Program tidak membaca wajah dan tidak membaca pelat nomor. Foto hanya disimpan sebagai bahan pemeriksaan petugas.
3. **Foto bukti memuat wajah orang.** Jangan menyebarkan foto di luar keperluan pemeriksaan, misalnya lewat grup percakapan.
4. **Ketelitian bergantung pada kalibrasi.** Bila kamera tersenggol atau digeser, ulangi kalibrasi (Bab 7).
5. **Cuaca dan cahaya berpengaruh.** Hujan deras, malam yang sangat gelap, atau lensa yang kotor bisa menurunkan ketelitian.
6. **Tanpa kartu grafis, pemeriksaan helm berjalan lambat.** Untuk pemantauan helm secara langsung, gunakan komputer dengan kartu grafis.

# 13. DAFTAR ISTILAH

| Istilah | Arti |
|---|---|
| CCTV | Kamera pengawas yang merekam terus-menerus |
| Kalibrasi | Mengukur jalan pada gambar kamera supaya program bisa mengubah ukuran gambar menjadi meter |
| Garis masuk / keluar | Dua garis di jalan; waktu tempuh kendaraan di antara keduanya dipakai untuk menghitung kecepatan |
| Zone distance | Jarak antara garis masuk dan garis keluar menurut perhitungan program |
| Overspeed | Melebihi batas kecepatan |
| Lajur (lane) | Area jalur di gerbang tempat motor diperiksa |
| Pending / Confirmed / Rejected | Belum diperiksa / dinyatakan benar oleh petugas / dinyatakan salah oleh petugas |
| RTSP | Cara kamera CCTV mengirim tayangan langsung lewat jaringan |
| Kecerdasan buatan | Program yang sudah dilatih mengenali benda di dalam gambar, misalnya kendaraan dan helm |
| Peramban (browser) | Aplikasi untuk membuka halaman internet, misalnya Google Chrome |
