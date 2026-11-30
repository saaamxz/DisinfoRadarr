"""Cross-platform local launcher: python run.py [server options]."""

import hashlib
import os
import subprocess
import sys
import venv
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    if sys.version_info < (3, 11):
        raise SystemExit("DisinfoRadar requires Python 3.11 or later.")
    environment = ROOT / ".venv"
    executable = environment / (
        "Scripts/python.exe" if os.name == "nt" else "bin/python"
    )
    if not executable.is_file():
        print("Creating the local Python environment…", flush=True)
        venv.EnvBuilder(with_pip=True).create(environment)
    fingerprint = hashlib.sha256(
        (ROOT / "requirements.lock").read_bytes()
        + (ROOT / "pyproject.toml").read_bytes()
    ).hexdigest()
    marker = environment / ".disinforadar-setup"
    if not marker.is_file() or marker.read_text().strip() != fingerprint:
        print(
            "Installing the pinned local dependencies (first launch or dependency change)…",
            flush=True,
        )
        subprocess.run(
            [
                str(executable),
                "-m",
                "pip",
                "install",
                "-r",
                str(ROOT / "requirements.lock"),
                "-e",
                str(ROOT),
            ],
            cwd=ROOT,
            check=True,
        )
        marker.write_text(fingerprint + "\n")
    options = sys.argv[1:]
    utility_modes = {"--check", "--backup", "--restore"}
    if not any(option.split("=", 1)[0] in utility_modes for option in options):
        print(
            "Starting DisinfoRadar. Press Ctrl+C in this terminal to stop.", flush=True
        )
    try:
        return subprocess.call(
            [str(executable), "-m", "disinforadar.cli", *options], cwd=ROOT
        )
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except subprocess.CalledProcessError as exc:
        raise SystemExit(
            f"Dependency installation failed (exit {exc.returncode}). Check the network and rerun python run.py."
        ) from exc
