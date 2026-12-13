import json
import zipfile

import pytest

from nse_equity_research.common.snapshots import create_snapshot, restore_snapshot, verify_snapshot


def test_snapshot_round_trip_and_manifest(tmp_path):
    root = tmp_path / "project"
    (root / "data/reports").mkdir(parents=True)
    (root / "data/reports/result.csv").write_text("ticker,score\nABC.NS,10\n")
    archive = tmp_path / "state.zip"
    manifest = create_snapshot(root, archive, include=("data/reports",))
    assert manifest["file_count"] == 1
    assert verify_snapshot(archive)["valid"] is True
    (root / "data/reports/result.csv").unlink()
    restored = restore_snapshot(archive, root)
    assert restored["restored_files"] == ["data/reports/result.csv"]
    assert (root / "data/reports/result.csv").read_text().endswith("ABC.NS,10\n")


def test_snapshot_detects_corruption(tmp_path):
    root = tmp_path / "project"
    (root / "reports").mkdir(parents=True)
    (root / "reports/a.txt").write_text("original")
    archive = tmp_path / "state.zip"
    create_snapshot(root, archive, include=("reports",))
    corrupt = tmp_path / "corrupt.zip"
    with zipfile.ZipFile(archive) as source, zipfile.ZipFile(corrupt, "w") as target:
        for name in source.namelist():
            data = source.read(name)
            if name == "reports/a.txt":
                data = b"tampered"
            target.writestr(name, data)
    with pytest.raises(ValueError, match="checksum_mismatch"):
        verify_snapshot(corrupt)


def test_snapshot_rejects_path_escape(tmp_path):
    root = tmp_path / "project"
    root.mkdir()
    archive = tmp_path / "evil.zip"
    manifest = {"snapshot_schema": "1.0.0", "files": [{"path": "../outside.txt", "size_bytes": 1,
                "sha256": "2d711642b726b04401627ca9fbac32f5c8530fb1903cc4db02258717921a4881"}],
                "file_count": 1, "total_size_bytes": 1}
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("../outside.txt", b"x")
        z.writestr("SNAPSHOT_MANIFEST.json", json.dumps(manifest))
    with pytest.raises(ValueError):
        restore_snapshot(archive, root)
