# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Upload large files (camera exports) to DISKA over WebDAV, in chunks.

Uses the same DISKA_* settings in .env as the batch runner. Each file goes
up in 50 MB chunks (Nextcloud chunked upload v2), each chunk retried on a
dropped connection. If a run still fails, run the same command again: the
chunks already on DISKA are skipped. A file already on DISKA with the same
name and size is skipped.

    python scripts/upload_diska.py "/path/Portal Keluar ... .mp4"
    python scripts/upload_diska.py ~/Videos/exports/*.mp4
    python scripts/upload_diska.py video.mp4 --dest "AmbassadorSHE/Penangkapan Kecepatan/Video CCTV"

Default destination: DISKA_INPUT_DIR (the folder the batch runner reads).
"""
import argparse
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from backend.app.services.diska_client import DiskaClient, DiskaConfig, DiskaError  # noqa: E402  (also loads .env)

def gb(n: int | None) -> str:
    return "tidak dibatasi / tidak diketahui" if n is None else f"{n / 1e9:,.2f} GB"

def info(client: DiskaClient, dest: str, clean: bool) -> int:
    try:
        print(f"Sisa kuota akun ini      : {gb(client.free_bytes())}")
        print(f"Sisa ruang folder tujuan : {gb(client.free_bytes(dest))}   ({dest})")
        pending = client.pending_uploads()
        print(f"Upload belum selesai     : {len(pending)} ({sum(b for _, b in pending) / 1e9:,.2f} GB memakai kuota akun ini)")
        for name, held in pending:
            if clean:
                client.delete_upload(name)
            print(f"   {name}  {held / 1e6:,.0f} MB" + ("  -> dihapus" if clean else ""))
    except DiskaError as e:
        print(f"GAGAL: {e}")
        return 1
    return 0

def usage(client: DiskaClient, folder: str) -> int:
    try:
        rows = client.folder_usage(folder)
    except DiskaError as e:
        print(f"GAGAL: {e}")
        return 1
    top = next((r for r in rows if r[0] == folder), None)
    subs = sorted((r for r in rows if r[0] != folder), key=lambda r: -r[1])
    if top:
        print(f"{folder}: berisi {top[1] / 1e9:,.2f} GB, sisa ruang {gb(top[2])}")
    for name, size, _ in subs:
        print(f"   {size / 1e9:8,.2f} GB  {name[len(folder):].strip('/')}")
    return 0

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("files", nargs="*", type=Path)
    parser.add_argument("--info", action="store_true", help="show free space and unfinished uploads, upload nothing")
    parser.add_argument("--usage", metavar="FOLDER", help="show how much each subfolder of FOLDER holds, upload nothing")
    parser.add_argument("--clean", action="store_true", help="delete unfinished uploads (frees this account's quota)")
    parser.add_argument("--dest", help="DISKA folder (default: DISKA_INPUT_DIR)")
    parser.add_argument("--chunk-mb", type=int, default=50, help="chunk size in MB, 5-5000 (default 50)")
    args = parser.parse_args()
    if not 5 <= args.chunk_mb <= 5000:
        parser.error("--chunk-mb must be between 5 and 5000 (Nextcloud limit)")

    try:
        client = DiskaClient(DiskaConfig.from_env())
    except DiskaError as e:
        sys.exit(str(e))
    dest = args.dest or client.config.input_dir
    if args.usage:
        sys.exit(usage(client, args.usage.strip("/")))
    if args.info or args.clean:
        sys.exit(info(client, dest, args.clean))
    if not args.files:
        parser.error("give at least one file, or --info / --clean")
    print(f"Tujuan DISKA: {dest}")

    failed = 0
    for path in args.files:
        if not path.is_file():
            print(f"-> {path}: bukan berkas, dilewati")
            failed += 1
            continue
        print(f"-> {path.name} ({path.stat().st_size / 1e6:,.0f} MB)")
        t0 = time.monotonic()

        def show(done: int, total: int) -> None:
            rate = done / 1e6 / max(time.monotonic() - t0, 1e-3)
            print(f"\r   {done * 100 / max(total, 1):5.1f}%  {done / 1e6:,.0f}/{total / 1e6:,.0f} MB  {rate:.1f} MB/s",
                  end="", flush=True)

        try:
            sent = client.upload_file(path, dest, args.chunk_mb * 1024 * 1024, show)
            print(f"\n   selesai ({time.monotonic() - t0:.0f} s)" if sent else "   sudah ada di DISKA (ukuran sama), dilewati")
        except DiskaError as e:
            failed += 1
            print(f"\n   GAGAL: {e}\n   Jalankan perintah yang sama lagi untuk melanjutkan.")
        except KeyboardInterrupt:
            sys.exit("\n   Dihentikan. Jalankan perintah yang sama lagi untuk melanjutkan.")
    sys.exit(1 if failed else 0)

if __name__ == "__main__":
    main()
