import pygame

from config import WHITE
from pages.base import ReferencePage, visible_list_rows
from typography import LIST_TEXT_PADDING, text_font


class WorkoutsPage(ReferencePage):
    title = "SELECT WORKOUT"
    def __init__(self, app):
        super().__init__(app)
        self.label_font = self.list_label_font
        self.detail_font = self.list_detail_font
        self.count_font = text_font("caption")

    def items(self):
        return self.app.db.workout_names()

    @staticmethod
    def row_rect(index):
        return pygame.Rect(2, 43 + index * 53, 316, 46)

    def menu_rects(self):
        heights = [
            self.paired_list_height(plan, f"{len(self.app.db.workout_exercises(plan))} exercises",
                                    316 * 3 - 2 * LIST_TEXT_PADDING - 30,
                                    self.label_font, self.detail_font)
            for plan in self.items()
        ]
        return visible_list_rows(heights, self.app.selected, 43, 197)

    def activate(self):
        if self.items():
            self.app.start(self.items()[self.app.selected])
        else:
            self.app.inform("Workout", "Create a workout first")

    def navigate(self, key):
        super().navigate({"1": "UP", "2": "DOWN", "3": "SELECT", "4": "BACK"}.get(key, key))

    def click(self, position):
        for index, key in enumerate(("UP", "DOWN", "SELECT", "BACK")):
            if self.shortcut_rect(index).collidepoint(position):
                self.navigate(key)
                return
        super().click(position)

    def draw(self):
        self.draw_frame(self.title)
        if not self.items():
            self.text("Create a workout first", self.detail_font, self.muted,
                      (480, 300), centered=True)
        rows = self.menu_rects()
        for index, row in rows:
            plan = self.items()[index]
            rect = row
            rect = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
            selected = index == self.app.selected
            self.draw_card(rect, selected)
            label = plan
            count = len(self.app.db.workout_exercises(plan))
            detail = f"{count} exercises"
            self.draw_paired_list_text(rect, label, detail, self.label_font,
                                       self.detail_font, (194, 212, 234),
                                       rect.width - 2 * LIST_TEXT_PADDING - 30)
            self.draw_list_chevron(rect)
        self.draw_list_scroll_indicators(rows, len(self.items()))
        self.draw_footer(("UP", "DOWN", "SELECT", "HOME"))
        self.present()

    def draw_card(self, rect, selected):
        self.draw_selection_card(rect, selected)
