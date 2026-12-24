import logging
import string
import threading
from math import ceil
from queue import Empty, SimpleQueue

import pygame

from config import HOME_BACKGROUND, HOME_BLUE, HOME_TILE, WHITE
from pages.base import visible_list_rows
from pages.settings import SettingsPage
from typography import LIST_TEXT_PADDING, fit_list_text, limited_lines, text_font, wrap_text
from ui import MenuButton, ModalMenu, TapHoldButton
from wifi import connect_network, scan_networks


class WifiPage(SettingsPage):
    back_page = "settings"
    character_sets = (string.ascii_lowercase, string.ascii_uppercase,
                      string.digits, string.punctuation + " ")
    character_names = ("abc", "ABC", "123", "symbols")

    def __init__(self, app):
        super().__init__(app)
        self.label_font = text_font("primary")
        self.detail_font = text_font("secondary")
        self.character_font = text_font("primary")
        self.networks = []
        self.results = SimpleQueue()
        self.status = ""
        self.busy = False
        self.mode = "list"
        self.network = None
        self.password = ""
        self.show_password = False
        self.charset = 0
        self.character = 0
        self.press_source = None
        self.charset_menu = ModalMenu(self, "Character Set", tuple(
            MenuButton(label, lambda index=index: self.select_charset(index))
            for index, label in enumerate((
                "Lowercase (abc)", "Uppercase (ABC)", "Numbers (123)", "Symbols",
            ))
        ), vertical=True)
        self.options = ModalMenu(self, "Password Options", (
            MenuButton("Connect", self.connect),
            MenuButton("Show Password", self.toggle_password),
            MenuButton("Character Set", self.charset_menu.open),
            MenuButton("Delete Character", self.delete_character),
            MenuButton("Clear Password", self.clear_password),
            MenuButton("Back to networks", self.back_to_list),
        ), vertical=True)
        self.select_button = TapHoldButton(self.add_character, self.options.open)

    def start_job(self, operation, *args):
        results = self.results
        self.busy = True

        def run():
            try:
                results.put((True, operation(*args)))
            except RuntimeError as error:
                results.put((False, str(error)))
            except Exception as error:
                logging.error("Unexpected Wi-Fi operation failure: %s", type(error).__name__)
                results.put((False, "Unexpected Wi-Fi error; check logs"))

        threading.Thread(target=run, daemon=True).start()

    def begin(self):
        self.cancel_input()
        self.results = SimpleQueue()
        self.networks = []
        self.mode = "list"
        self.password = ""
        self.status = "Scanning for networks..."
        self.start_job(scan_networks)

    def update_result(self):
        try:
            success, result = self.results.get_nowait()
        except Empty:
            return
        self.busy = False
        if not success:
            self.status = result
            self.app.inform("Wi-Fi", self.status)
        elif self.mode == "list":
            self.networks = result
            self.app.selected = 0
            self.status = "" if result else "No Wi-Fi networks found"
            if not result:
                self.app.inform("Wi-Fi", self.status)
        else:
            self.password = ""
            self.status = "Connected"
            self.app.go_to("settings")
            self.app.say("Connection successful")
            return True

    def items(self):
        return [network.ssid for network in self.networks]

    def menu_rects(self):
        heights = [
            max(37, ceil((len(wrap_text(network.ssid, self.list_label_font, 600))
                          * self.list_label_font.get_height() + 24) / 3))
            for network in self.networks
        ]
        return visible_list_rows(heights, self.app.selected, 39, 205, gap=6)

    def activate(self):
        if self.busy or not self.networks:
            return
        self.network = self.networks[self.app.selected]
        self.password = ""
        self.show_password = False
        self.charset = self.character = 0
        self.mode = "password"
        self.status = ""

    def back_to_list(self):
        self.password = ""
        self.mode = "list"
        self.status = ""

    def toggle_password(self):
        self.show_password = not self.show_password

    def select_charset(self, index):
        self.charset = index
        self.character = 0

    def add_character(self):
        if len(self.password) < 64:
            self.password += self.character_sets[self.charset][self.character]
        else:
            self.status = "Password is limited to 64 characters"
            self.app.inform("Wi-Fi", self.status)

    def delete_character(self):
        self.password = self.password[:-1]

    def clear_password(self):
        self.password = ""

    def connect(self):
        if self.busy or self.network is None:
            return
        if "802.1X" in self.network.security:
            self.status = "Enterprise Wi-Fi is not supported"
            self.app.inform("Wi-Fi", self.status)
            return
        if self.network.security and not self.password:
            self.status = "Enter a password first"
            self.app.inform("Wi-Fi", self.status)
            return
        self.status = "Connecting..."
        self.start_job(connect_network, self.network, self.password)

    def repeat_target(self):
        for modal in (self.charset_menu, self.options):
            if modal.is_open:
                return modal
        return self

    def repeat_state(self):
        return self.mode, self.busy

    @property
    def repeat_keys(self):
        if self.mode == "password":
            return () if self.busy else ("1", "2", "UP", "DOWN", "LEFT", "RIGHT")
        return super().repeat_keys

    def navigate(self, key):
        if self.charset_menu.is_open:
            self.charset_menu.navigate(key)
            return
        if self.options.is_open:
            self.options.navigate(key)
            return
        if self.busy and self.mode == "password":
            return
        if self.mode == "list":
            if key in ("BACK", "4"):
                self.app.go_to("settings")
            elif key in ("UP", "1", "DOWN", "2") and self.networks:
                self.app.selected = (self.app.selected + (
                    -1 if key in ("UP", "1") else 1
                )) % len(self.networks)
            elif key in ("SELECT", "3"):
                self.activate()
        elif key == "BACK":
            self.back_to_list()
        elif key in ("LEFT", "UP", "1", "RIGHT", "DOWN", "2"):
            self.character = (self.character + (-1 if key in ("LEFT", "UP", "1") else 1)) % len(
                self.character_sets[self.charset]
            )
        elif key in ("SELECT", "3"):
            self.add_character()
        elif key == "4":
            self.options.open()

    def input_down(self, key, source):
        if (self.mode == "password" and not self.busy and not self.options.is_open
                and not self.charset_menu.is_open
                and key in ("3", "SELECT")):
            if self.press_source is None:
                self.press_source = source
                self.select_button.press()
            return True
        return False

    def input_up(self, key, source):
        if source == self.press_source:
            self.press_source = None
            self.select_button.release()

    def cancel_input(self):
        self.press_source = None
        self.select_button.cancel()
        self.options.close()
        self.charset_menu.close()

    def click(self, position):
        if self.charset_menu.is_open:
            self.charset_menu.click(position)
            return
        if self.options.is_open:
            self.options.click(position)
            return
        if self.busy and self.mode == "password":
            return
        if self.mode == "list":
            for index, rect in self.menu_rects():
                if rect.collidepoint(position):
                    self.app.selected = index
                    self.activate()
                    return
        for index in range(4):
            if self.shortcut_rect(index).collidepoint(position):
                if self.mode == "password" and index == 2:
                    self.select_button.press()
                else:
                    self.navigate(str(index + 1))
                return

    def mouse_up(self, position):
        self.select_button.release(self.shortcut_rect(2).collidepoint(position))

    def draw(self):
        if self.update_result():
            self.app.pages["settings"].draw()
            return
        self.select_button.update()
        self.draw_frame("Connect to Wi-Fi" if self.mode == "list" else "Enter Password")
        if self.mode == "list":
            self.draw_networks()
            self.draw_footer(("UP", "DOWN", "SELECT", "BACK"))
        else:
            self.draw_password()
            self.draw_footer(("LEFT", "RIGHT", "SELECT", "MENU"))
            self.options.draw("")
            self.charset_menu.draw("")
        self.present()

    def draw_networks(self):
        rows = self.menu_rects()
        for index, row in rows:
            rect = pygame.Rect(row.x * 3, row.y * 3, row.width * 3, row.height * 3)
            selected = index == self.app.selected
            fill = HOME_BLUE if selected else HOME_TILE
            self.draw_selection_card(rect, selected)
            self.draw_icon(0, (rect.x + LIST_TEXT_PADDING + 54, rect.centery),
                           self.accent if selected else WHITE, fill)
            font = self.list_label_font
            lines = limited_lines(wrap_text(self.networks[index].ssid, font, 600),
                                  font, 600, max(1, (rect.height - 24) // font.get_height()))
            y = rect.centery - len(lines) * font.get_height() // 2
            for line in lines:
                self.text(line, font, WHITE, (rect.x + 216, y))
                y += font.get_height()
            if self.networks[index].security:
                x, y = rect.x + 180, rect.centery
                pygame.draw.arc(self.canvas, WHITE, (x - 11, y - 25, 22, 29), 0, 3.14, 5)
                pygame.draw.rect(self.canvas, WHITE, (x - 15, y - 4, 30, 25), border_radius=4)
            self.draw_list_chevron(rect)
        self.draw_list_scroll_indicators(rows, len(self.networks), 39, 205)
        self.draw_status()

    def draw_password(self):
        self.draw_icon(0, (140, 180), self.accent, HOME_BACKGROUND)
        name = self.network.ssid if self.network is not None else ""
        name_surface = self.label_font.render(
            fit_list_text(name, self.label_font, 690), True, WHITE,
        )
        self.canvas.blit(name_surface, name_surface.get_rect(midleft=(210, 180)))
        self.panel(pygame.Rect(30, 270, 900, 95), (4, 17, 26), self.accent, 24, 6)
        visible = self.password if self.show_password else "*" * len(self.password)
        while self.label_font.size(visible)[0] > 820:
            visible = visible[1:]
        self.text(visible + "|", self.label_font, WHITE, (54, 289))
        current = self.character_sets[self.charset][self.character]
        self.text(f"Character: {current}  ({self.character_names[self.charset]})",
                  self.character_font, WHITE, (480, 400), centered=True)
        self.draw_status()

    def draw_status(self):
        if self.status:
            text = self.detail_font.render(self.status, True, WHITE)
            if text.get_width() > 900:
                text = pygame.transform.smoothscale(text, (900, text.get_height()))
            self.canvas.blit(text, text.get_rect(center=(480, 565)))
