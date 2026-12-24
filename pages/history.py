import logging
import sqlite3
from datetime import datetime, timedelta

import pygame

from config import LIGHT_BLUE, MUTED, WHITE, Exercise
from pages.base import ReferencePage, visible_list_rows
from typography import LIST_TEXT_PADDING, limited_lines, text_font, wrap_text
from ui import ListModal, MenuButton, ModalMenu, TapHoldButton


def format_weight(value):
    return f"{value:.2f}".rstrip("0").rstrip(".")


class HistoryPage(ReferencePage):
    back_page = "home"
    muted = (180, 203, 220)
    ranges = ("4W", "12W", "ALL")

    def __init__(self, app):
        super().__init__(app)
        self.view = "menu"
        self.sessions = []
        self.selected_session = None
        self.selected_exercise = None
        self.parent_view = "progress"
        self.exercises = []
        self.exercise_records = []
        self.range_index = 0
        self.label_font = self.list_label_font
        self.detail_font = text_font("secondary")
        self.small_font = text_font("caption")
        self.metric_font = text_font("result")
        self.metric_label_font = text_font("caption")
        self.workout_menu = ModalMenu(self, "", (
            MenuButton("Edit", self.open_logged_sets),
            MenuButton("Delete", self.delete_selected_exercise, "destructive"),
        ), vertical=True)
        self.delete_menu = ModalMenu(self, "Delete workout?", (
            MenuButton("No"),
            MenuButton("Yes", self.delete_selected_session, "destructive"),
        ), vertical=True)
        self.menu_button = TapHoldButton(self.open_workout_menu, self._back)
        self.press_source = None
        self.set_picker = ListModal(self, "Edit Sets", [], self.select_logged_set)
        self.editable_sets = []
        self.edit_exercise = None
        self.edit_selection = 0

    def refresh(self):
        self.cancel_input()
        self.view = "menu"
        self.app.selected = 0
        self.sessions = self.app.db.workout_history()
        self.app.history = self.app.db.recent_sets()
        self.exercises = self.app.db.exercise_names()

    def open_workout_menu(self):
        if self.view == "sessions":
            self.open_delete_confirmation()
            return
        self.workout_menu.buttons = (
            MenuButton("Edit", self.open_logged_sets,
                       enabled=bool(self.session_exercises)),
            MenuButton("Delete", self.delete_selected_exercise, "destructive",
                       enabled=bool(self.session_exercises)),
        )
        self.workout_menu.open()

    def open_logged_sets(self):
        if self.selected_session is None:
            raise RuntimeError("No history workout selected")
        self.edit_selection = self.app.selected
        name = self.session_exercises[self.app.selected][0]
        session_id = self.selected_session[0]
        self.editable_sets = self.app.db.session_exercise_sets(session_id, name, self.app.unit)
        snapshot = self.app.db.session_workout(session_id)
        exercises = [exercise for exercise, _ in snapshot[0]] if snapshot is not None else []
        catalog = self.app.pages["workout_builder"].exercise_catalog
        number = max(row[1] for row in self.editable_sets)
        reps = max(row[3] for row in self.editable_sets)
        self.edit_exercise = next(
            (exercise for exercise in exercises if exercise.name == name),
            catalog.get(name, Exercise(name, number, 1, reps, "weight_reps")),
        )._replace(sets=number)
        labels = []
        for _, set_number, weight, set_reps in self.editable_sets:
            detail = f"{set_reps} reps"
            if self.edit_exercise.kind != "reps_only":
                detail += f" x {weight:g} {self.app.unit}"
            labels.append(f"Set {set_number}: {detail}")
        self.set_picker.open(labels)

    def select_logged_set(self, _label):
        if self.selected_session is None or self.edit_exercise is None:
            raise RuntimeError("No history exercise selected for editing")
        row = self.editable_sets[self.set_picker.selected]
        editor = self.app.pages["history_set"]
        editor.begin(self.selected_session[0], self.edit_exercise, row)
        self.app.go_to("history_set")

    def return_from_edit(self):
        if self.selected_session is None:
            raise RuntimeError("No history workout to return to")
        session_id = self.selected_session[0]
        selected = self.edit_selection
        # Entering history refreshes its lists and resets navigation.
        self.app.go_to("history")
        self.selected_session = next(session for session in self.sessions
                                     if session[0] == session_id)
        self.view = "session"
        self.app.selected = min(selected, max(0, len(self.session_exercises) - 1))

    def open_delete_confirmation(self):
        if not self.sessions:
            self.app.inform("Workout history", "No workouts to delete")
            return
        self.delete_menu.open(self.sessions[self.app.selected][1])

    def delete_selected_session(self):
        session_id = self.sessions[self.app.selected][0]
        try:
            self.app.db.delete_completed_session(session_id)
        except (sqlite3.Error, ValueError):
            logging.exception("Could not delete completed workout")
            self.app.inform("Workout history", "Could not delete workout")
            return
        self.sessions = self.app.db.workout_history()
        self.app.history = self.app.db.recent_sets()
        self.exercises = self.app.db.exercise_names()
        self.app.selected = min(self.app.selected, max(0, len(self.sessions) - 1))
        self.app.say("Workout deleted")

    def delete_selected_exercise(self):
        if self.selected_session is None:
            raise RuntimeError("No history workout selected")
        session_id = self.selected_session[0]
        name = self.session_exercises[self.app.selected][0]
        try:
            self.app.db.delete_completed_session_exercise(session_id, name)
        except (sqlite3.Error, ValueError):
            logging.exception("Could not delete history exercise")
            self.app.inform("Workout history", "Could not delete exercise")
            return
        self.sessions = self.app.db.workout_history()
        self.selected_session = next(session for session in self.sessions
                                     if session[0] == session_id)
        self.app.history = self.app.db.recent_sets()
        self.exercises = self.app.db.exercise_names()
        self.app.selected = min(self.app.selected, max(0, len(self.session_exercises) - 1))
        self.app.say("Exercise deleted")

    def input_down(self, key, source):
        if (self.view in ("sessions", "session") and key == "4"
                and not any(modal.is_open for modal in (
                    self.workout_menu, self.delete_menu, self.set_picker))):
            if self.press_source is None:
                self.press_source = source
                self.menu_button.press()
            return True
        return False

    def input_up(self, key, source):
        if source == self.press_source:
            self.press_source = None
            self.menu_button.release()

    def cancel_input(self):
        self.press_source = None
        self.menu_button.cancel()
        self.workout_menu.close()
        self.delete_menu.close()
        self.set_picker.close()

    def repeat_target(self):
        if self.set_picker.is_open:
            return self.set_picker
        if self.delete_menu.is_open:
            return self.delete_menu
        if self.workout_menu.is_open:
            return self.workout_menu
        return self

    def items(self):
        if self.view == "menu":
            return ["Workouts", "Progress", "Stats"]
        if self.view == "sessions":
            return self.sessions
        if self.view == "session":
            return self.session_exercises
        if self.view == "progress":
            return self.exercises
        return []

    @property
    def session_exercises(self):
        if self.selected_session is None:
            return []
        return self.app.db.session_exercises(self.selected_session[0], self.app.unit)

    def _visible_indices(self, count):
        items = self.items()
        start = max(0, min(self.app.selected - count + 1, len(items) - count))
        return range(start, min(len(items), start + count))

    def menu_rects(self):
        width = 316 * 3 - 2 * LIST_TEXT_PADDING - 30
        if self.view not in ("menu", "sessions", "session", "progress"):
            return []
        if self.view in ("menu", "sessions", "progress"):
            height = 34 if self.view == "progress" else 47
            return visible_list_rows([height] * len(self.items()), self.app.selected,
                                     43, 197, gap=6)
        heights = []
        for item in self.items():
            exercise, set_count, _, best, _ = item
            label = exercise
            detail = f"{set_count} sets  -  best {format_weight(best)} {self.app.unit}"
            height = self.paired_list_height(label, detail, width,
                                             self.label_font, self.list_detail_font)
            if self.view == "session":
                height = min(height, 63)
            heights.append(max(46 if self.view == "session" else 49, height))
        return visible_list_rows(heights, self.app.selected,
                                 64 if self.view == "session" else 43, 197,
                                 gap=7 if self.view == "session" else 6)

    def activate(self):
        if self.view == "menu":
            self.view = ("sessions", "progress", "stats")[self.app.selected]
            self.app.selected = 0
            return
        if self.view == "sessions" and self.sessions:
            self.selected_session = self.sessions[self.app.selected]
            self.app.selected = 0
            self.view = "session"
            return
        if self.view == "session" and self.session_exercises:
            self._open_exercise(self.session_exercises[self.app.selected], "session")
            return
        if self.view == "progress" and self.exercises:
            self._open_exercise(self.exercises[self.app.selected], "progress")
            return
        if self.view == "exercise":
            self.view = "chart"
        elif self.view == "chart":
            self.view = "exercise"

    def _open_exercise(self, exercise, parent):
        self.selected_exercise = exercise[0] if isinstance(exercise, tuple) else exercise
        self.parent_view = parent
        self.exercise_records = self.app.db.exercise_history(self.selected_exercise, self.app.unit)
        self.range_index = 0
        self.app.selected = 0
        self.view = "exercise"

    def _back(self):
        if self.view == "menu":
            self.app.go_to("home")
        elif self.view in ("sessions", "progress", "stats"):
            self.view = "menu"
            self.app.selected = 0
        elif self.view == "session":
            self.view = "sessions"
            self.app.selected = next(
                (index for index, session in enumerate(self.sessions)
                 if session[0] == self.selected_session[0]), 0
            )
        elif self.view == "exercise":
            self.view = self.parent_view
            self.app.selected = 0
        elif self.view == "chart":
            self.view = "exercise"
            self.app.selected = 0

    def _change_range(self, step=1):
        self.range_index = (self.range_index + step) % len(self.ranges)

    @property
    def repeat_keys(self):
        return () if self.view in ("exercise", "chart", "stats") else super().repeat_keys

    def repeat_state(self):
        return self.view

    def navigate(self, key):
        if self.set_picker.is_open:
            self.set_picker.navigate(key)
            return
        if self.delete_menu.is_open:
            self.delete_menu.navigate(key)
            return
        if self.workout_menu.is_open:
            self.workout_menu.navigate(key)
            return
        if self.view in ("sessions", "session") and key == "4":
            self.open_workout_menu()
            return
        if key in ("1", "2", "3", "4"):
            if self.view in ("exercise", "chart"):
                actions = (
                    self._change_range,
                    lambda: setattr(self, "view",
                                    "chart" if self.view == "exercise" else "exercise"),
                    lambda: self._return_to_exercise_list(),
                    self._back,
                )
                actions[int(key) - 1]()
                return
            key = {"1": "UP", "2": "DOWN", "3": "SELECT", "4": "BACK"}[key]
        if key == "BACK":
            self._back()
        elif key == "UP":
            self.app.selected = (self.app.selected - 1) % max(1, len(self.items()))
        elif key == "DOWN":
            self.app.selected = (self.app.selected + 1) % max(1, len(self.items()))
        elif key == "SELECT":
            self.activate()

    def _return_to_exercise_list(self):
        self.view = self.parent_view
        self.app.selected = 0

    def click(self, position):
        if self.set_picker.is_open:
            self.set_picker.click(position)
            return
        if self.delete_menu.is_open:
            self.delete_menu.click(position)
            return
        if self.workout_menu.is_open:
            self.workout_menu.click(position)
            return
        for index in range(4):
            if self.shortcut_rect(index).collidepoint(position):
                if self.view in ("sessions", "session") and index == 3:
                    if self.press_source is None:
                        self.press_source = "mouse"
                        self.menu_button.press()
                else:
                    self.navigate(str(index + 1))
                return
        if self.view in ("exercise", "chart"):
            for index, rect in enumerate(self._range_rects()):
                if rect.collidepoint(position):
                    self.range_index = index
                    return
        super().click(position)

    def mouse_up(self, position):
        if self.press_source == "mouse":
            self.press_source = None
            self.menu_button.release(self.shortcut_rect(3).collidepoint(position))

    def draw(self):
        if self.view in ("sessions", "session"):
            self.menu_button.update()
        if self.view == "menu":
            self._draw_menu()
        elif self.view == "sessions":
            self._draw_sessions()
        elif self.view == "session":
            self._draw_session()
        elif self.view == "progress":
            self._draw_progress()
        elif self.view == "stats":
            self._draw_stats()
        elif self.view == "exercise":
            self._draw_exercise()
        else:
            self._draw_chart()

    def _frame(self, title, badge=""):
        if badge:
            self.draw_list_header(title, badge, self.small_font)
        else:
            self.draw_frame(title)

    def _card(self, index, rect):
        rect = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
        selected = index == self.app.selected
        self.draw_selection_card(rect, selected)
        return rect

    def _draw_menu(self):
        self.draw_frame("HISTORY")
        descriptions = (
            "Previous sessions and details",
            "Exercise performance over time",
            "Volume, sets and consistency",
        )
        rows = self.menu_rects()
        for index, rect in rows:
            self._draw_menu_item(index, rect, self.items()[index], descriptions[index],
                                 compact=True)
        self.draw_list_scroll_indicators(rows, len(self.items()))
        self.draw_footer(("UP", "DOWN", "SELECT", "HOME"))
        self.present()

    def _draw_menu_item(self, index, rect, label, description, compact=False):
        scaled = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
        self._draw_menu_card(scaled, index == self.app.selected)
        width = scaled.width - 2 * LIST_TEXT_PADDING - 30
        if compact:
            height = (scaled.height - 32) // 2
            text_rect = pygame.Rect(scaled.x + LIST_TEXT_PADDING, scaled.y + 12,
                                    width, height)
            self.fitted_text(label, self.label_font, WHITE, text_rect)
            text_rect.y += height + 8
            self.fitted_text(description, self.list_detail_font, self.muted, text_rect)
        else:
            self.draw_paired_list_text(scaled, label, description, self.label_font,
                                       self.list_detail_font, self.muted, width)
        self.draw_list_chevron(scaled)

    def _draw_menu_card(self, rect, selected):
        self.draw_selection_card(rect, selected)

    def _draw_sessions(self):
        self._frame("WORKOUTS")
        if not self.sessions:
            self.text("No completed workouts yet.", self.detail_font, self.muted,
                      (69, 370))
        rows = self.menu_rects()
        for index, rect in rows:
            session = self.sessions[index]
            _, workout, started, _, seconds, sets, exercises = session
            label = f"{workout} Day" if workout in ("Push", "Pull", "Legs") else workout
            description = (
                f"{self._date(started)}  -  {exercises} exercises"
                f"  -  {max(1, seconds // 60)} min"
            )
            self._draw_menu_item(index, rect, label, description, compact=True)
        self.draw_list_scroll_indicators(rows, len(self.sessions))
        self.draw_footer(("UP", "DOWN", "SELECT", "DELETE/BACK"))
        self.draw_footer_hold_progress(3, self.menu_button, "DELETE/BACK")
        if self.delete_menu.is_open:
            self.delete_menu.draw(self.sessions[self.app.selected][1])
        self.present()

    def _draw_session(self):
        session = self.selected_session
        title = session[1].upper() if session else "WORKOUT"
        self._frame(title, self._date(session[2]) if session else "")
        exercises = self.session_exercises
        sets = session[5]
        summary = (f"{len(exercises)} exercises  -  {sets} sets"
                   f"  -  {max(1, session[4] // 60)} min")
        self.fitted_text(summary, self.small_font, self.muted,
                         pygame.Rect(60, 114, 840, 54))
        if not exercises:
            self.text("No sets recorded.", self.detail_font, self.muted, (69, 335))
        rows = self.menu_rects()
        for index, rect in rows:
            scaled = self._card(index, rect)
            exercise, set_count, average, best, _ = exercises[index]
            detail = f"{set_count} sets  -  best {format_weight(best)} {self.app.unit}"
            self.draw_paired_list_text(scaled, exercise, detail,
                                       self.label_font, self.list_detail_font, self.muted,
                                       scaled.width - 2 * LIST_TEXT_PADDING - 30)
            self.draw_list_chevron(scaled)
        self.draw_list_scroll_indicators(rows, len(exercises), 64, 197)
        self.draw_footer(("UP", "DOWN", "SELECT", "MENU/BACK"))
        self.draw_footer_hold_progress(3, self.menu_button, "MENU/BACK")
        self.workout_menu.draw("")
        self.set_picker.draw()
        self.present()

    def _draw_progress(self):
        self._frame("PROGRESS", f"{len(self.exercises)} EXERCISES")
        if not self.exercises:
            self.text("Log sets to see progress.", self.detail_font, self.muted,
                      (69, 370))
        rows = self.menu_rects()
        for index, rect in rows:
            scaled = self._card(index, rect)
            width = scaled.width - 2 * LIST_TEXT_PADDING - 30
            lines = limited_lines(wrap_text(self.exercises[index], self.label_font, width),
                                  self.label_font, width,
                                  max(1, (scaled.height - 24) // self.label_font.get_height()))
            text_y = scaled.centery - len(lines) * self.label_font.get_height() // 2
            for line in lines:
                self.text(line, self.label_font, WHITE,
                          (scaled.x + LIST_TEXT_PADDING, text_y))
                text_y += self.label_font.get_height()
            self.draw_list_chevron(scaled)
        self.draw_list_scroll_indicators(rows, len(self.exercises))
        self.draw_footer(("UP", "DOWN", "SELECT", "BACK"))
        self.present()

    def _draw_stats(self):
        self._frame("STATS")
        sessions, sets, volume = self.app.db.progress(self.app.unit)
        self._metric_card(6, 165, "SESSIONS", sessions, width=312)
        self._metric_card(324, 165, "SETS", sets, width=312)
        self._metric_card(642, 165, f"VOLUME ({self.app.unit})", f"{volume:,.0f}", width=312)
        pygame.draw.line(self.canvas, self.border, (70, 385), (890, 385), 3)
        self.text("Training consistency", self.label_font, WHITE, (69, 412))
        self.text(f"{sessions} completed workouts logged", self.detail_font,
                  self.muted, (69, 465))
        self.text("Volume = weight x reps across all sets", self.detail_font,
                  self.muted, (69, 510))
        self.draw_footer(("UP", "DOWN", "SELECT", "BACK"))
        self.present()

    def _visible_records(self):
        records = self.exercise_records
        range_name = self.ranges[self.range_index]
        if range_name == "ALL":
            return records
        weeks = 4 if range_name == "4W" else 12
        cutoff = datetime.now() - timedelta(weeks=weeks)
        filtered = []
        for record in records:
            try:
                date = datetime.fromisoformat(record[2])
            except ValueError:
                continue
            if date >= cutoff:
                filtered.append(record)
        return filtered

    def _range_rects(self):
        return [
            pygame.Rect((300 + index * 126) // 3, 138 // 3, 114 // 3, 48 // 3)
            for index in range(3)
        ]

    def _draw_range_tabs(self):
        for index, label in enumerate(self.ranges):
            rect = self._range_rects()[index]
            scaled = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3,
                                 rect.height * 3)
            self.panel(scaled, (7, 45, 59) if index == self.range_index else (20, 29, 37),
                       self.accent if index == self.range_index else self.border,
                       radius=24, width=4)
            self.text(label, self.detail_font, WHITE,
                      (scaled.centerx, scaled.centery - self.detail_font.get_height() // 2),
                      centered=True)

    def _draw_exercise(self):
        title = (self.selected_exercise or "EXERCISE").upper()
        self._frame(title)
        self._draw_range_tabs()
        records = self._visible_records()
        best = max((row[4] for row in records), default=0)
        best_1rm = max((row[5] for row in records), default=0)
        self._metric_card(6, 210, "BEST", f"{format_weight(best)} {self.app.unit}",
                          width=468, height=150)
        self._metric_card(486, 210, "EST. 1RM", f"{best_1rm:.1f} {self.app.unit}",
                          width=468, height=150)
        if not records:
            self.text("No sessions in this range.", self.detail_font, self.muted,
                      (69, 390))
        recent = []
        used = 0
        for record in reversed(records[-3:]):
            value = f"{record[3]} sets {format_weight(record[4])} {self.app.unit}"
            lines = wrap_text(value, self.list_label_font, 414 - LIST_TEXT_PADDING)
            height = min(198, max(60, len(lines) * self.list_label_font.get_height() + 6,
                                  self.list_detail_font.get_height() + 6))
            if recent and used + 6 + height > 198:
                break
            recent.append((record, lines, height))
            used += height + (6 if len(recent) > 1 else 0)
        y = 390
        for record, lines, height in reversed(recent):
            self.panel(pygame.Rect(6, y, 948, height), (12, 21, 28), self.border,
                       radius=14, width=3)
            lines = limited_lines(lines, self.list_label_font, 414 - LIST_TEXT_PADDING,
                                  max(1, (height - 6) // self.list_label_font.get_height()))
            text_y = y + (height - len(lines) * self.list_label_font.get_height()) // 2
            self.text(self._date(record[2]), self.list_detail_font, self.muted,
                      (6 + LIST_TEXT_PADDING,
                       y + (height - self.list_detail_font.get_height()) // 2))
            for line in lines:
                self.text(line, self.list_label_font, WHITE, (540, text_y))
                text_y += self.list_label_font.get_height()
            y += height + 6
        self.draw_footer(("RANGE", "CHART", "EXERCISE", "BACK"))
        self.present()

    def _draw_chart(self):
        self._frame((self.selected_exercise or "EXERCISE").upper())
        self._draw_range_tabs()
        records = self._visible_records()
        plot = pygame.Rect(120, 249, 816, 330)
        self.fitted_text(f"Weight ({self.app.unit})", self.small_font, self.muted,
                         pygame.Rect(120, 196, 816, 42), centered=True)
        left, right, top, bottom = plot.left, plot.right, plot.top, plot.bottom
        values = [row[4] for row in records[-5:]]
        low = min(values, default=0)
        high = max(values, default=1)
        if high == low:
            low = max(0, low - 5)
            high += 5
        else:
            low = max(0, low - (high - low) * 0.25)
            high += (high - low) * 0.15
        for tick in range(4):
            y = bottom - tick * (bottom - top) // 3
            pygame.draw.line(self.canvas, (36, 52, 64), (left, y), (right, y), 2)
            label = f"{low + (high - low) * tick / 3:.0f}"
            self.fitted_text(label, self.small_font, self.muted,
                             pygame.Rect(6, y - 22, 96, 44), centered=True)
        pygame.draw.line(self.canvas, (104, 127, 144), (left, top), (left, bottom), 3)
        pygame.draw.line(self.canvas, (104, 127, 144), (left, bottom), (right, bottom), 3)
        if values:
            points = []
            for index, value in enumerate(values):
                x = left + index * (right - left) // max(1, len(values) - 1)
                y = bottom - int((value - low) / (high - low) * (bottom - top))
                points.append((x, y))
            if len(points) > 1:
                pygame.draw.lines(self.canvas, self.accent, False, points, 7)
            for point in points:
                pygame.draw.circle(self.canvas, self.accent, point, 10)
            dates = [self._date(row[2]).split()[:2] for row in records[-5:]]
            for point, date in zip(points, dates):
                label = self.small_font.render(" ".join(date), True, self.muted)
                x = max(6, min(point[0] - label.get_width() // 2,
                               self.canvas.get_width() - 6 - label.get_width()))
                self.canvas.blit(label, (x, bottom + 12))
        else:
            self.text("No sessions in this range.", self.detail_font, self.muted,
                      (left, top + 110))
        self.draw_footer(("RANGE", "TABLE", "EXERCISE", "BACK"))
        self.present()

    def _metric_card(self, x, y, label, value, width=276, height=184):
        rect = pygame.Rect(x, y, width, height)
        self.panel(rect, (15, 25, 32), self.border, radius=23, width=4)
        gap = 12
        text_height = self.metric_label_font.get_height() + gap + self.metric_font.get_height()
        text_y = rect.centery - text_height // 2
        self.fitted_text(label, self.metric_label_font, self.muted,
                         pygame.Rect(x + 27, text_y, width - 54,
                                     self.metric_label_font.get_height()))
        self.fitted_text(str(value), self.metric_font, WHITE,
                         pygame.Rect(x + 27, text_y + self.metric_label_font.get_height() + gap,
                                     width - 54, self.metric_font.get_height()))

    @staticmethod
    def _date(value):
        if not value:
            return "Unknown date"
        try:
            return datetime.fromisoformat(value).strftime("%a %d %b")
        except ValueError:
            return value[:10]
