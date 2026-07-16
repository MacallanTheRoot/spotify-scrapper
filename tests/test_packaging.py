from __future__ import annotations

import importlib.metadata
import json
import os
import shutil
import subprocess
import sys
import venv
import zipfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def run_outside_project(tmp_path: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *arguments],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )


def test_editable_install_metadata_and_import_from_outside_repository(tmp_path: Path) -> None:
    distribution = importlib.metadata.distribution("spotify-public-exporter")
    direct_url = json.loads(distribution.read_text("direct_url.json") or "{}")
    assert direct_url.get("dir_info", {}).get("editable") is True

    result = run_outside_project(
        tmp_path,
        "-c",
        "import spotify_public_exporter as p; print(p.__file__)",
    )
    assert result.returncode == 0, result.stderr
    assert "src" in result.stdout
    assert "spotify_public_exporter" in result.stdout


def test_console_cli_entry_point_from_outside_repository(tmp_path: Path) -> None:
    search_path = os.pathsep.join((str(Path(sys.executable).parent), os.environ.get("PATH", "")))
    executable = shutil.which("spotify-public-exporter", path=search_path)
    assert executable is not None
    result = subprocess.run(
        [executable, "--help"],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    assert "Inspect and export publicly accessible Spotify" in result.stdout


def test_both_editable_console_entry_points_from_outside_repository(tmp_path: Path) -> None:
    search_path = os.pathsep.join((str(Path(sys.executable).parent), os.environ.get("PATH", "")))
    for command in ("spotify-public-exporter", "spe"):
        executable = shutil.which(command, path=search_path)
        assert executable is not None, f"missing editable console entry point: {command}"
        help_result = subprocess.run(
            [executable, "--help"], cwd=tmp_path, check=False, capture_output=True, text=True
        )
        version_result = subprocess.run(
            [executable, "--version"], cwd=tmp_path, check=False, capture_output=True, text=True
        )
        assert help_result.returncode == 0, help_result.stderr
        assert version_result.returncode == 0, version_result.stderr
        assert version_result.stdout.strip() == importlib.metadata.version("spotify-public-exporter")


def test_distribution_metadata_declares_both_console_scripts() -> None:
    scripts = {
        entry.name: entry.value
        for entry in importlib.metadata.distribution("spotify-public-exporter").entry_points
        if entry.group == "console_scripts"
    }
    assert scripts["spotify-public-exporter"] == "spotify_public_exporter.cli:app"
    assert scripts["spe"] == "spotify_public_exporter.cli:app"


def test_python_m_package_from_outside_repository(tmp_path: Path) -> None:
    result = run_outside_project(tmp_path, "-m", "spotify_public_exporter", "--help")
    assert result.returncode == 0, result.stderr
    assert "spotify_public_exporter" in result.stdout
    version_result = run_outside_project(tmp_path, "-m", "spotify_public_exporter", "--version")
    assert version_result.returncode == 0, version_result.stderr
    assert version_result.stdout.strip() == importlib.metadata.version("spotify-public-exporter")


def test_built_wheel_contains_package_and_module_entry_point(tmp_path: Path) -> None:
    output = tmp_path / "wheelhouse"
    result = subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(output)],
        cwd=PROJECT_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    wheels = list(output.glob("*.whl"))
    assert len(wheels) == 1
    with zipfile.ZipFile(wheels[0]) as archive:
        names = set(archive.namelist())
        entry_points_name = next(name for name in names if name.endswith(".dist-info/entry_points.txt"))
        entry_points = archive.read(entry_points_name).decode("utf-8")
    assert "spotify_public_exporter/__init__.py" in names
    assert "spotify_public_exporter/__main__.py" in names
    assert "spotify_public_exporter/cli.py" in names
    assert not any(name.startswith("src/") for name in names)
    assert "spotify-public-exporter = spotify_public_exporter.cli:app" in entry_points
    assert "spe = spotify_public_exporter.cli:app" in entry_points


def test_wheel_installs_both_entry_points_and_module_outside_repository(tmp_path: Path) -> None:
    wheelhouse = tmp_path / "wheelhouse"
    build = subprocess.run(
        [sys.executable, "-m", "build", "--wheel", "--no-isolation", "--outdir", str(wheelhouse)],
        cwd=PROJECT_ROOT,
        check=False,
        capture_output=True,
        text=True,
    )
    assert build.returncode == 0, build.stderr
    wheel = next(wheelhouse.glob("*.whl"))
    environment = tmp_path / "wheel-venv"
    venv.EnvBuilder(with_pip=True, system_site_packages=True).create(environment)
    if os.name == "nt":
        python = environment / "Scripts" / "python.exe"
        scripts = environment / "Scripts"
    else:
        python = environment / "bin" / "python"
        scripts = environment / "bin"
    install = subprocess.run(
        [str(python), "-m", "pip", "install", "--no-deps", str(wheel)],
        check=False,
        capture_output=True,
        text=True,
    )
    assert install.returncode == 0, install.stderr
    outside = tmp_path / "outside"
    outside.mkdir()
    for command in ("spotify-public-exporter", "spe"):
        executable = shutil.which(command, path=str(scripts))
        assert executable is not None
        result = subprocess.run(
            [executable, "--help"], cwd=outside, check=False, capture_output=True, text=True
        )
        assert result.returncode == 0, result.stderr
    module = subprocess.run(
        [str(python), "-m", "spotify_public_exporter", "--help"],
        cwd=outside,
        check=False,
        capture_output=True,
        text=True,
    )
    assert module.returncode == 0, module.stderr
