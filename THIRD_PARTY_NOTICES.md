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

Ultralytics berlisensi AGPL-3.0. Untuk penggunaan internal kampus, ini sudah
merupakan risiko lisensi yang perlu diperhatikan. Bila perangkat lunak ini nanti
diberikan/dilayankan ke pihak lain di luar institusi, atau dilisensikan
secara komersial, kewajiban AGPL (termasuk ketentuan penggunaan lewat
jaringan) harus diselesaikan lebih dulu: lisensi komersial Ultralytics atau
penggantian detektor dengan model berlisensi permisif. Ini juga memengaruhi
lisensi apa yang boleh dipilih untuk kode ini bila dirilis publik. Pendaftaran
hak cipta atas karya asli tidak mengubah kewajiban lisensi komponen ini.
