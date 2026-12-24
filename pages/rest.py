import logging
import math
import sqlite3
import time

import pygame

from config import WHITE
from pages.base import SetFlowPage
from typography import text_font, ui_font


class RestPage(SetFlowPage):
    repeat_keys = ("2", "3", "UP", "DOWN", "LEFT", "RIGHT")
    back_page = "exercises"
    primary_footer_labels = (*SetFlowPage.primary_footer_labels, "SKIP")

    def __init__(self, app):
        super().__init__(app)
        self.timer_font = ui_font(98)
        self.summary_font = text_font("primary")
        self.next_font = text_font("secondary")
        self.manual_selection = None

    def items(self):
        return ["" if self.manual_selection is not None else "Previous",
                "-15 s", "+15 s", "Skip"]

    def edit_previous_set(self):
        if self.manual_selection is not None:
            return
        app = self.app
        try:
            if app.session_id is None:
                raise ValueError("No active workout session")
            sets = app.db.session_exercise_sets(
                app.session_id, app.exercise_data().name, app.unit
            )
            if not sets:
                raise ValueError("No completed set to edit")
        except (sqlite3.Error, ValueError):
            logging.exception("Could not load previous workout set")
            app.inform("Workout", "Could not load previous set")
            return
        app.go_to("workout")
        app.pages["workout"].begin_edit(*sets[-1], return_page="rest")

    def draw_footer_content(self, label, rect, color):
        if label not in ("-", "+"):
            super().draw_footer_content(label, rect, color)
            return
        icon_rect = rect.inflate(0, -(rect.height * 2 // 5))
        icon_rect.centerx -= 18
        super().draw_footer_content(label, icon_rect, color)
        self.text(
            "15", self.footer_font, color,
            (rect.centerx + 24,
             rect.centery - self.footer_font.get_height() // 2),
            centered=True,
        )

    def start_manual(self):
        self.manual_selection = self.app.selected
        self.app.current_rest_length = 60
        self.app.rest_end = time.time() + 60
        self.app.go_to("rest")

    def activate(self):
        self.app.rest_end = 0
        if self.manual_selection is not None:
            selected = self.manual_selection
            self.manual_selection = None
            self.app.go_to("exercises")
            self.app.selected = selected
        else:
            self.app.next_set()

    def navigate(self, key):
        if key == "1":
            self.edit_previous_set()
        elif key in ("2", "DOWN", "LEFT"):
            self.app.rest_end = max(time.time(), self.app.rest_end - 15)
        elif key in ("3", "UP", "RIGHT"):
            self.app.rest_end = max(time.time(), self.app.rest_end) + 15
        elif key in ("4", "SELECT", "BACK"):
            self.activate()

    def draw(self):
        app = self.app
        remaining_seconds = max(0, app.rest_end - time.time())
        remaining = math.ceil(remaining_seconds)
        if remaining_seconds == 0:
            self.activate()
            app.pages[app.page].draw()
            return
        manual = self.manual_selection is not None
        if manual:
            self.draw_flow_frame(None, None, show_exercise_name=False)
            self.fitted_text("Timer", self.title_font, WHITE, self.header_rect(24, 780, 63))
        else:
            self.draw_flow_frame(None, None)
        center = (210, 360)
        radius = 194
        pygame.draw.circle(self.canvas, self.border, center, radius, 26)
        fraction = min(1, remaining_seconds / max(1, app.current_rest_length))
        start_angle = math.tau * (1 - fraction)
        angles = [
            start_angle + math.tau * fraction * i / 240 for i in range(241)
        ]
        if fraction == 1:
            pygame.draw.circle(self.canvas, self.success, center, radius, 26)
        else:
            points = [
                (center[0] + math.sin(angle) * edge,
                 center[1] - math.cos(angle) * edge)
                for edge, arc in ((radius, angles), (radius - 26, reversed(angles)))
                for angle in arc
            ]
            pygame.draw.polygon(self.canvas, self.success, points)
        timer_top = center[1] - (
            self.timer_font.get_height() + 8 + self.detail_font.get_height()
        ) // 2
        self.text(f"{remaining // 60:02d}:{remaining % 60:02d}", self.timer_font, WHITE,
                  (center[0], timer_top), centered=True)
        self.text("Resting", self.detail_font, self.muted,
                  (center[0], timer_top + self.timer_font.get_height() + 8),
                  centered=True)

        summary_rect = pygame.Rect(416, 266, 520, 110)
        self.panel(summary_rect, (20, 27, 33),
                   self.border, radius=24, width=4)
        if manual:
            summary = "Workout timer"
            next_label = "Return to workout"
        else:
            completed = app.completed_sets.get(app.exercise_data()[0], 0)
            summary = (f"{app.reps} reps" if app.exercise_data().kind == "reps_only"
                       else f"{app.reps} reps x {app.weight:.1f} {app.unit}")
            group = app.exercise_group()
            pending = app.pending_exercises(group)
            if len(group) > 1 and pending:
                next_label = "Next: Superset round"
            elif completed < app.set_target():
                next_label = f"Next: Set {completed + 1} of {app.set_target()}"
            else:
                next_label = "Next: Exercise complete"
        self.fitted_text(summary,
                         self.summary_font, WHITE, summary_rect.inflate(-28, -18),
                         centered=True)
        self.fitted_text(next_label, self.next_font, self.muted,
                         pygame.Rect(416, 394, 520, 70), centered=True)
        self.draw_footer(
            ("" if manual else "BACK", "-", "+", "Skip"),
            disabled=(0,) if manual else (),
        )
        self.present()
