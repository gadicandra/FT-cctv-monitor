# Pemberitahuan Komponen Pihak Ketiga

Hak cipta atas karya asli proyek ini (kode di `backend/`, `vision/`,
`frontend/`, `scripts/`, `tests/`, dokumentasi) ada pada Pencipta -- lihat
`LICENSE`. Proyek ini **memakai** pustaka pihak ketiga berikut; hak cipta dan
lisensinya tetap milik masing-masing pemegangnya dan **tidak** diklaim sebagai
ciptaan proyek ini.

Lisensi di bawah dibaca dari metadata paket yang terpasang di `.venv`
(versi sesuai `pyproject.toml`), bukan ditulis dari ingatan.

| Komponen | Versi | Lisensi |
|---|---|---|
| ultralytics (YOLO11, ByteTrack wrapper) | 8.4.138 | **AGPL-3.0** |
| opencv-python | 5.0.0.93 | Apache-2.0 |
| supervision | 0.30.1 | MIT |
| numpy | 2.5.2 | BSD-3-Clause (dan lisensi permisif bawaan lain) |
| torch | 2.14.0 | BSD-3-Clause / Apache-2.0 (lihat paketnya) |
| torchvision | 0.29.0 | BSD |
| fastapi | 0.115.14 | MIT |
| uvicorn | 0.34.3 | BSD-3-Clause |
| SQLAlchemy | 2.0.38 | MIT |
| alembic | 1.14.1 | MIT |
| argon2-cffi | 25.1.0 | MIT |
| IBM Plex Sans / Mono (Google Fonts, dimuat dari CDN) | -- | SIL OFL 1.1 |

Bobot model `models/yolo11n.pt` (COCO pretrained, dari Ultralytics) tidak
disertakan di repositori dan tidak diklaim sebagai ciptaan proyek ini.

## Catatan penting: AGPL-3.0 (Ultralytics)

Ultralytics YOLO, yang dipakai untuk deteksi kendaraan dan sebagai dasar model helm
`helm-v1`, berlisensi **AGPL-3.0**. Menurut Ultralytics, model yang dilatih dengan
Ultralytics termasuk dalam lisensi tersebut, dan perangkat lunak yang memakainya juga
harus dirilis dengan AGPL-3.0 beserta kode lengkapnya, **kecuali** pemakai memiliki
Enterprise License dari Ultralytics (<https://www.ultralytics.com/license>).

Proyek ini memilih **"seluruh hak dilindungi"** untuk karya aslinya (lihat `LICENSE`)
dan menyimpan model `helm-v1` di repositori privat. Pilihan itu **belum** memenuhi
ketentuan Ultralytics. Sebelum perangkat lunak ini dipakai di luar pengembangan,
diberikan atau dilayankan ke pihak lain, atau dilisensikan secara komersial, salah
satu hal berikut harus diselesaikan:

1. memperoleh Enterprise License dari Ultralytics; atau
2. mengganti detektor dengan model berlisensi permisif; atau
3. merilis perangkat lunak ini dengan AGPL-3.0.

Pendaftaran hak cipta atas karya asli tidak menghapus kewajiban lisensi komponen ini,
dan pemegang hak cipta karya asli hanya dapat menegakkan haknya atas bagian yang
merupakan ciptaannya sendiri.
