import math

import pygame

from config import HOME_BACKGROUND, WHITE
from pages.base import SetFlowPage
from typography import text_font
from ui import MenuButton, ModalMenu


class ExerciseCompletePage(SetFlowPage):
    repeat_keys = ("UP", "DOWN")
    back_page = "exercises"

    def __init__(self, app):
        super().__init__(app)
        self.metric_font = text_font("result")
        self.metric_label_font = text_font("caption")
        self.change_font = text_font("caption")
        self.current_sets = []
        self.previous_sets = []
        self.completion_menu = ModalMenu(self, "Workout complete?", (
            MenuButton("Add Exercises", self.add_exercises),
            MenuButton("Finish Workout", self.app.finish),
        ), vertical=True)

    def add_exercises(self):
        self.app.show_exercises()
        self.app.pages["exercises"].open_add_categories()

    def repeat_target(self):
        return self.completion_menu if self.completion_menu.is_open else self

    def cancel_input(self):
        self.completion_menu.close()

    def refresh(self):
        app = self.app
        name = app.exercise_data()[0]
        self.current_sets = [
            (weight, reps) for exercise, _, weight, reps in
            app.db.session_sets(app.session_id, app.unit)
            if exercise == name
        ]
        self.previous_sets = app.db.previous_exercise_sets(app.session_id, name, app.unit)

    def items(self):
        return ["Next Exercise", "Add Set", "Exercise List"]

    def activate(self):
        if self.app.selected == 0:
            self.app.next_exercise()
        elif self.app.selected == 1:
            self.app.add_set()
        elif not any(self.app.pending_exercises(group)
                     for group in self.app.workout_groups()):
            self.app.prompt_workout_completion()
        else:
            self.app.show_exercises()

    def navigate(self, key):
        if self.completion_menu.is_open:
            self.completion_menu.navigate(key)
            return
        if key in ("1", "2"):
            return
        if key in ("3", "4"):
            self.app.selected = int(key) - 2
            self.activate()
        elif key == "BACK":
            self.app.show_exercises()
        else:
            super().navigate(key)

    def click(self, position):
        if self.completion_menu.is_open:
            self.completion_menu.click(position)
        else:
            super().click(position)

    @staticmethod
    def format_number(value):
        return f"{value:,.1f}".rstrip("0").rstrip(".")

    def draw(self):
        app = self.app
        self.canvas.fill(HOME_BACKGROUND)
        self.draw_header(f"{app.exercise_data()[0]} - Complete")

        current = self.current_sets
        previous = self.previous_sets
        completed = app.completed_sets.get(app.exercise_data()[0], 0)
        reps = current[-1][1] if current else None
        weight = current[-1][0] if current else None
        volume = sum(weight * reps for weight, reps in current) if current else None
        old_reps = previous[-1][1] if previous else None
        old_weight = previous[-1][0] if previous else None
        old_volume = sum(weight * reps for weight, reps in previous) if previous else None
        values = (
            f"{completed} / {app.set_target()}",
            str(reps) if reps is not None else "-",
            f"{self.format_number(weight)} {app.unit}" if weight is not None else "-",
            f"{self.format_number(volume)} {app.unit}" if volume is not None else "-",
        )
        changes = (
            None,
            reps - old_reps if reps is not None and old_reps is not None else None,
            weight - old_weight if weight is not None and old_weight is not None else None,
            volume - old_volume if volume is not None and old_volume is not None else None,
        )
        labels = ("SETS", "LAST REPS", "LAST WEIGHT", "VOLUME")
        pygame.draw.line(self.canvas, self.border, (480, 125), (480, 605), 3)
        pygame.draw.line(self.canvas, self.border, (36, 365), (924, 365), 3)
        for index, (label, value, change) in enumerate(zip(labels, values, changes)):
            x = 240 + 480 * (index % 2)
            label_rect, value_rect, change_rect = self.summary_metric_layout(
                x, 125 + 240 * (index // 2), 240, bool(change)
            )
            self.fitted_text(label, self.metric_label_font, self.muted, label_rect,
                             centered=True)
            self.draw_metric_icon(index, x + 180, value_rect.centery)
            self.fitted_text(value, self.metric_font, WHITE, value_rect, centered=True)
            if index and previous and current:
                self.draw_change(value_rect.centerx, change_rect.y, change,
                                 app.unit if index > 1 else "")

        self.draw_footer(("", "", "Add Set", "SELECT"), disabled=(0, 1))
        self.completion_menu.draw("")
        self.present()

    def draw_change(self, x, y, change, unit):
        if change == 0:
            return
        label = f"{change:+g}" + (f" {unit}" if unit else "")
        color = self.success if change > 0 else (255, 108, 108)
        text_width = self.change_font.size(label)[0]
        rect = pygame.Rect(0, y, min(335, text_width + 28), 50)
        rect.centerx = x
        pygame.draw.rect(self.canvas, color, rect, 3, border_radius=20)
        self.fitted_text(label, self.change_font, color, rect.inflate(-16, -2),
                         centered=True)

    def draw_metric_icon(self, index, x, y):
        color = self.accent
        if index == 0:
            for offset in (-15, 0, 15):
                points = [(x - 25, y + offset), (x, y + offset + 13),
                          (x + 25, y + offset)]
                pygame.draw.lines(self.canvas, color, False, points, 6)
            pygame.draw.lines(self.canvas, color, False,
                              [(x - 25, y - 15), (x, y - 28), (x + 25, y - 15)], 6)
        elif index == 1:
            pygame.draw.arc(self.canvas, color, (x - 27, y - 27, 54, 54),
                            0.2, math.pi - 0.3, 6)
            pygame.draw.arc(self.canvas, color, (x - 27, y - 27, 54, 54),
                            math.pi + 0.2, math.tau - 0.3, 6)
            pygame.draw.lines(self.canvas, color, False,
                              [(x + 27, y - 27), (x + 27, y - 12),
                               (x + 12, y - 12)], 6)
            pygame.draw.lines(self.canvas, color, False,
                              [(x - 27, y + 27), (x - 27, y + 12),
                               (x - 12, y + 12)], 6)
        elif index == 2:
            pygame.draw.line(self.canvas, color, (x - 31, y), (x + 31, y), 7)
            for offset, height in ((-31, 24), (-20, 38), (20, 38), (31, 24)):
                pygame.draw.line(self.canvas, color, (x + offset, y - height // 2),
                                 (x + offset, y + height // 2), 8)
        else:
            for offset, height in ((-22, 24), (0, 38), (22, 54)):
                pygame.draw.rect(self.canvas, color,
                                 (x + offset - 6, y + 27 - height, 12, height),
                                 border_radius=4)
