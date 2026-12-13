"""Portable, checksummed snapshots for local research state and CI hand-off."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import zipfile
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath

DEFAULT_INCLUDE = (
    "data/raw",
    "data/processed",
    "data/historical",
    "data/reports",
    "data/database",
    "data/persistence",
    "dashboard/data",
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def create_snapshot(root: str | Path, output: str | Path,
                    include: Iterable[str] = DEFAULT_INCLUDE) -> dict:
    root, output = Path(root).resolve(), Path(output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    files = []
    for relative in include:
        base = (root / relative).resolve()
        if root not in base.parents and base != root:
            raise ValueError(f"Snapshot path escapes project root: {relative}")
        if base.is_file():
            candidates = [base]
        elif base.exists():
            candidates = sorted(p for p in base.rglob("*") if p.is_file())
        else:
            candidates = []
        for path in candidates:
            if path == output or output in path.parents:
                continue
            rel = path.relative_to(root).as_posix()
            files.append({"path": rel, "size_bytes": path.stat().st_size,
                          "sha256": _sha256(path)})
    manifest = {
        "snapshot_schema": "1.0.0",
        "created_at_utc": datetime.now(UTC).isoformat(),
        "project": "NSE-Equity-Research",
        "files": files,
        "file_count": len(files),
        "total_size_bytes": sum(item["size_bytes"] for item in files),
        "persistence_notice": "Portable snapshot only; remote durability depends on where this archive is stored.",
    }
    fd, temporary_name = tempfile.mkstemp(prefix=f".{output.name}.", suffix=".tmp", dir=output.parent)
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        with zipfile.ZipFile(temporary, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for item in files:
                archive.write(root / item["path"], item["path"])
            archive.writestr("SNAPSHOT_MANIFEST.json", json.dumps(manifest, indent=2))
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    return manifest


def verify_snapshot(archive_path: str | Path) -> dict:
    with zipfile.ZipFile(archive_path, "r") as archive:
        names = set(archive.namelist())
        if "SNAPSHOT_MANIFEST.json" not in names:
            raise ValueError("Snapshot manifest is missing")
        manifest = json.loads(archive.read("SNAPSHOT_MANIFEST.json"))
        errors = []
        for item in manifest.get("files", []):
            name = item["path"]
            if name not in names:
                errors.append(f"missing:{name}")
                continue
            content = archive.read(name)
            digest = hashlib.sha256(content).hexdigest()
            if digest != item["sha256"]:
                errors.append(f"checksum_mismatch:{name}")
            if len(content) != item["size_bytes"]:
                errors.append(f"size_mismatch:{name}")
        if errors:
            raise ValueError("Snapshot verification failed: " + ", ".join(errors))
        return {"valid": True, "file_count": manifest.get("file_count", 0),
                "total_size_bytes": manifest.get("total_size_bytes", 0),
                "created_at_utc": manifest.get("created_at_utc")}


def restore_snapshot(archive_path: str | Path, root: str | Path) -> dict:
    verification = verify_snapshot(archive_path)
    root = Path(root).resolve()
    restored = []
    with zipfile.ZipFile(archive_path, "r") as archive:
        manifest = json.loads(archive.read("SNAPSHOT_MANIFEST.json"))
        for item in manifest.get("files", []):
            relative = PurePosixPath(item["path"])
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError(f"Unsafe path in snapshot: {item['path']}")
            destination = (root / Path(*relative.parts)).resolve()
            if root not in destination.parents:
                raise ValueError(f"Restore path escapes project root: {item['path']}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            fd, temp_name = tempfile.mkstemp(prefix=f".{destination.name}.", dir=destination.parent)
            os.close(fd)
            temp = Path(temp_name)
            try:
                temp.write_bytes(archive.read(item["path"]))
                temp.replace(destination)
            finally:
                temp.unlink(missing_ok=True)
            restored.append(item["path"])
    return {**verification, "restored_files": restored}
