import logging
import sqlite3

import pygame

from config import WHITE
from pages.base import SetFlowPage
from typography import text_font, ui_font


class WorkoutPage(SetFlowPage):
    repeat_keys = ("1", "2", "UP", "DOWN", "LEFT", "RIGHT")
    back_page = "exercises"
    primary_footer_labels = (*SetFlowPage.primary_footer_labels, "NEXT")

    def __init__(self, app):
        super().__init__(app)
        self.value_font = ui_font(112)
        self.card_label_font = text_font("primary")
        self.card_detail_font = text_font("secondary")
        self.history_font = text_font("caption")
        self.active_field = "reps"
        self.previous_weight = app.weight
        self.previous_reps = None
        self.previous_sets = []
        self.editing_set = None
        self.edit_return_values = None
        self.edit_original_values = None
        self.edit_return_page = "exercises"

    @property
    def exercise(self):
        return self.app.exercise_data()

    @property
    def target(self):
        return self.app.set_target()

    @property
    def weight(self):
        return self.app.weight

    @weight.setter
    def weight(self, value):
        self.app.weight = value

    @property
    def reps(self):
        return self.app.reps

    @reps.setter
    def reps(self, value):
        self.app.reps = value

    def begin_set(self):
        self.editing_set = None
        self.edit_return_values = None
        self.edit_original_values = None
        self.edit_return_page = "exercises"
        self.active_field = "reps"
        previous = self.app.exercise_values.get(self.app.exercise_index)
        self.previous_weight = previous[0] if previous is not None else self.app.weight
        self.previous_reps = previous[1] if previous is not None else None
        self.previous_sets = (
            self.app.db.recent_previous_exercise_sets(
                self.app.session_id, self.app.exercise_data().name
            )
            if self.app.session_id is not None else []
        )

    def begin_edit(self, set_id, number, weight, reps, *, return_page="exercises"):
        self.editing_set = (set_id, number)
        self.edit_return_values = (self.app.weight, self.app.reps)
        self.edit_original_values = (weight, reps)
        self.edit_return_page = return_page
        self.app.weight = weight
        self.app.reps = reps

    def save_edited_set(self):
        app = self.app
        if self.editing_set is None or app.session_id is None:
            raise RuntimeError("No active set selected for editing")
        name = app.exercise_data().name
        reps_only = app.exercise_data().kind == "reps_only"
        weight = 0.0 if reps_only else app.weight
        unit = None if reps_only else app.unit
        try:
            sets = app.db.update_session_set(
                app.session_id, self.editing_set[0], name, weight, app.reps,
                unit, app.unit,
            )
        except (sqlite3.Error, ValueError):
            logging.exception("Could not update workout set")
            app.inform("Workout", "Could not save set")
            return
        app.volume = sum(set_weight * set_reps for _, _, set_weight, set_reps in sets)
        latest = next((set_weight, set_reps)
                      for exercise, _, set_weight, set_reps in reversed(sets)
                      if exercise == name)
        app.exercise_values[app.exercise_index] = latest
        app.weight, app.reps = latest
        self.editing_set = None
        self.edit_return_values = None
        self.edit_original_values = None
        self.return_from_edit()

    def return_from_edit(self):
        if self.edit_return_page == "rest":
            self.app.go_to("rest")
        else:
            self.app.show_exercises()

    def activate(self):
        if self.active_field == "reps" and self.exercise.kind != "reps_only":
            self.active_field = "weight"
        else:
            if self.editing_set is not None:
                self.save_edited_set()
            else:
                self.app.save_set()

    def repeat_state(self):
        return self.active_field

    def navigate(self, key):
        if key in ("1", "DOWN", "LEFT"):
            self.adjust_active_field(-1)
        elif key in ("2", "UP", "RIGHT"):
            self.adjust_active_field(1)
        elif key in ("3", "SELECT"):
            self.activate()
        elif key in ("4", "BACK"):
            if self.active_field == "weight":
                self.active_field = "reps"
            else:
                self.cancel_edit()

    def cancel_edit(self):
        if self.edit_return_values is not None:
            self.app.weight, self.app.reps = self.edit_return_values
        self.editing_set = None
        self.edit_return_values = None
        self.edit_original_values = None
        self.return_from_edit()

    def adjust_active_field(self, direction):
        if self.active_field == "reps":
            self.reps = max(1, self.reps + direction)
        else:
            self.weight = max(0, self.weight + direction * 0.5)

    def draw(self):
        app = self.app
        name, _, low_reps, high_reps, kind = self.exercise
        target = self.target
        is_reps = self.active_field == "reps"
        reps_only = kind == "reps_only"
        number = (self.editing_set[1] if self.editing_set is not None
                  else app.completed_sets.get(name, 0) + 1)
        self.draw_editor_frame(f"Set {number} / {target}")
        card_height, history_gap, history_height = 387, 30, 66
        content_height = card_height + history_gap + history_height
        header_bottom = self.header_rect(0, 0, 63).bottom
        footer_top = self.shortcut_rect(0).top * 3
        content_top = (header_bottom + footer_top - content_height) // 2
        reps_rect = pygame.Rect(18, content_top, 924 if reps_only else 453, card_height)
        reps_details = [f"Target: {low_reps} - {high_reps}"]
        if self.edit_original_values is not None:
            reps_details.append(f"Saved: {self.edit_original_values[1]}")
        elif self.previous_reps is not None:
            reps_details.append(f"Previous: {self.previous_reps}")
        self.draw_value_card(reps_rect, "Reps", self.reps, reps_details,
                             self.active_field == "reps")
        if not reps_only:
            weight_detail = (
                f"Saved: {self.edit_original_values[0]:.1f}"
                if self.edit_original_values is not None
                else f"Previous: {self.previous_weight:.1f}"
            )
            self.draw_value_card(
                pygame.Rect(489, content_top, 453, card_height),
                f"Weight ({app.unit})", f"{self.weight:.1f}",
                [weight_detail], self.active_field == "weight",
            )
        history_area = pygame.Rect(18, reps_rect.bottom + history_gap, 924, history_height)
        self.draw_previous_sets(history_area, reps_only)
        self.draw_footer(("-", "+", "Next" if is_reps and not reps_only else "Save",
                          "Back"))
        self.present()

    def draw_editor_frame(self, badge):
        self.draw_flow_frame(None, None, badge)

    def draw_previous_sets(self, area, reps_only):
        if not self.previous_sets:
            self.fitted_text("No previous sets", self.history_font, self.muted, area,
                             centered=True)
            return
        labels = []
        for weight, reps, unit in self.previous_sets[-4:]:
            if reps_only:
                labels.append(f"{reps} reps")
            else:
                unit_label = unit if unit is not None else "kg"
                labels.append(f"{reps} x {weight:g} {unit_label}")
        visible = []
        used = 0
        for label in reversed(labels):
            width = min(area.width, max(120, self.history_font.size(label)[0] + 36))
            needed = width + (9 if visible else 0)
            if used + needed > area.width:
                break
            visible.append((label, width))
            used += needed
        x = area.centerx - used // 2
        for label, width in reversed(visible):
            rect = pygame.Rect(x, area.y, width, area.height)
            self.panel(rect, (20, 27, 33), self.border, radius=30, width=3)
            self.fitted_text(label, self.history_font, WHITE, rect.inflate(-24, -12),
                             centered=True)
            x = rect.right + 9

    def draw_value_card(self, rect, label, value, details, selected):
        self.draw_selection_card(rect, selected)
        self.text(label, self.card_label_font, WHITE,
                  (rect.centerx, rect.y + 22), centered=True)
        value_surface = self.value_font.render(str(value), True, WHITE)
        self.canvas.blit(value_surface, value_surface.get_rect(
            center=(rect.centerx, rect.centery - 10)
        ))
        line_height = self.card_detail_font.get_height() + 6
        y = rect.bottom - 26 - len(details) * line_height
        for detail in details:
            self.text(detail, self.card_detail_font, self.muted,
                      (rect.centerx, y), centered=True)
            y += line_height


class HistorySetPage(WorkoutPage):
    back_page = "history"

    def begin(self, session_id, exercise, row):
        self.session_id = session_id
        self._exercise = exercise
        set_id, number, weight, reps = row
        self.editing_set = (set_id, number)
        self.edit_original_values = (weight, reps)
        self.weight = weight
        self.reps = reps
        self.active_field = "reps"
        self.previous_sets = self.app.db.recent_previous_exercise_sets(session_id, exercise.name)

    @property
    def exercise(self):
        return self._exercise

    @property
    def target(self):
        return self.exercise.sets

    @property
    def weight(self):
        return self._weight

    @weight.setter
    def weight(self, value):
        self._weight = value

    @property
    def reps(self):
        return self._reps

    @reps.setter
    def reps(self, value):
        self._reps = value

    def draw_editor_frame(self, badge):
        self.draw_flow_frame(None, None, badge, exercise_name=self.exercise.name)

    def save_edited_set(self):
        if self.editing_set is None:
            raise RuntimeError("No history set selected for editing")
        reps_only = self.exercise.kind == "reps_only"
        try:
            self.app.db.update_session_set(
                self.session_id, self.editing_set[0], self.exercise.name,
                0.0 if reps_only else self.weight, self.reps,
                None if reps_only else self.app.unit, self.app.unit, completed=True,
            )
        except (sqlite3.Error, ValueError):
            logging.exception("Could not update history set")
            self.app.inform("Workout", "Could not save set")
            return
        self.app.pages["history"].return_from_edit()

    def cancel_edit(self):
        self.app.pages["history"].return_from_edit()
