"""Create and verify the final RVCE Campus Assistant Deployment Handoff ZIP."""
from __future__ import annotations

import os
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parent.parent
HANDOFF_DIR = ROOT / "deployment_handoff"
ZIP_OUTPUT = ROOT / "RVCE_Campus_Assistant_Deployment_Handoff.zip"

def create_zip():
    print(f"Creating ZIP archive: {ZIP_OUTPUT.name}...")
    if ZIP_OUTPUT.exists():
        ZIP_OUTPUT.unlink()

    with zipfile.ZipFile(ZIP_OUTPUT, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        # Add all files in deployment_handoff
        for file_path in sorted(HANDOFF_DIR.rglob("*")):
            if file_path.is_file():
                arcname = file_path.relative_to(ROOT).as_posix()
                zf.write(file_path, arcname)
                print(f"  Added: {arcname}")

        # Add top-level reports
        for top_file in [
            "DEPLOYMENT_HANDOFF_REPORT.md",
            "LOCAL_ASSET_INVENTORY.md",
            "MODEL_SETUP.md",
            "DVC_REMOTE_SETUP.md",
            "QDRANT_RESTORE.md",
        ]:
            src = ROOT / top_file
            if src.exists():
                zf.write(src, top_file)
                print(f"  Added: {top_file}")

    # Verify ZIP integrity
    print("\nVerifying ZIP archive integrity...")
    with zipfile.ZipFile(ZIP_OUTPUT, "r") as zf:
        bad_file = zf.testzip()
        if bad_file:
            print(f"ERROR: Corrupted file detected in archive: {bad_file}")
            sys.exit(1)
        
        infolist = zf.infolist()
        total_uncompressed = sum(info.file_size for info in infolist)
        total_compressed = sum(info.compress_size for info in infolist)
        actual_size = ZIP_OUTPUT.stat().st_size

    print("\n" + "=" * 60)
    print("ZIP ARCHIVE CREATION & VERIFICATION SUCCESSFUL")
    print(f"Archive Path: {ZIP_OUTPUT}")
    print(f"Total Member Files: {len(infolist)}")
    print(f"Uncompressed Content Size: {total_uncompressed / (1024*1024):.2f} MB")
    print(f"Final Compressed ZIP Size: {actual_size / (1024*1024):.2f} MB ({actual_size:,} bytes)")
    print(f"Compression Ratio: {(1 - actual_size / total_uncompressed) * 100:.1f}% space saved")
    print("=" * 60)

if __name__ == "__main__":
    create_zip()
