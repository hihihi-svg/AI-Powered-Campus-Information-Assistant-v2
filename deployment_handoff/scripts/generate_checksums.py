"""Generate and verify SHA-256 checksums for all files in deployment_handoff."""
from __future__ import annotations

import argparse
import hashlib
from pathlib import Path
import sys

def sha256_file(filepath: Path) -> str:
    h = hashlib.sha256()
    with open(filepath, "rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()

def generate_checksums(base_dir: Path) -> Path:
    out_file = base_dir / "checksums" / "SHA256SUMS.txt"
    out_file.parent.mkdir(parents=True, exist_ok=True)

    print(f"Scanning files in {base_dir} to compute SHA-256 checksums...")
    checksum_lines = []

    for file_path in sorted(base_dir.rglob("*")):
        if file_path.is_file():
            # Skip checksums file itself
            if file_path.name == "SHA256SUMS.txt":
                continue
            # Skip any temporary files
            if file_path.name.startswith(".") or file_path.name.endswith(".pyc"):
                continue

            rel_path = file_path.relative_to(base_dir).as_posix()
            digest = sha256_file(file_path)
            checksum_lines.append(f"{digest}  {rel_path}\n")
            print(f"  {digest[:12]}...  {rel_path}")

    with open(out_file, "w", encoding="utf-8") as f:
        f.writelines(checksum_lines)

    print(f"\nSaved {len(checksum_lines)} file checksums to {out_file}")
    return out_file

def verify_checksums(base_dir: Path) -> int:
    sum_file = base_dir / "checksums" / "SHA256SUMS.txt"
    if not sum_file.exists():
        print(f"ERROR: Checksums file not found at {sum_file}")
        return 1

    print(f"Verifying checksums from {sum_file}...")
    mismatches = []
    missing = []
    total = 0

    with open(sum_file, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split(maxsplit=1)
            if len(parts) != 2:
                continue
            expected_hash, rel_path = parts
            target_path = base_dir / rel_path

            total += 1
            if not target_path.exists():
                missing.append(rel_path)
                print(f"[MISSING] {rel_path}")
                continue

            actual_hash = sha256_file(target_path)
            if actual_hash.lower() != expected_hash.lower():
                mismatches.append((rel_path, expected_hash, actual_hash))
                print(f"[FAILED]  {rel_path}")
            else:
                print(f"[OK]      {rel_path}")

    print("-" * 60)
    print(f"Verified {total} files: {total - len(mismatches) - len(missing)} OK, {len(mismatches)} Failed, {len(missing)} Missing.")
    if mismatches or missing:
        return 1
    return 0

def main():
    parser = argparse.ArgumentParser(description="Generate or verify SHA-256 checksums.")
    parser.add_argument("--verify", action="store_true", help="Verify existing checksums file")
    parser.add_argument("--dir", type=str, default=None, help="Base directory (defaults to deployment_handoff)")
    args = parser.parse_args()

    base_dir = Path(args.dir).resolve() if args.dir else Path(__file__).resolve().parent.parent
    if args.verify:
        sys.exit(verify_checksums(base_dir))
    else:
        generate_checksums(base_dir)

if __name__ == "__main__":
    main()
