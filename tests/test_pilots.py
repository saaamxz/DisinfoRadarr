"""Experiment artifact integrity checks without optional ML dependencies."""

import builtins
import sys

import pytest

from disinforadar import pilots


@pytest.fixture
def forbid_heavy_imports(monkeypatch):
    original_import = builtins.__import__
    attempted = []

    def guarded_import(name, *args, **kwargs):
        if name.split(".")[0] in {"numpy", "datasets", "sklearn", "transformers"}:
            attempted.append(name)
            raise ModuleNotFoundError("Controlled missing optional dependency")
        return original_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", guarded_import)
    return attempted


@pytest.mark.parametrize("component", ["news", "emotion", "instagram"])
def test_existing_pilot_artifacts_survive_refusal(
    tmp_path, forbid_heavy_imports, component
):
    output = tmp_path / "previous-run"
    output.mkdir()
    originals = {
        "manifest.json": b'{"status":"executed_this_run"}\n',
        "metrics.json": b'{"accuracy":0.75}\n',
        "predictions.jsonl": b'{"id":"original"}\n',
        "instagram_pilot.joblib": b"original serialized model\x00\xff",
    }
    for name, content in originals.items():
        (output / name).write_bytes(content)

    with pytest.raises(FileExistsError):
        pilots.evaluate(component, output)

    assert {path.name: path.read_bytes() for path in output.iterdir()} == originals
    assert forbid_heavy_imports == []


@pytest.mark.parametrize("destination", ["empty_directory", "file", "symlink"])
def test_existing_pilot_destination_is_never_reused(
    tmp_path, forbid_heavy_imports, destination
):
    output = tmp_path / "run"
    if destination == "empty_directory":
        output.mkdir()
    elif destination == "file":
        output.write_bytes(b"preserved file")
    else:
        try:
            output.symlink_to(tmp_path / "missing-directory", target_is_directory=True)
        except (OSError, NotImplementedError):
            pytest.skip("Symbolic links unavailable")

    with pytest.raises(FileExistsError):
        pilots.evaluate("news", output)

    assert forbid_heavy_imports == []
    if destination == "file":
        assert output.read_bytes() == b"preserved file"
    elif destination == "symlink":
        assert output.is_symlink()
        assert not output.exists()
    else:
        assert list(output.iterdir()) == []


def test_failed_new_pilot_keeps_directory_reserved(tmp_path, forbid_heavy_imports):
    output = tmp_path / "new-parent" / "failed-run"
    with pytest.raises(ModuleNotFoundError, match="Controlled missing"):
        pilots.evaluate("news", output)
    assert output.is_dir()
    assert list(output.iterdir()) == []
    assert forbid_heavy_imports == ["numpy"]

    with pytest.raises(FileExistsError):
        pilots.evaluate("news", output)
    assert forbid_heavy_imports == ["numpy"]


def test_cli_refuses_existing_output_cleanly(
    tmp_path, monkeypatch, capsys, forbid_heavy_imports
):
    output = tmp_path / "previous-run"
    output.mkdir()
    original = output / "manifest.json"
    original.write_bytes(b"original manifest\n")
    monkeypatch.setattr(
        sys, "argv", ["disinforadar.pilots", "news", "--output", str(output)]
    )

    with pytest.raises(SystemExit) as exc:
        pilots.main()

    assert exc.value.code == 2
    assert "choose a new experiment directory" in capsys.readouterr().err
    assert original.read_bytes() == b"original manifest\n"
    assert forbid_heavy_imports == []
