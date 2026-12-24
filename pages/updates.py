import logging
import threading
from pathlib import Path
from queue import Empty, SimpleQueue

import pygame

from config import BLUE, WHITE
from pages.base import ReferencePage
from typography import LIST_TEXT_PADDING
from ui import InfoModal, MenuButton, ModalMenu, draw_modal_label, draw_modal_row
from update_supervisor import UpdateError, read_version
from updater import APP_ROOT, DownloadProgress, latest_release, queue_install, stage_release


class UpdatesPage(ReferencePage):
    back_page = "settings"
    repeat_keys = ()

    def __init__(self, app):
        super().__init__(app)
        self.results = SimpleQueue()
        self.busy = False
        self.release = None
        self.download_progress = None
        self.version = read_version(APP_ROOT)
        self.info = InfoModal(self, "Updates")
        self.menu = ModalMenu(self, "Updates", (
            MenuButton("Cancel"),
            MenuButton("Update and reboot", self.install),
        ), vertical=True)

    def show(self, title, message):
        self.busy = False
        self.download_progress = None
        self.menu.close()
        self.info.title = title
        self.info.open(message)

    def show_trial(self):
        self.busy = True
        self.download_progress = None
        self.menu.close()
        self.info.title = "Verifying update"
        self.info.open("Checking startup...", "Please keep the Pi powered", dismissible=False)

    def start_job(self, operation):
        self.busy = True
        self.download_progress = None
        self.menu.close()
        self.info.title = "Updating"
        self.info.open("Checking for updates...", "Please keep the Pi powered", dismissible=False)
        results = self.results

        def run():
            try:
                results.put(("result", operation()))
            except (UpdateError, OSError) as error:
                logging.warning("Update operation failed: %s", error)
                results.put(("error", str(error)))
            except Exception:
                logging.exception("Update operation failed")
                results.put(("error", "Update failed; check the app logs"))

        threading.Thread(target=run, daemon=True).start()

    def begin(self):
        if self.busy:
            return
        if self.app.session_id is not None:
            self.show("Updates", "Finish your workout before updating")
            return
        self.release = None
        self.results = SimpleQueue()

        self.start_job(lambda: latest_release(self.version))

    def install(self):
        if self.busy or self.release is None:
            return
        if self.app.session_id is not None:
            self.show("Updates", "Finish your workout before updating")
            return
        release = self.release
        results = self.results

        self.start_job(lambda: stage_release(
            release, lambda progress: results.put(("progress", progress))))
        self.info.summary = "Downloading..."
        self.download_progress = DownloadProgress(0, None)

    def update_result(self):
        while True:
            try:
                kind, value = self.results.get_nowait()
            except Empty:
                return
            if kind == "progress":
                self.download_progress = value if isinstance(value, DownloadProgress) else None
                self.info.summary = "Downloading..." if self.download_progress is not None else value
            elif kind == "error":
                self.show("Update unavailable", value)
            elif not self.busy:
                continue
            elif isinstance(value, Path):
                self.download_progress = None
                try:
                    queue_install(value)
                except (UpdateError, OSError) as error:
                    logging.exception("Could not request update installation")
                    self.show("Update not installed", str(error))
                else:
                    self.info.summary = "Backing up and rebooting..."
                    self.app.update_requested = True
            elif value is None:
                self.show("Updates", "You're up to date")
            else:
                self.busy = False
                self.download_progress = None
                self.release = value
                self.info.close()
                self.menu.title = f"Version {value.version}"
                self.menu.buttons = (
                    MenuButton("Cancel"),
                    MenuButton("Update and reboot", self.install),
                )
                self.menu.open(f"Installed: {self.version}")

    def navigate(self, key):
        if self.busy:
            return
        if self.info.is_open:
            self.info.navigate(key)
        elif self.menu.is_open:
            self.menu.navigate(key)
        elif key in ("SELECT", "3"):
            self.begin()
        elif key in ("BACK", "4"):
            self.app.go_to("settings")

    def click(self, position):
        if self.busy:
            return
        if self.info.is_open:
            self.info.click(position)
        elif self.menu.is_open:
            self.menu.click(position)
        elif self.shortcut_rect(2).collidepoint(position):
            self.begin()
        elif self.shortcut_rect(3).collidepoint(position):
            self.app.go_to("settings")

    def repeat_target(self):
        if self.info.is_open:
            return self.info
        return self.menu if self.menu.is_open else self

    def draw_download_progress(self):
        progress = self.download_progress
        if progress is None or not self.info.is_open:
            return
        row = self.info.summary_rect()
        rect = pygame.Rect(row.x * 3, row.y * 3, row.width * 3, row.height * 3)
        draw_modal_row(self, rect, False)
        inner = rect.inflate(-6, -6)
        fill = pygame.Surface(inner.size, pygame.SRCALPHA)
        pygame.draw.rect(fill, BLUE, fill.get_rect(), border_radius=27)
        if progress.total is None:
            phase = pygame.time.get_ticks() % 2400 / 1200
            start = round((1 - abs(1 - phase)) * inner.width * 0.75)
            width = round(inner.width * 0.25)
        else:
            start = 0
            width = round(inner.width * min(1, max(0, progress.received / progress.total)))
        if width:
            self.canvas.blit(fill, (inner.x + start, inner.y),
                             pygame.Rect(start, 0, width, inner.height))
        draw_modal_label(self, "Downloading...", self.info.summary_font, WHITE, rect,
                         rect.x + LIST_TEXT_PADDING, rect.width - 2 * LIST_TEXT_PADDING)

    def draw(self):
        self.update_result()
        self.draw_frame("UPDATES")
        self.text(f"Installed: {self.version}", self.list_label_font, WHITE,
                  (480, 210), centered=True)
        for index, label in enumerate(("", "", "SELECT", "BACK")):
            rect = self.shortcut_rect(index)
            rect = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
            self.draw_footer_panel(label, rect)
            self.draw_footer_content(label, rect, WHITE)
        self.menu.draw(self.menu.subtitle)
        self.info.draw()
        self.draw_download_progress()
        self.present()
