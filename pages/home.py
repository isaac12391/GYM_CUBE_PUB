import math

import pygame

from config import HOME_BACKGROUND, HOME_BLUE, HOME_TILE, WHITE
from pages.base import ReferencePage
from progression import level_for_experience
from typography import text_font


LEVEL_GOLD = (218, 188, 104)


class HomePage(ReferencePage):
    repeat_keys = ("UP", "DOWN")

    def __init__(self, app):
        super().__init__(app)
        self.heading_font = text_font("title")
        self.label_font = text_font("primary")
        self.detail_font = text_font("secondary")
        self.level_font = text_font("caption")
        self.refresh()

    def refresh(self):
        self.level = level_for_experience(self.app.db.experience())

    def items(self):
        return ["Start Workout", "Create Workout", "History", "Settings"]

    @staticmethod
    def tile_rect(index):
        return pygame.Rect(2 + index * 80, 40, 77, 198)

    def menu_rects(self):
        return [(index, self.tile_rect(index)) for index in range(4)]

    def activate(self):
        app = self.app
        if app.selected == 0:
            app.go_to("workouts")
        elif app.selected == 1:
            app.go_to("create_workout")
        elif app.selected == 2:
            app.go_to("history")
        else:
            app.go_to("settings")

    def navigate(self, key):
        if key in ("1", "2", "3", "4"):
            self.app.selected = int(key) - 1
            self.activate()
        else:
            super().navigate(key)

    def draw(self):
        self.canvas.fill(HOME_BACKGROUND)
        blue = self.accent
        dy = self.header_center - 48
        pygame.draw.lines(self.canvas, blue, True, [
            (51, 24 + dy), (27, 37 + dy), (27, 60 + dy), (51, 73 + dy),
            (75, 60 + dy), (75, 37 + dy),
        ], 4)
        pygame.draw.lines(self.canvas, blue, False,
                          [(27, 37 + dy), (51, 50 + dy), (75, 37 + dy)], 4)
        pygame.draw.line(self.canvas, blue, (51, 50 + dy), (51, 73 + dy), 4)
        self.header_text("GYM CUBE", self.heading_font, WHITE, 96)
        status = self.header_rect(900, 54, 54)
        if self.app.battery is not None:
            status.move_ip(-129, 0)
        level = f"LV {self.level}"
        right = status.left - 24
        title_right = 96 + self.heading_font.size("GYM CUBE")[0] + 24
        width = min(self.level_font.size(level)[0] + 48, right - title_right)
        badge = self.header_rect(right - width, width, 54)
        self.panel(badge, HOME_BLUE, LEVEL_GOLD, radius=27, width=3)
        self.fitted_text(level, self.level_font, LEVEL_GOLD, badge.inflate(-18, 0), centered=True)
        connected = getattr(self.app.wifi_monitor, "connected", None)
        color = ((27, 241, 94) if connected is True else
                 (238, 88, 75) if connected is False else (165, 175, 180))
        x, y = status.centerx, status.centery + 12
        for radius in (26, 16):
            points = [
                (round(x + radius * math.cos(angle)),
                 round(y - radius * math.sin(angle)))
                for angle in (math.pi / 4 + step * math.pi / 32 for step in range(17))
            ]
            pygame.draw.lines(self.canvas, color, False, points, 4)
        pygame.draw.circle(self.canvas, color, (x, y), 3)

        labels = ("Start", "Create", "History", "Settings")
        details = ("Workout", "New workout", "Your progress", "Preferences")
        for index in range(4):
            rect = self.tile_rect(index)
            rect = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
            selected = index == self.app.selected
            fill = HOME_BLUE if selected else HOME_TILE
            self.draw_selection_card(rect, selected)
            label_font = self.fit_font(self.label_font, labels[index], rect.width - 12)
            detail_font = self.fit_font(self.detail_font, details[index], rect.width - 12)
            content_height = (114 + label_font.get_height() + 10
                              + detail_font.get_height())
            content_top = rect.centery - content_height // 2
            self.draw_icon(index, rect.centerx, content_top + 33, fill)
            self.text(labels[index], label_font, WHITE,
                      (rect.centerx, content_top + 114), centered=True)
            self.text(details[index], detail_font,
                      (175, 217, 237) if selected else self.muted,
                      (rect.centerx, content_top + 124 + label_font.get_height()),
                      centered=True)

        self.present()

    @staticmethod
    def fit_font(font, value, max_width):
        while font.size(value)[0] > max_width and font.get_height() > 1:
            font = pygame.font.Font(None, font.get_height() - 1)
        return font

    def draw_icon(self, index, x, y, fill):
        screen = self.canvas
        if index == 0:
            pygame.draw.polygon(screen, self.accent,
                                [(x - 23, y - 33), (x - 23, y + 33), (x + 34, y)])
        elif index == 1:
            pygame.draw.line(screen, WHITE, (x, y - 33), (x, y + 33), 10)
            pygame.draw.line(screen, WHITE, (x - 32, y), (x + 32, y), 10)
        elif index == 2:
            pygame.draw.arc(screen, WHITE, (x - 28, y - 29, 58, 58),
                            -math.pi * 0.8, math.pi * 0.9, 6)
            pygame.draw.polygon(screen, WHITE,
                                [(x - 33, y - 20), (x - 13, y - 14), (x - 29, y)])
            pygame.draw.lines(screen, WHITE, False,
                              [(x, y - 17), (x, y + 1), (x + 11, y + 10)], 5)
        else:
            points = []
            for step in range(40):
                angle = step * math.tau / 40
                radius = 31 if step % 5 in (0, 1, 2) else 24
                points.append((x + math.cos(angle) * radius, y + math.sin(angle) * radius))
            pygame.draw.polygon(screen, WHITE, points)
            pygame.draw.circle(screen, fill, (x, y), 16)
