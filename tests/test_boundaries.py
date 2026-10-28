# Hak Cipta (c) 2026 ZaiskyDNA (https://github.com/ZaiskyDNA). Seluruh hak dilindungi. Lihat LICENSE.
"""FR-23 boundary enforcement.

backend/app/api/ must never import vision/ (or the CV libraries vision/
wraps) directly -- only backend/app/services/ may bridge the two. And
vision/ must stay pure CV with zero web-framework dependencies, so it
stays importable and testable on its own (FR-23, PRD Section 18).

This test is written before backend/app/api/ exists. It passes
trivially until then and starts enforcing the boundary the moment API
code is added.
"""
import ast
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

API_DIR = REPO_ROOT / "backend" / "app" / "api"
VISION_DIR = REPO_ROOT / "vision"

# Every module vision/ wraps, not just "vision" itself -- an API route
# reaching past the vision/ package straight into cv2 or ultralytics
# would recreate the same coupling FR-23 forbids.
API_FORBIDDEN_ROOTS = {"vision", "ultralytics", "cv2", "supervision", "torch", "torchvision"}
VISION_FORBIDDEN_ROOTS = {"fastapi", "sqlalchemy", "starlette", "uvicorn"}

API_VIOLATION_MESSAGE = (
    "FR-23 VIOLATION: {file} imports {module}. The API layer must not "
    "import vision modules directly. Use backend/app/services/ as the bridge."
)
VISION_VIOLATION_MESSAGE = (
    "FR-23 VIOLATION: {file} imports {module}. vision/ must not import "
    "web-framework modules -- it has to stay importable with zero HTTP "
    "dependencies."
)


def _python_files(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(directory.rglob("*.py"))


def _imported_root_modules(file_path: Path) -> set[str]:
    """Return the top-level package name of every absolute import in the file."""
    tree = ast.parse(file_path.read_text(encoding="utf-8"), filename=str(file_path))
    roots: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                roots.add(alias.name.split(".")[0])
        elif isinstance(node, ast.ImportFrom):
            # level > 0 is a relative import (e.g. "from . import x") and
            # can only ever reach within the same package, so it can't be
            # a boundary violation.
            if node.level == 0 and node.module:
                roots.add(node.module.split(".")[0])
    return roots


class TestFR23Boundary(unittest.TestCase):
    def test_api_does_not_import_vision_stack(self) -> None:
        violations = []
        for file_path in _python_files(API_DIR):
            rel_path = file_path.relative_to(REPO_ROOT)
            for root in sorted(_imported_root_modules(file_path) & API_FORBIDDEN_ROOTS):
                violations.append(API_VIOLATION_MESSAGE.format(file=rel_path, module=root))

        self.assertEqual(violations, [], "\n" + "\n".join(violations))

    def test_vision_does_not_import_web_stack(self) -> None:
        violations = []
        for file_path in _python_files(VISION_DIR):
            rel_path = file_path.relative_to(REPO_ROOT)
            for root in sorted(_imported_root_modules(file_path) & VISION_FORBIDDEN_ROOTS):
                violations.append(VISION_VIOLATION_MESSAGE.format(file=rel_path, module=root))

        self.assertEqual(violations, [], "\n" + "\n".join(violations))


if __name__ == "__main__":
    unittest.main()
