"""Stable, locally installed supervisor; never replaced by an app update."""

from __future__ import annotations

import argparse
from contextlib import closing
import json
import logging
import os
from pathlib import Path
import re
import shutil
import signal
import sqlite3
import subprocess
import sys
import time
import uuid
from dataclasses import asdict, dataclass, field


PROTOCOL = 1
INSTALL_EXIT = 75
STARTUP_TIMEOUT = 60
HEALTH_SECONDS = 15
HEARTBEAT_TIMEOUT = 5
DEFAULT_HOME = Path.home() / ".local" / "share" / "gym-cube-updater"
REBOOT_COMMAND = ["/usr/bin/sudo", "-n", "/usr/bin/systemctl", "reboot"]


class UpdateError(RuntimeError):
    pass


def sync_directory(path: Path) -> None:
    if os.name == "posix":
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def write_json(path: Path, value: object) -> None:
    temporary = path.with_name(path.name + ".tmp")
    try:
        with temporary.open("w", encoding="utf-8") as output:
            json.dump(value, output)
            output.flush()
            os.fsync(output.fileno())
        os.replace(temporary, path)
        sync_directory(path.parent)
    finally:
        temporary.unlink(missing_ok=True)


def read_json(path: Path) -> dict:
    try:
        with path.open(encoding="utf-8") as source:
            value = json.load(source)
    except (OSError, ValueError) as error:
        raise UpdateError(f"Cannot read update metadata: {path.name}") from error
    if not isinstance(value, dict):
        raise UpdateError(f"Invalid update metadata: {path.name}")
    return value


def parse_version(value: str) -> tuple[int, int, int]:
    if not isinstance(value, str) or not re.fullmatch(
        r"v?(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", value
    ):
        raise UpdateError("Expected a stable version such as v1.2.3")
    major, minor, patch = (int(part) for part in value.lstrip("v").split("."))
    return major, minor, patch


def read_version(root: Path) -> str:
    metadata = read_json(root / "version.json")
    version = metadata.get("version")
    parse_version(version)
    if metadata.get("update_protocol") != PROTOCOL:
        raise UpdateError("This release requires a different updater; maintenance is needed")
    return version.lstrip("v")


@dataclass
class State:
    active: str
    previous: str | None = None
    pending: bool = False
    trial_started: bool = False
    activation_boot: str = ""
    backup: str | None = None
    database_existed: bool = False
    failed_versions: list[str] = field(default_factory=list)
    notice: str = ""


class Store:
    def __init__(self, home: Path):
        self.home = home.resolve()
        self.config = read_json(self.home / "config.json")
        if self.config.get("protocol") != PROTOCOL:
            raise UpdateError("Updater setup is incompatible; maintenance is needed")
        try:
            self.original = Path(self.config["app_root"]).resolve()
            self.database = Path(self.config["database"]).resolve()
        except (KeyError, TypeError) as error:
            raise UpdateError("Invalid updater configuration") from error
        self.releases = self.home / "releases"
        self.backups = self.home / "backups"
        self.request = self.home / "request.json"

    def managed_release(self, value: str) -> Path:
        path = Path(value)
        if (path.is_symlink() or path.parent.resolve() != self.releases.resolve()
                or not re.fullmatch(r"\d+\.\d+\.\d+-[0-9a-f]{12}", path.name)):
            raise UpdateError("Release is outside the managed update folder")
        return path.resolve()

    def load(self) -> State:
        value = read_json(self.home / "state.json")
        if set(value) != set(State.__dataclass_fields__):
            raise UpdateError("Incomplete updater state; recovery metadata needs maintenance")
        try:
            state = State(**value)
        except TypeError as error:
            raise UpdateError("Invalid updater state; refusing to guess the active version") from error
        if (not isinstance(state.active, str)
                or not isinstance(state.failed_versions, list)
                or not all(isinstance(value, str) for value in state.failed_versions)
                or not all(isinstance(value, bool) for value in
                           (state.pending, state.trial_started, state.database_existed))
                or not isinstance(state.activation_boot, str)
                or not isinstance(state.notice, str)
                or (state.previous is not None and not isinstance(state.previous, str))
                or (state.backup is not None and not isinstance(state.backup, str))):
            raise UpdateError("Invalid active version or failed-version list")
        for location in (state.active, state.previous):
            if location is not None and Path(location).resolve() != self.original:
                self.managed_release(location)
        if state.pending and (state.previous is None or state.backup is None):
            raise UpdateError("Pending update has no recovery information")
        if state.pending and (not state.activation_boot or state.active == state.previous):
            raise UpdateError("Pending update has invalid activation information")
        if state.backup is not None:
            backup = Path(state.backup)
            if (backup.parent.resolve() != self.backups.resolve()
                    or not re.fullmatch(r"backup-[0-9a-f]{32}\.db", backup.name)):
                raise UpdateError("Database backup is outside the managed backup folder")
        return state

    def save(self, state: State) -> None:
        write_json(self.home / "state.json", asdict(state))

    def prepare(self, release: Path, boot: str) -> State:
        state = self.load()
        if state.pending:
            raise UpdateError("An update is already awaiting confirmation")
        release = self.managed_release(str(release))
        version = read_version(release)
        if version in state.failed_versions:
            raise UpdateError("This version previously failed; publish a newer release")
        if parse_version(version) <= parse_version(read_version(Path(state.active))):
            raise UpdateError("The downloaded release is not newer than the installed version")
        self.backups.mkdir(exist_ok=True)
        backup = self.backups / f"backup-{uuid.uuid4().hex}.db"
        existed = self.database.is_file()
        if existed:
            with closing(sqlite3.connect(f"{self.database.as_uri()}?mode=ro", uri=True)) as source:
                with closing(sqlite3.connect(backup)) as destination:
                    source.backup(destination)
                    if destination.execute("PRAGMA quick_check").fetchone() != ("ok",):
                        raise UpdateError("Database backup failed its integrity check")
        else:
            with closing(sqlite3.connect(backup)) as destination:
                destination.execute("PRAGMA user_version")
        with backup.open("rb+") as source_file:
            os.fsync(source_file.fileno())
        sync_directory(self.backups)
        state.previous = state.active
        state.active = str(release)
        state.backup = str(backup)
        state.database_existed = existed
        state.pending = True
        state.trial_started = False
        state.activation_boot = boot
        state.notice = ""
        self.save(state)
        return state

    def rollback(self, reason: str, failed_release: bool = True) -> State:
        state = self.load()
        if not state.pending:
            raise UpdateError("There is no pending update to roll back")
        # Leave pending set until restoration is durable, so a power cut retries recovery.
        if state.database_existed:
            backup = Path(state.backup)
            with closing(sqlite3.connect(f"{backup.as_uri()}?mode=ro", uri=True)) as source:
                if source.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise UpdateError("Recovery database is corrupt; refusing to overwrite data")
            temporary = self.database.with_name(self.database.name + ".update-restore")
            shutil.copyfile(backup, temporary)
            with temporary.open("rb+") as source_file:
                os.fsync(source_file.fileno())
            for suffix in ("-wal", "-shm", "-journal"):
                Path(str(self.database) + suffix).unlink(missing_ok=True)
            os.replace(temporary, self.database)
        else:
            for suffix in ("", "-wal", "-shm", "-journal"):
                Path(str(self.database) + suffix).unlink(missing_ok=True)
        sync_directory(self.database.parent)
        if failed_release:
            version = Path(state.active).name.rsplit("-", 1)[0]
            if version not in state.failed_versions:
                state.failed_versions.append(version)
        state.active = state.previous
        state.previous = None
        state.pending = state.trial_started = False
        state.notice = f"Previous version restored. {reason}"
        self.save(state)
        logging.error(state.notice)
        return state

    def confirm(self) -> None:
        state = self.load()
        if not state.pending:
            raise UpdateError("There is no pending update to confirm")
        state.pending = state.trial_started = False
        state.notice = f"Updated to {read_version(Path(state.active))}"
        self.save(state)


class HealthReporter:
    def __init__(self):
        self.file = os.environ.get("GYM_CUBE_HEALTH_FILE")
        self.token = os.environ.get("GYM_CUBE_HEALTH_TOKEN")
        self.confirmation = os.environ.get("GYM_CUBE_CONFIRM_FILE")
        self.trial = os.environ.get("GYM_CUBE_TRIAL") == "1"
        self.next_report = 0.0

    def tick(self, database_check) -> bool:
        now = time.monotonic()
        if not self.file or not self.token or now < self.next_report:
            return False
        database_check()
        write_json(Path(self.file), {"token": self.token, "time": now})
        self.next_report = now + 1
        if self.trial and self.confirmation and Path(self.confirmation).is_file():
            if read_json(Path(self.confirmation)).get("token") == self.token:
                self.trial = False
                return True
        return False


def boot_id() -> str:
    return Path("/proc/sys/kernel/random/boot_id").read_text(encoding="ascii").strip()


def stop_child(child: subprocess.Popen) -> None:
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=8)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait(timeout=8)


def run_child(store: Store, state: State) -> int:
    health = store.home / "health.json"
    confirmation = store.home / "confirmed.json"
    for path in (health, confirmation, store.request):
        path.unlink(missing_ok=True)
    token = uuid.uuid4().hex
    env = dict(os.environ, GYM_CUBE_SUPERVISED=str(PROTOCOL),
               GYM_CUBE_UPDATE_HOME=str(store.home), GYM_CUBE_HEALTH_FILE=str(health),
               GYM_CUBE_HEALTH_TOKEN=token, GYM_CUBE_CONFIRM_FILE=str(confirmation),
               GYM_CUBE_TRIAL="1" if state.pending else "0",
               GYM_CUBE_UPDATE_NOTICE=state.notice)
    child = subprocess.Popen([sys.executable, "-u", str(Path(state.active) / "main.py")],
                             cwd=state.active, env=env)
    started = time.monotonic()
    healthy_since = None
    try:
        if state.notice:
            state.notice = ""
            store.save(state)
        while child.poll() is None:
            if state.pending:
                now = time.monotonic()
                if health.is_file():
                    try:
                        report = read_json(health)
                    except UpdateError:
                        logging.exception("Updated app wrote an invalid health report")
                        return 70
                    stamp = report.get("time")
                    valid = (report.get("token") == token
                             and isinstance(stamp, (int, float))
                             and 0 <= now - stamp <= HEARTBEAT_TIMEOUT)
                    if valid:
                        if healthy_since is None:
                            healthy_since = now
                        if now - healthy_since >= HEALTH_SECONDS:
                            store.confirm()
                            write_json(confirmation, {"token": token})
                            state.pending = False
                    elif healthy_since is not None:
                        logging.error("Updated app stopped responding during startup")
                        return 70
                if state.pending and now - started >= STARTUP_TIMEOUT:
                    logging.error("Updated app did not pass startup checks within %s seconds",
                                  STARTUP_TIMEOUT)
                    return 70
            time.sleep(0.2)
        return child.returncode
    finally:
        stop_child(child)


def request_reboot() -> None:
    subprocess.run(REBOOT_COMMAND, check=True, timeout=15, capture_output=True, text=True)
    # A successful command is not proof that shutdown happened.
    time.sleep(30)
    raise UpdateError("The Pi did not reboot after the update request")


def supervise(store: Store) -> None:
    while True:
        state = store.load()
        if state.pending:
            if state.trial_started or state.activation_boot == boot_id():
                state = store.rollback("Startup or reboot was interrupted.")
            else:
                state.trial_started = True
                store.save(state)
        try:
            result = run_child(store, state)
        except (UpdateError, OSError, subprocess.SubprocessError):
            if not store.load().pending:
                raise
            logging.exception("Updated app could not be supervised")
            store.rollback("The updated app could not start.")
            continue
        state = store.load()
        if state.pending:
            store.rollback("The updated app failed its startup checks.")
        elif result == INSTALL_EXIT:
            try:
                request = read_json(store.request)
                store.prepare(Path(request["release"]), boot_id())
                request_reboot()
            except (UpdateError, OSError, KeyError, sqlite3.Error,
                    subprocess.SubprocessError) as error:
                logging.exception("Could not activate the downloaded update")
                if store.load().pending:
                    store.rollback("Reboot failed; check updater setup.", failed_release=False)
                else:
                    state = store.load()
                    state.notice = f"Update not installed: {error}"
                    store.save(state)
        time.sleep(3)


def install(app_root: Path, home: Path) -> None:
    app_root = app_root.resolve()
    read_version(app_root)
    if not (app_root / "main.py").is_file():
        raise UpdateError("The application entry point is missing")
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    home.chmod(0o700)
    config = {"protocol": PROTOCOL, "app_root": str(app_root),
              "database": str(Path.home() / "gym_logger.db")}
    if (home / "config.json").exists():
        if read_json(home / "config.json") != config:
            raise UpdateError("Updater is already configured for a different installation")
        if Store(home).load().pending:
            raise UpdateError("Do not replace the supervisor while an update is pending")
    else:
        write_json(home / "config.json", config)
    (home / "releases").mkdir(exist_ok=True)
    (home / "backups").mkdir(exist_ok=True)
    if not (home / "state.json").exists():
        write_json(home / "state.json", asdict(State(active=str(app_root))))
    temporary = home / "launcher.py.new"
    shutil.copyfile(Path(__file__), temporary)
    with temporary.open("rb+") as source:
        os.fsync(source.fileno())
    os.replace(temporary, home / "launcher.py")
    sync_directory(home)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", type=Path)
    arguments = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if os.name != "posix":
        raise SystemExit("The update supervisor requires Raspberry Pi OS")
    import fcntl

    home = DEFAULT_HOME
    home.mkdir(mode=0o700, parents=True, exist_ok=True)
    home.chmod(0o700)
    with (home / "supervisor.lock").open("a") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("The update supervisor is already running")
        if arguments.install:
            install(arguments.install, home)
            print("Updater installed. Restart the Device session to activate it.")
            return

        def interrupted(signum, frame):
            raise SystemExit(128 + signum)

        for signum in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
            signal.signal(signum, interrupted)
        try:
            supervise(Store(home))
        except (UpdateError, OSError, sqlite3.Error, subprocess.SubprocessError):
            logging.exception("Updater stopped; recovery metadata has been preserved")
            raise SystemExit(1)


if __name__ == "__main__":
    main()
