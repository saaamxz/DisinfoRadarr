import hashlib
import importlib.util
import json
import zipfile
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "prepare_release",
    Path(__file__).resolve().parents[1] / "scripts/prepare_release.py",
)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def release_tree(root):
    for relative in release.TOP_LEVEL:
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("fixture")
    (root / "pyproject.toml").write_text('[project]\nversion="0.4.0"\n')
    (root / "data").mkdir()
    (root / "data/private.sqlite3").write_text("PRIVATE RUNTIME DATA")
    (root / ".env").write_text("PRIVATE KEY")
    (root / "src/disinforadar").mkdir(parents=True)
    (root / "src/disinforadar/main.py").write_text("# public source")


def test_source_archive_excludes_runtime_secrets_and_has_verified_hashes(tmp_path):
    release_tree(tmp_path)
    output = tmp_path / "handoff.zip"
    release.create_archive(output, root=tmp_path)
    with zipfile.ZipFile(output) as archive:
        prefix = "DisinfoRadar-0.4.0/"
        manifest = json.loads(archive.read(prefix + "RELEASE_MANIFEST.json"))
        assert "data/private.sqlite3" not in manifest["files"]
        assert ".env" not in manifest["files"]
        for relative, digest in manifest["files"].items():
            assert hashlib.sha256(archive.read(prefix + relative)).hexdigest() == digest
        assert not any(b"PRIVATE" in archive.read(name) for name in archive.namelist())
    with pytest.raises(FileExistsError):
        release.create_archive(output, root=tmp_path)


def test_source_archive_rejects_a_link_to_an_outside_file(tmp_path):
    root = tmp_path / "source"
    root.mkdir()
    release_tree(root)
    outside = tmp_path / "private.py"
    outside.write_text("private")
    (root / "src/disinforadar/outside.py").symlink_to(outside)
    with pytest.raises(ValueError, match="inside"):
        release.create_archive(tmp_path / "handoff.zip", root=root)
