# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""Build the two PDFs for the copyright (HKI) application of the program:

    docs/hak_cipta/manual_book.pdf   user guide (from manual_book.md)
    docs/hak_cipta/source_code.pdf   core source code with plain-language notes

DJKI asks for "cover, program, dan manual penggunaan program" as PDF, max 20 MB.
The source-code listing is generated from the files themselves, so it can never
drift from the program. Speed and helmet enforcement only.

    .venv/bin/python docs/hak_cipta/build_hki.py

Needs: ~/.claude/skills/gstack/make-pdf (markdown -> HTML) and google-chrome
(HTML -> PDF), same toolchain as docs/build_proposal_pdf.sh.
"""
import ast
import html
import io
import tokenize
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
MAKE_PDF = Path.home() / ".claude/skills/gstack/make-pdf/dist/pdf"
MAX_BYTES = 20 * 1024 * 1024
REPO_URL = "https://github.com/ZaiskyDNA/smart-cctv-monitor"

# (file, plain-language description). Order = the order a reader meets them.
CORE_FILES = [
    ("Bagian A — Pengaturan", [
        ("vision/config.py", "Semua angka pengaturan di satu tempat: jenis kendaraan yang dikenali, ambang keyakinan, ukuran gambar untuk kecerdasan buatan, batas kecepatan wajar, dan ambang pemeriksaan helm."),
    ]),
    ("Bagian B — Penegakan batas kecepatan", [
        ("vision/detection/detector.py", "Mengenali mobil dan sepeda motor di dalam satu gambar memakai kecerdasan buatan YOLO."),
        ("vision/tracking/tracker.py", "Mengikuti setiap kendaraan dari gambar ke gambar dan memberinya nomor tetap. Juga menentukan titik roda menyentuh jalan, yang dipakai untuk mengukur posisi."),
        ("vision/calibration/homography.py", "Kalibrasi: mengubah posisi di gambar (piksel) menjadi posisi di jalan (meter) dari empat titik yang diklik petugas, lalu menghitung jarak antara garis masuk dan garis keluar."),
        ("vision/speed/line_crossing.py", "Inti perhitungan kecepatan: mendeteksi saat kendaraan melewati garis masuk dan garis keluar, lalu menghitung kecepatan = jarak ÷ waktu."),
        ("vision/video/resize.py", "Menyesuaikan ukuran gambar kamera dengan ukuran gambar saat kalibrasi."),
        ("backend/app/services/calibration_service.py", "Memeriksa apakah empat titik kalibrasi yang diklik petugas masuk akal sebelum disimpan."),
        ("backend/app/services/snapshot_service.py", "Menyimpan foto bukti pelanggar kecepatan dan menghapusnya setelah masa simpan habis."),
    ]),
    ("Bagian C — Penegakan penggunaan helm", [
        ("vision/helmet/zones.py", "Area lajur di gerbang. Hanya sepeda motor di dalam area ini yang diperiksa."),
        ("vision/helmet/associate.py", "Memasangkan setiap kepala dengan orangnya, dan orang dengan sepeda motornya, termasuk penumpang yang dibonceng. Pejalan kaki tidak ikut terpasang."),
        ("vision/helmet/detector.py", "Inti pemeriksaan helm: mengumpulkan pengamatan setiap pengendara selama melewati gerbang, lalu memutuskan \"tanpa helm\" lewat suara terbanyak dari banyak gambar."),
        ("backend/app/services/helmet_evidence_service.py", "Menyimpan tiga foto bukti per pelanggaran helm dan menghapusnya setelah masa simpan habis."),
    ]),
    ("Bagian D — Menjalankan pemantauan", [
        ("backend/app/services/worker.py", "Menjalankan pemantauan kecepatan tanpa henti di latar belakang: membaca kamera, menjalankan deteksi → pelacakan → hitung kecepatan, menyimpan catatan, dan menyiapkan tayangan langsung."),
        ("backend/app/services/helmet_worker.py", "Menjalankan pemantauan helm di latar belakang dengan cara yang sama, untuk kamera gerbang."),
    ]),
]

def _docstring_lines(tree) -> tuple[set[int], dict[int, str]]:
    """Lines holding docstrings, and -- for a class/function whose body was
    only a docstring -- the line to put `pass` on so it stays valid Python."""
    lines, placeholder = set(), {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                lines.update(range(first.lineno, first.end_lineno + 1))
                if len(node.body) == 1 and not isinstance(node, ast.Module):
                    placeholder[first.lineno] = " " * first.col_offset + "pass"
    return lines, placeholder

def code_only(src: str) -> str:
    """The program's statements without comments and docstrings.

    The PDF must stand on its own; the comments in the repository point at
    other project documents (design notes, requirement IDs), so they are left
    out and each file gets a plain-language description instead. Statements
    are not touched -- verified below by comparing syntax trees.
    """
    tree = ast.parse(src)
    drop, placeholder = _docstring_lines(tree)
    lines = src.split("\n")
    for tok in tokenize.generate_tokens(io.StringIO(src).readline):
        if tok.type == tokenize.COMMENT:
            row, col = tok.start
            lines[row - 1] = lines[row - 1][:col].rstrip()
    kept, blank = [], 0
    for i, line in enumerate(lines, 1):
        if i in placeholder:
            kept.append(placeholder[i]); blank = 0
            continue
        if i in drop:
            continue
        if not line.strip():
            blank += 1
            if blank > 1 or not kept:
                continue
        else:
            blank = 0
        kept.append(line)
    out = "\n".join(kept).strip("\n") + "\n"
    _strip = lambda t: ast.dump(_without_docstrings(t))
    assert _strip(ast.parse(out)) == _strip(ast.parse(src)), "code changed while removing comments"
    return out

def _without_docstrings(tree):
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) and isinstance(first.value.value, str):
                node.body = node.body[1:] or [ast.Pass()]
    return tree

def section_md() -> str:
    """Markdown for the source-code PDF: intro, file index, then each file."""
    out = []
    n = 0
    index = []
    body = []
    for part, files in CORE_FILES:
        index.append(f"\n**{part}**\n")
        body.append(f"\n<h1 class=\"part\">{html.escape(part.upper())}</h1>\n")
        for rel, desc in files:
            n += 1
            src = code_only((REPO / rel).read_text(encoding="utf-8"))
            lines = src.count("\n") + 1
            index.append(f"{n}. `{rel}` — {lines} baris")
            body.append(f"\n<h2 class=\"fh\">{n}. {html.escape(rel)}</h2>\n<p class=\"fdesc\"><b>Fungsi:</b> {html.escape(desc)}</p>\n")
            numbered = "\n".join(f"{i:>4}  {html.escape(line)}" for i, line in enumerate(src.rstrip("\n").split("\n"), 1))
            body.append(f"<pre class=\"code\">{numbered}</pre>\n")
    total = sum(code_only((REPO / rel).read_text(encoding="utf-8")).count("\n") for _, fs in CORE_FILES for rel, _ in fs)
    return "<div class=\"idx\">\n\n" + "\n".join(out + index) + f"\n\nTotal: {n} berkas, {total} baris kode.\n\n</div>\n" + "\n".join(body), n, total

COVER = """<section class="cover">
<p class="cover-kind">{kind}</p>
<p class="cover-title">SMART CCTV MONITOR</p>
<p class="cover-sub">Sistem Pemantau Pelanggaran Batas Kecepatan Kendaraan<br>dan Pelanggaran Penggunaan Helm Berbasis Kamera CCTV</p>
<p class="cover-label">Pencipta</p>
<p class="cover-name">Muhammad Zakiyyuddin Abdul Adhiim<br>Garjita Adicandra</p>
<p class="cover-label">Pemegang Hak Cipta</p>
<p class="cover-name">Muhammad Zakiyyuddin Abdul Adhiim<br>Garjita Adicandra</p>
<p class="cover-year">2026</p>
{repo}</section>
"""

def source_md() -> str:
    listing, n, total = section_md()
    intro = f"""# PENGANTAR

Dokumen ini memuat **kode sumber inti** program komputer *Smart CCTV Monitor*, yaitu bagian
yang menjalankan dua fungsi utama:

1. **penegakan batas kecepatan**: mengenali kendaraan, mengikutinya, dan menghitung kecepatannya; dan
2. **penegakan penggunaan helm**: mengenali pengendara sepeda motor tanpa helm di gerbang.

Seluruh kode sumber program disimpan di repositori GitHub berikut.

<p class="repo-line"><code>{REPO_URL}</code></p>

Kode ditulis dalam bahasa pemrograman **Python**. Setiap berkas diawali penjelasan singkat
fungsinya dalam bahasa sehari-hari, lalu isi kodenya. Angka di sebelah kiri adalah nomor baris.
Yang dimuat adalah **perintah-perintah program** itu sendiri; catatan teknis untuk pemrogram
tidak dimuat, karena penjelasannya sudah diberikan dalam bahasa sehari-hari di awal setiap berkas.

## Gambaran alur kerja

| Langkah | Kecepatan | Helm |
|---|---|---|
| 1. Ambil gambar dari kamera | `worker.py` | `helmet_worker.py` |
| 2. Kenali benda di gambar | `detector.py` (mobil, motor) | `helmet/detector.py` (helm, tanpa helm, pengendara, motor) |
| 3. Ikuti dari gambar ke gambar | `tracker.py` | `helmet/detector.py` |
| 4. Ubah ke ukuran nyata / area | `homography.py` (piksel → meter) | `zones.py` (area lajur gerbang) |
| 5. Putuskan pelanggaran | `line_crossing.py` (jarak ÷ waktu) | `associate.py` + suara terbanyak |
| 6. Simpan bukti | `snapshot_service.py` | `helmet_evidence_service.py` |

## Komponen pihak ketiga (bukan bagian ciptaan)

Program memakai pustaka sumber terbuka milik pihak lain, antara lain **Ultralytics YOLO**
(kecerdasan buatan pengenal benda), **OpenCV** (pengolahan gambar), **NumPy**, **FastAPI**,
dan **SQLAlchemy**. Pustaka tersebut **bukan** bagian dari ciptaan ini dan tidak dimuat dalam
dokumen ini. Di dalam kode, pustaka tersebut terlihat pada baris yang diawali `import` atau
`from`. Model kecerdasan buatan untuk kecepatan memakai bobot siap pakai (COCO), sedangkan
model helm dilatih terpisah dan tidak dimuat di sini.

# DAFTAR BERKAS
"""
    repo = f'<p class="cover-repo">Repositori kode sumber:<br><code>{REPO_URL}</code></p>\n'
    return COVER.format(kind="KODE SUMBER (SOURCE CODE) PROGRAM KOMPUTER", repo=repo) + "\n" + intro + listing

CSS = """<style>
@page { size: A4; margin: 2.5cm 2cm 2.5cm 2.5cm;
  @top-center { content: none; }
  @bottom-center { content: counter(page); font-family: "Times New Roman","Liberation Serif",serif; font-size: 11pt; color:#000; } }
@page :first { @bottom-center { content: none; } }
body, h1, h2, h3, p, li, td, th, a { font-family: "Times New Roman","Liberation Serif",Times,serif !important; color:#000; }
body { font-size: 12pt; line-height: 1.5; }
p, li { text-align: justify; }
section.cover { text-align: center; page-break-after: always; break-after: page; padding-top: 3.2cm; }
.cover p { text-align: center !important; margin: 0; }
.cover-kind { font-size: 13pt; font-weight: bold; letter-spacing: .04em; margin-bottom: 1.2cm !important; }
.cover-title { font-size: 26pt; font-weight: bold; margin-bottom: .5cm !important; }
.cover-sub { font-size: 13pt; margin-bottom: 3.2cm !important; }
.cover-label { font-size: 12pt; font-weight: bold; margin-top: .9cm !important; }
.cover-name { font-size: 12pt; }
.cover-year { font-size: 13pt; font-weight: bold; margin-top: 3cm !important; }
.cover-repo { font-size: 11pt; margin-top: 1cm !important; }
.repo-line { text-align: center !important; }
h1 { font-size: 14pt; text-align: center; margin: 0 0 18pt; letter-spacing: 0; break-before: page; }
h2 { font-size: 12.5pt; margin: 16pt 0 6pt; letter-spacing: 0; break-after: avoid; }
h1, h2, h3 { text-transform: none; }
hr { display: none; }
img { display: block; max-width: 100%; max-height: 12.5cm; margin: 8pt auto 2pt; border: .75pt solid #888; }
p:has(> img) + p { text-align: center; font-style: italic; font-size: 10.5pt; margin-top: 2pt; }
blockquote { border-left: 2.5pt solid #555; margin: 8pt 0; padding: 4pt 10pt; background: #f3f3f3; font-style: normal; }
table { font-size: 11pt; line-height: 1.3; width: 100%; border-collapse: collapse; margin: 6pt 0 12pt; }
th, td { border: .75pt solid #000 !important; padding: 3pt 5pt !important; vertical-align: top; text-align: left !important; }
th { background: #e6e6e6; font-weight: bold; }
tr { break-inside: avoid; }
code { font-family: "DejaVu Sans Mono", monospace !important; font-size: 10pt; background: none !important; }
.toc ol { line-height: 1.9; }
.fdesc { background: #f3f3f3; border-left: 2.5pt solid #01416B; padding: 4pt 8pt; text-align: left; break-inside: avoid; }
h2.fh { margin-top: 14pt; }
h1.part { break-before: page; }
.idx { break-inside: avoid; }
pre.code { font-family: "DejaVu Sans Mono","Liberation Mono",monospace !important; font-size: 7.6pt; line-height: 1.28;
  white-space: pre-wrap; word-break: break-all; border: .5pt solid #999; padding: 5pt 6pt; background: #fbfbfb;
  margin: 4pt 0 10pt; break-inside: auto !important; page-break-inside: auto !important; overflow: visible !important; }
</style></head>"""

def render(md: Path, pdf: Path) -> None:
    with tempfile.NamedTemporaryFile(suffix=".html", delete=False, dir=md.parent) as tmp:
        html_path = Path(tmp.name)
    try:
        subprocess.run([str(MAKE_PDF), "generate", "--page-size", "a4", "--no-confidential", "--no-chapter-breaks",
                        "--title", "Smart CCTV Monitor", str(md), str(html_path), "--to", "html", "--quiet"],
                       check=True, stdout=subprocess.DEVNULL)
        s = html_path.read_text(encoding="utf-8").replace("</head>", CSS, 1)
        html_path.write_text(s, encoding="utf-8")
        subprocess.run(["google-chrome", "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={pdf}", f"file://{html_path}"], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    finally:
        html_path.unlink(missing_ok=True)
    size = pdf.stat().st_size
    pages = re.search(r"Pages:\s+(\d+)", subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout)
    print(f"{pdf.relative_to(REPO)}: {pages.group(1) if pages else '?'} halaman, {size / 1e6:.1f} MB")
    if size > MAX_BYTES:
        sys.exit(f"{pdf.name} lebih dari 20 MB, batas DJKI")

def main() -> None:
    render(HERE / "manual_book.md", HERE / "manual_book.pdf")
    src_md = HERE / "_source_code.md"
    src_md.write_text(source_md(), encoding="utf-8")
    try:
        render(src_md, HERE / "source_code.pdf")
    finally:
        src_md.unlink(missing_ok=True)

if __name__ == "__main__":
    main()
