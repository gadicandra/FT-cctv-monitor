# Hak Cipta (c) 2026 Muhammad Zakiyyuddin Abdul Adhiim dan Garjita Adicandra. Seluruh hak dilindungi. Lihat LICENSE.
"""Download YOLO11n pretrained weights into models/.

Passes the destination explicitly rather than a bare "yolo11n.pt", which
would let Ultralytics download into the current working directory instead
(model weights are not committed).
"""
import argparse
from pathlib import Path

from ultralytics import YOLO

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT = REPO_ROOT / "models" / "yolo11n.pt"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT,
        help=f"Where to save the weights file (default: {DEFAULT_OUTPUT})",
    )
    args = parser.parse_args()

    args.output.parent.mkdir(parents=True, exist_ok=True)
    YOLO(str(args.output))
    print(f"Saved weights to {args.output}")


if __name__ == "__main__":
    main()
