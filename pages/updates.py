import logging
import threading
from pathlib import Path
from queue import Empty, SimpleQueue

import pygame

from config import WHITE
from pages.base import ReferencePage
from ui import MenuButton, ModalMenu
from update_supervisor import UpdateError, read_version
from updater import APP_ROOT, latest_release, queue_install, stage_release


class UpdatesPage(ReferencePage):
    back_page = "settings"
    repeat_keys = ()

    def __init__(self, app):
        super().__init__(app)
        self.results = SimpleQueue()
        self.busy = False
        self.release = None
        self.version = read_version(APP_ROOT)
        self.menu = ModalMenu(self, "Updates", (MenuButton("Check for updates", self.begin),),
                              vertical=True)

    def show(self, title, message):
        self.busy = False
        self.menu.title = title
        self.menu.buttons = (MenuButton(message),)
        self.menu.open()

    def show_trial(self):
        self.busy = True
        self.menu.title = "Verifying update"
        self.menu.buttons = (MenuButton("Checking startup...", enabled=False),)
        self.menu.open("Please keep the Pi powered")

    def start_job(self, operation):
        self.busy = True
        self.menu.title = "Updating"
        self.menu.buttons = (MenuButton("Checking for updates...", enabled=False),)
        self.menu.open("Please keep the Pi powered")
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
            release, lambda text: results.put(("progress", text))))
        self.menu.buttons = (MenuButton("Downloading...", enabled=False),)

    def update_result(self):
        while True:
            try:
                kind, value = self.results.get_nowait()
            except Empty:
                return
            if kind == "progress":
                self.menu.buttons = (MenuButton(value, enabled=False),)
            elif kind == "error":
                self.show("Update unavailable", value)
            elif not self.busy:
                continue
            elif isinstance(value, Path):
                try:
                    queue_install(value)
                except (UpdateError, OSError) as error:
                    logging.exception("Could not request update installation")
                    self.show("Update not installed", str(error))
                else:
                    self.menu.buttons = (MenuButton("Backing up and rebooting...", enabled=False),)
                    self.app.update_requested = True
            elif value is None:
                self.show("Updates", "You're up to date")
            else:
                self.busy = False
                self.release = value
                self.menu.title = f"Version {value.version}"
                self.menu.buttons = (
                    MenuButton("Cancel"),
                    MenuButton("Update and reboot", self.install),
                )
                self.menu.open(f"Installed: {self.version}")

    def navigate(self, key):
        if self.busy:
            return
        if self.menu.is_open:
            self.menu.navigate(key)
        elif key in ("SELECT", "3"):
            self.begin()
        elif key in ("BACK", "4"):
            self.app.go_to("settings")

    def click(self, position):
        if self.busy:
            return
        if self.menu.is_open:
            self.menu.click(position)
        elif self.shortcut_rect(2).collidepoint(position):
            self.begin()
        elif self.shortcut_rect(3).collidepoint(position):
            self.app.go_to("settings")

    def repeat_target(self):
        return self.menu if self.menu.is_open else self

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
        self.present()
