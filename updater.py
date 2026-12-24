"""Download stable public GitHub releases without modifying the running app."""

from __future__ import annotations

import ast
from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import site
import stat
import subprocess
import sys
import tempfile
import time
from typing import Callable, Union
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen
import zipfile

from update_supervisor import (PROTOCOL, Store, UpdateError, parse_version, read_version,
                               sync_directory, write_json)


APP_ROOT = Path(__file__).resolve().parent
REPOSITORY = "isaac12391/GYM_CUBE_PUB"
API = f"https://api.github.com/repos/{REPOSITORY}"
MAX_DOWNLOAD = 8 * 1024 * 1024
MAX_UNPACKED = 32 * 1024 * 1024
MIN_FREE_SPACE = 128 * 1024 * 1024
ROOT_FILES = {
    "main.py", "app.py", "battery.py", "config.py", "database.py", "typography.py",
    "ui.py", "wifi.py", "updater.py", "update_supervisor.py", "version.json",
    "requirements.txt",
}


@dataclass(frozen=True)
class DownloadProgress:
    received: int
    total: int | None


Progress = Callable[[Union[str, DownloadProgress]], None]


@dataclass(frozen=True)
class Release:
    version: str
    commit: str


def api_json(url: str) -> dict:
    request = Request(url, headers={"Accept": "application/vnd.github+json",
                                   "User-Agent": "GYM-CUBE-Updater"})
    try:
        with urlopen(request, timeout=15) as response:
            data = response.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            raise UpdateError("GitHub returned an oversized response")
        value = json.loads(data)
    except HTTPError as error:
        if error.code == 404:
            raise UpdateError("No compatible published release was found") from error
        if error.code in (403, 429):
            raise UpdateError("GitHub request limit reached; try again later") from error
        raise UpdateError(f"GitHub could not check for updates (HTTP {error.code})") from error
    except (URLError, TimeoutError, OSError, ValueError) as error:
        raise UpdateError("Cannot check GitHub; check Wi-Fi and try again") from error
    if not isinstance(value, dict):
        raise UpdateError("GitHub returned invalid release information")
    return value


def latest_release(current: str) -> Release | None:
    current_version = parse_version(current)
    release = api_json(f"{API}/releases/latest")
    if release.get("draft") is not False or release.get("prerelease") is not False:
        raise UpdateError("Only published stable releases can be installed")
    tag = release.get("tag_name")
    available = parse_version(tag)
    if available <= current_version:
        return None
    commit = api_json(f"{API}/commits/{quote(tag, safe='')}").get("sha")
    if not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise UpdateError("GitHub did not provide a valid release commit")
    return Release(tag.lstrip("v"), commit)


def supervised_store() -> Store:
    home = os.environ.get("GYM_CUBE_UPDATE_HOME")
    if os.name != "posix" or os.environ.get("GYM_CUBE_SUPERVISED") != str(PROTOCOL) or not home:
        raise UpdateError("Updater setup is required on this Pi before installation")
    store = Store(Path(home))
    state = store.load()
    if Path(state.active).resolve() != APP_ROOT:
        raise UpdateError("The running app does not match the supervised installation")
    if state.pending:
        raise UpdateError("The current update is still being verified")
    return store


def download(release: Release, destination: Path, progress: Progress) -> None:
    request = Request(f"{API}/zipball/{release.commit}",
                      headers={"User-Agent": "GYM-CUBE-Updater"})
    started = time.monotonic()
    try:
        with urlopen(request, timeout=15) as response, destination.open("wb") as output:
            length = response.headers.get("Content-Length")
            total = int(length) if length is not None else None
            if total is not None and (total <= 0 or total > MAX_DOWNLOAD):
                raise UpdateError("Release download has an invalid or excessive size")
            received = 0
            progress(DownloadProgress(received, total))
            while True:
                if time.monotonic() - started > 120:
                    raise UpdateError("Download timed out; please try again")
                block = response.read(64 * 1024)
                if not block:
                    break
                received += len(block)
                if received > MAX_DOWNLOAD:
                    raise UpdateError("Release download is too large")
                if total is not None and received > total:
                    raise UpdateError("Release download exceeded its reported size")
                output.write(block)
                progress(DownloadProgress(received, total))
            if not received or (total is not None and received != total):
                raise UpdateError("Release download was incomplete")
            if total is None:
                progress(DownloadProgress(received, received))
    except (URLError, TimeoutError, OSError, ValueError) as error:
        raise UpdateError("Download failed; the installed version has not changed") from error


def unpack(archive: Path, destination: Path) -> None:
    try:
        with zipfile.ZipFile(archive) as source:
            entries = source.infolist()
            if len(entries) > 2000 or sum(item.file_size for item in entries) > MAX_UNPACKED:
                raise UpdateError("Release archive is too large")
            seen = set()
            roots = set()
            for item in entries:
                parts = PurePosixPath(item.filename).parts
                mode = item.external_attr >> 16
                if (len(parts) < 1 or item.filename.startswith(("/", "\\"))
                        or "\\" in item.filename or ":" in item.filename
                        or ".." in parts or stat.S_ISLNK(mode)):
                    raise UpdateError("Release contains an unsafe archive path")
                roots.add(parts[0])
                if item.is_dir() or len(parts) < 2:
                    continue
                relative = "/".join(parts[1:])
                allowed = (relative in ROOT_FILES
                           or re.fullmatch(r"pages/[A-Za-z_][A-Za-z0-9_]*\.py", relative))
                if not allowed:
                    continue
                if relative in seen:
                    raise UpdateError("Release contains duplicate application files")
                seen.add(relative)
                target = destination.joinpath(*parts[1:])
                target.parent.mkdir(parents=True, exist_ok=True)
                with source.open(item) as incoming, target.open("wb") as outgoing:
                    shutil.copyfileobj(incoming, outgoing)
            if len(roots) != 1 or not ROOT_FILES.issubset(seen) or "pages/__init__.py" not in seen:
                raise UpdateError("Release is missing required application files")
    except UpdateError:
        raise
    except (zipfile.BadZipFile, RuntimeError, EOFError) as error:
        raise UpdateError("Release archive could not be verified") from error


def validate_release(root: Path, release: Release, installed: Path) -> None:
    if read_version(root) != release.version:
        raise UpdateError("Release tag does not match its application version")
    def requirements(path):
        return [line.strip() for line in
                (path / "requirements.txt").read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.lstrip().startswith("#")]

    if requirements(root) != requirements(installed):
        raise UpdateError("This release changes dependencies; manual maintenance is required")
    for path in root.rglob("*.py"):
        try:
            ast.parse(path.read_bytes(), filename=str(path))
        except (SyntaxError, ValueError) as error:
            raise UpdateError("This release is not compatible with the installed Python") from error
    script = (
        "import json, sys; sys.path.insert(0, sys.argv[1]); "
        "sys.path.extend(json.loads(sys.argv[2])); "
        "from app import GymLogger; from database import GymDatabase; "
        "from updater import latest_release; from update_supervisor import HealthReporter; "
        "db=GymDatabase(':memory:'); db.unit(); db.close()"
    )
    user_site = site.getusersitepackages() if site.ENABLE_USER_SITE else []
    user_paths = [user_site] if isinstance(user_site, str) else user_site
    try:
        result = subprocess.run([sys.executable, "-I", "-B", "-c", script, str(root),
                                 json.dumps(user_paths)],
                                cwd=root, capture_output=True, text=True, timeout=30)
    except subprocess.SubprocessError as error:
        raise UpdateError("Release startup validation timed out") from error
    if result.returncode:
        logging.error("Release validation failed: %s", result.stderr.strip())
        raise UpdateError("Release startup validation failed; the installed version is unchanged")


def stage_release(release: Release, progress: Progress) -> Path:
    store = supervised_store()
    if release.version in store.load().failed_versions:
        raise UpdateError("This release previously failed; wait for a newer release")
    if parse_version(release.version) <= parse_version(read_version(APP_ROOT)):
        raise UpdateError("This release is not newer than the installed version")
    database_size = store.database.stat().st_size if store.database.exists() else 0
    if shutil.disk_usage(store.home).free < MIN_FREE_SPACE + 2 * database_size:
        raise UpdateError("Not enough free space for the update and recovery backup")
    target = store.releases / f"{release.version}-{release.commit[:12]}"
    if target.exists():
        store.managed_release(str(target))
        validate_release(target, release, APP_ROOT)
        progress("Using verified staged download...")
        return target
    with tempfile.TemporaryDirectory(prefix="download-", dir=store.home) as temporary:
        work = Path(temporary)
        archive = work / "release.zip"
        download(release, archive, progress)
        progress("Checking downloaded files...")
        code = work / "app"
        code.mkdir()
        unpack(archive, code)
        validate_release(code, release, APP_ROOT)
        for path in code.rglob("*"):
            if path.is_file():
                with path.open("rb+") as incoming:
                    os.fsync(incoming.fileno())
        for path in sorted((path for path in code.rglob("*") if path.is_dir()), reverse=True):
            sync_directory(path)
        sync_directory(code)
        os.replace(code, target)
        sync_directory(store.releases)
    return target


def queue_install(release: Path) -> None:
    store = supervised_store()
    release = store.managed_release(str(release))
    write_json(store.request, {"release": str(release)})
