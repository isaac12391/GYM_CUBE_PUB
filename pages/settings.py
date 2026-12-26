import logging
import math
import sqlite3

import pygame

from config import HOME_BACKGROUND, HOME_BLUE, HOME_TILE, WHITE
from database import convert_weight
from pages.base import ListPage, ReferencePage, SetFlowPage, visible_list_rows
from typography import LIST_TEXT_PADDING, text_font
from ui import MenuButton, ModalMenu


DESTRUCTIVE = (224, 109, 102)
DESTRUCTIVE_FILL = (72, 27, 30)


class SettingsPage(ReferencePage):
    def __init__(self, app):
        super().__init__(app)
        self.label_font = self.list_label_font
        self.clear_menu = ModalMenu(self, "Clear all?", (
            MenuButton("Cancel"),
            MenuButton("Clear workouts and history", app.clear_workouts_and_sessions,
                       "destructive"),
        ), vertical=True)

    def items(self):
        return ["Wi-Fi", "Updates", "About", "System", "Clear All"]

    @staticmethod
    def row_rect(index):
        return pygame.Rect(2, 39 + index * 43, 316, 37)

    def menu_rects(self):
        return visible_list_rows([37] * len(self.items()), self.app.selected,
                                 39, 205, gap=6)

    def activate(self):
        selected = self.app.selected
        if selected == 0:
            self.app.pages["wifi"].begin()
            self.app.go_to("wifi")
        elif selected == 1:
            self.app.go_to("updates")
            self.app.pages["updates"].begin()
        elif selected == 2:
            self.app.inform("About", "GYM CUBE - PiTFT")
        elif selected == 3:
            self.app.go_to("system_settings")
        else:
            self.clear_menu.open("Deletes all workouts and sessions")

    def navigate(self, key):
        if self.clear_menu.is_open:
            self.clear_menu.navigate(key)
            return
        super().navigate({"1": "UP", "2": "DOWN", "3": "SELECT", "4": "BACK"}.get(key, key))

    def click(self, position):
        if self.clear_menu.is_open:
            self.clear_menu.click(position)
            return
        for index, key in enumerate(("UP", "DOWN", "SELECT", "BACK")):
            if self.shortcut_rect(index).collidepoint(position):
                self.navigate(key)
                return
        super().click(position)

    def repeat_target(self):
        return self.clear_menu if self.clear_menu.is_open else self

    def cancel_input(self):
        self.clear_menu.close()

    def draw(self):
        self.draw_frame("SETTINGS")
        rows = self.menu_rects()
        for index, row in rows:
            rect = pygame.Rect(row.x * 3, row.y * 3, row.width * 3, row.height * 3)
            selected = index == self.app.selected
            destructive = index == 4
            if destructive:
                fill = DESTRUCTIVE_FILL if selected else HOME_TILE
                color = DESTRUCTIVE
                self.panel(rect, fill, DESTRUCTIVE, radius=24,
                           width=6 if selected else 3)
            else:
                fill = HOME_BLUE if selected else HOME_TILE
                color = self.accent if selected else WHITE
                self.draw_selection_card(rect, selected)
            self.draw_icon(index, (rect.x + LIST_TEXT_PADDING + 54, rect.centery),
                           color, fill)
            self.text(self.items()[index], self.label_font, DESTRUCTIVE if destructive else WHITE,
                      (rect.x + 216, rect.centery - self.label_font.get_height() // 2))
            self.draw_list_chevron(rect, DESTRUCTIVE if destructive else WHITE)

        self.draw_list_scroll_indicators(rows, len(self.items()), 39, 205)
        for index, label in enumerate(("UP", "DOWN", "SELECT", "HOME")):
            rect = self.shortcut_rect(index)
            rect = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
            self.draw_footer_panel(label, rect)
            self.draw_footer_content(label, rect, WHITE)
        self.clear_menu.draw("Deletes all workouts and sessions")
        self.present()

    def draw_icon(self, index, center, color, fill):
        x, y = center
        if index == 0:
            dot_y = y + 25
            for radius in (46, 28):
                points = [
                    (round(x + radius * math.cos(angle)),
                     round(dot_y - radius * math.sin(angle)))
                    for angle in (math.pi / 4 + step * math.pi / 32 for step in range(17))
                ]
                pygame.draw.lines(self.canvas, color, False, points, 7)
                for point in (points[0], points[-1]):
                    pygame.draw.circle(self.canvas, color, point, 3)
            pygame.draw.circle(self.canvas, color, (x, dot_y), 7)
        elif index in (1, 2):
            pygame.draw.circle(self.canvas, color, center, 32, 5)
            if index == 1:
                pygame.draw.line(self.canvas, color, (x, y - 20), (x, y + 16), 6)
                pygame.draw.lines(self.canvas, color, False,
                                  [(x - 12, y + 5), (x, y + 18), (x + 12, y + 5)], 6)
            else:
                pygame.draw.circle(self.canvas, color, (x, y - 16), 4)
                pygame.draw.line(self.canvas, color, (x, y - 3), (x, y + 18), 6)
        elif index == 3:
            points = []
            for step in range(32):
                angle = step * math.tau / 32
                radius = 34 if step % 4 in (0, 1) else 26
                points.append((x + math.cos(angle) * radius, y + math.sin(angle) * radius))
            pygame.draw.polygon(self.canvas, color, points)
            pygame.draw.circle(self.canvas, fill, center, 18)
            pygame.draw.circle(self.canvas, color, center, 11, 4)
        else:
            pygame.draw.rect(self.canvas, color, (x - 24, y - 22, 48, 52), 5,
                             border_radius=4)
            pygame.draw.line(self.canvas, color, (x - 30, y - 29), (x + 30, y - 29), 5)


class SettingsListPage(ListPage):
    repeat_keys = ("1", "2", "UP", "DOWN")

    def navigate(self, key):
        super().navigate({"1": "UP", "2": "DOWN", "3": "SELECT", "4": "BACK"}.get(key, key))


class SystemSettingsPage(SettingsListPage):
    title = "SYSTEM"
    back_page = "settings"

    def items(self):
        app = self.app
        weight = app.db.body_weight(app.unit)
        weight_label = "Not set" if weight is None else f"{weight:.1f} {app.unit}"
        return [
            f"Units: {app.unit}", f"Rest: {app.rest_length // 60} min",
            "Button controls", "About", f"Font size: {app.font_settings.size}",
            f"Body weight: {weight_label}",
        ]

    def activate(self):
        app = self.app
        if app.selected == 0:
            app.cycle_unit()
        elif app.selected == 1:
            app.cycle_rest_length()
        elif app.selected == 2:
            app.inform("Button controls", "Up / Down / Select / Back")
        elif app.selected == 3:
            app.inform("About", "GYM CUBE - PiTFT")
        elif app.selected == 4:
            app.cycle_font_size()
        else:
            app.pages["body_weight"].begin()
            app.go_to("body_weight")


class BodyWeightPage(SetFlowPage):
    back_page = "system_settings"
    repeat_keys = ("1", "2", "UP", "DOWN", "LEFT", "RIGHT")

    def __init__(self, app):
        super().__init__(app)
        self.value_font = text_font("result")
        self.detail_font = text_font("secondary")
        self.weight = 0.0

    def begin(self):
        saved = self.app.db.body_weight(self.app.unit)
        self.weight = round(saved if saved is not None
                            else convert_weight(70, "kg", self.app.unit), 1)

    def navigate(self, key):
        if key in ("1", "DOWN", "LEFT"):
            self.weight = round(max(0.5, self.weight - 0.5), 1)
        elif key in ("2", "UP", "RIGHT"):
            self.weight = round(min(1000, self.weight + 0.5), 1)
        elif key in ("3", "SELECT"):
            try:
                self.app.db.set_body_weight(self.weight, self.app.unit)
            except sqlite3.Error:
                logging.exception("Could not save body weight")
                self.app.inform("Settings", "Could not save body weight")
                return
            self.app.go_to("system_settings")
            self.app.selected = 5
        elif key in ("4", "BACK"):
            self.app.go_to("system_settings")
            self.app.selected = 5

    def draw(self):
        self.canvas.fill(HOME_BACKGROUND)
        self.draw_header("BODY WEIGHT")
        self.text(f"{self.weight:.1f} {self.app.unit}", self.value_font, WHITE,
                  (480, 245), centered=True)
        self.text("Used for future workout XP", self.detail_font, self.muted,
                  (480, 390), centered=True)
        self.draw_footer(("-", "+", "SAVE", "BACK"))
        self.present()
