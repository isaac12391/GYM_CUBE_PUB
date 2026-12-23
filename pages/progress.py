import pygame

from config import WHITE
from pages.base import ReferencePage
from typography import LIST_CHEVRON_SPACE, LIST_TEXT_PADDING, text_font


class ProgressPage(ReferencePage):
    def __init__(self, app):
        super().__init__(app)
        self.metric_font = text_font("result")
        self.metric_label_font = text_font("caption")

    def items(self):
        return ["Recent sets", "Back"]

    def menu_rects(self):
        return [
            (0, pygame.Rect(2, 112, 316, 39)),
            (1, pygame.Rect(2, 158, 316, 39)),
        ]

    def navigate(self, key):
        super().navigate({"1": "UP", "2": "DOWN", "3": "SELECT", "4": "BACK"}.get(key, key))

    def click(self, position):
        for index, key in enumerate(("UP", "DOWN", "SELECT", "BACK")):
            if self.shortcut_rect(index).collidepoint(position):
                self.navigate(key)
                return
        super().click(position)

    def activate(self):
        if self.app.selected == 0:
            self.app.show_history()
        else:
            self.app.go_to("home")

    def draw(self):
        self.draw_frame("PROGRESS")
        sessions, sets, volume = self.app.db.progress(self.app.unit)
        for index, (label, value) in enumerate(
            [("SESSIONS", sessions), ("SETS", sets),
             (f"VOLUME ({self.app.unit})", f"{volume:,.0f}")]
        ):
            rect = pygame.Rect(6 + index * 318, 132, 312, 168)
            self.panel(rect, (15, 25, 32), self.border, radius=23, width=4)
            height = self.metric_label_font.get_height() + 12 + self.metric_font.get_height()
            y = rect.centery - height // 2
            self.fitted_text(label, self.metric_label_font, self.muted,
                             pygame.Rect(rect.x + 27, y, rect.width - 54,
                                         self.metric_label_font.get_height()))
            self.fitted_text(str(value), self.metric_font, WHITE,
                             pygame.Rect(rect.x + 27, y + self.metric_label_font.get_height() + 12,
                                         rect.width - 54, self.metric_font.get_height()))
        for index, row in self.menu_rects():
            rect = pygame.Rect(row.x * 3, row.y * 3, row.width * 3, row.height * 3)
            selected = index == self.app.selected
            self.draw_selection_card(rect, selected)
            text_rect = rect.inflate(-2 * LIST_TEXT_PADDING, -24)
            text_rect.width -= LIST_CHEVRON_SPACE
            self.fitted_text(self.items()[index], self.list_label_font, WHITE, text_rect)
            self.draw_list_chevron(rect)
        self.draw_footer(("UP", "DOWN", "SELECT", "HOME"))
        self.present()
