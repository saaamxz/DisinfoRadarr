"""Create a local source handoff archive from an explicit allowlist."""

import argparse
import hashlib
import json
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOP_LEVEL = (
    "README.md",
    "AI_MODEL_DOCUMENTATION.md",
    "IMPLEMENTATION_STATUS.md",
    "HACKATHON_DEMO.md",
    "pyproject.toml",
    "requirements.lock",
    "MANIFEST.in",
    "run.py",
    "index.html",
    "cognitive_defense_complete_dataset.csv",
    ".gitignore",
    ".env.example",
    ".gitattributes",
    "DisinfoRadar_Pilot_Experiment_01.ipynb",
    "DisinfoRadar Project Proposal - AI Hackathon 2026 (1).pdf",
    "Threat_Assessment_Framework_for_Coordinated_Disinformation___IUGRC_Paper_Draft.docx",
)
DIRECTORIES = (
    "src/disinforadar",
    "web",
    "examples",
    "tests",
    "scripts",
    "notebooks",
    "submission",
)
SUFFIXES = {
    ".py",
    ".html",
    ".css",
    ".js",
    ".json",
    ".jsonl",
    ".csv",
    ".ipynb",
    ".md",
    ".pdf",
    ".webm",
}


def release_files(root=ROOT):
    selected = [root / name for name in TOP_LEVEL]
    for directory in DIRECTORIES:
        selected.extend(
            path
            for path in (root / directory).rglob("*")
            if path.is_file()
            and path.suffix in SUFFIXES
            and "__pycache__" not in path.parts
        )
    for path in selected:
        if not path.is_file():
            raise ValueError(
                f"Required release file is missing: {path.relative_to(root)}"
            )
        if not path.resolve().is_relative_to(root.resolve()):
            raise ValueError("Release inputs must stay inside the source checkout")
    return sorted(set(selected))


def create_archive(output, root=ROOT):
    version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]["version"]
    prefix = f"DisinfoRadar-{version}"
    files = release_files(root)
    manifest = {
        "application_version": version,
        "scope": "Local research prototype and hackathon materials; real campaign validation remains pending",
        "excluded": [
            "runtime databases",
            "captured live observations",
            "credentials",
            "virtual environments",
            "Git metadata",
            "caches",
        ],
        "files": {
            str(path.relative_to(root)).replace("\\", "/"): hashlib.sha256(
                path.read_bytes()
            ).hexdigest()
            for path in files
        },
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(output, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in files:
            archive.write(path, f"{prefix}/{path.relative_to(root).as_posix()}")
        archive.writestr(
            f"{prefix}/RELEASE_MANIFEST.json", json.dumps(manifest, indent=2)
        )
    return {
        "output": str(output.resolve()),
        "version": version,
        "source_files": len(files),
        "bytes": output.stat().st_size,
        "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    version = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))[
        "project"
    ]["version"]
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT / f"artifacts/release/DisinfoRadar-{version}.zip",
    )
    args = parser.parse_args()
    try:
        print(json.dumps(create_archive(args.output), indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(
            2,
            f"Packaging failed: {exc}\nUse a new output path if an archive already exists.\n",
        )


if __name__ == "__main__":
    main()
