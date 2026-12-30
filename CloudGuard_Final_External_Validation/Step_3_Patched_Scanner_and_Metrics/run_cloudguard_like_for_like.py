#!/usr/bin/env python3
"""Run CloudGuard v2.4.0 on the exact 199 non-crashing files (excluding CFX013) for like-for-like timing."""
import csv
import sys
import time
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from Step_3_Patched_Scanner_and_Metrics.engine import scan_configuration, ENGINE_VERSION

MANIFEST = BASE / "Step_1_Independent_Dataset" / "source_manifest_sha256.csv"


def main():
    try:
        import hcl2  # noqa: F401
        parser_mode = "python-hcl2"
    except ImportError:
        parser_mode = "_parse_hcl_subset"

    rows = [
        r for r in csv.DictReader(MANIFEST.open(encoding="utf-8-sig"))
        if r["file_id"].strip() != "CFX013"
    ]
    sources = []
    for r in rows:
        fpath = (BASE / "Step_1_Independent_Dataset" / r["local_path"].strip()).resolve()
        read_path = Path("\\\\?\\" + str(fpath)) if sys.platform == "win32" else fpath
        sources.append((fpath.name, read_path.read_text(encoding="utf-8", errors="replace")))

    t0 = time.perf_counter()
    for name, text in sources:
        scan_configuration(text, name)
    elapsed = time.perf_counter() - t0
    print(f"CloudGuard v{ENGINE_VERSION} ({parser_mode}, {len(sources)} files): {elapsed:.3f}s")


if __name__ == "__main__":
    main()
