import math

import pygame

from config import WHITE
from pages.base import SetFlowPage
from progression import strength_ratio
from typography import text_font
from ui import ListModal, MenuButton, ModalMenu, TapHoldButton


class CompletePage(SetFlowPage):
    ranges = ("Last 6 Sessions", "Last 12 Sessions", "Last 24 Sessions", "All Time")
    primary_footer_labels = (*SetFlowPage.primary_footer_labels, "MENU/HOME", "HOME")

    def __init__(self, app):
        super().__init__(app)
        self.metric_font = text_font("result")
        self.metric_label_font = text_font("caption")
        self.delta_font = text_font("caption")
        self.small_font = text_font("caption")
        self.sessions = []
        self.session_index = 0
        self.exercises = []
        self.exercise_index = 0
        self.records = []
        self.strength = None
        self.range_index = 0
        self.metric_index = 1
        self.view = "summary"
        self.range_modal = ListModal(self, "Chart Range", self.ranges, self.set_range)
        self.menu = ModalMenu(self, "Workout Menu", (
            MenuButton("Volume", lambda: self.set_metric(1)),
            MenuButton("Max Weight", lambda: self.set_metric(2)),
        ), vertical=True)
        self.menu_button = TapHoldButton(self.menu.open, lambda: self.app.go_to("home"))
        self.press_source = None

    def refresh(self):
        self.sessions = self.app.db.completed_workout_summaries(self.app.unit)
        self.session_index = next(
            (i for i, session in enumerate(self.sessions) if session[0] == self.app.session_id),
            0,
        )
        self.view = "summary"
        self.range_index = 0
        self.metric_index = 1
        self.menu.close()
        self.range_modal.close()
        self.load_session()

    def load_session(self):
        self.exercises = (
            self.app.db.session_exercises(self.sessions[self.session_index][0], self.app.unit)
            if self.sessions else []
        )
        self.exercise_index = 0
        self.load_records()

    def load_records(self):
        self.records = (
            self.app.db.completed_exercise_metrics(
                self.exercises[self.exercise_index][0], self.sessions[self.session_index][0],
                self.app.unit,
            ) if self.exercises else []
        )
        self.strength = self.exercise_strength() if self.exercises else None

    def set_range(self, option):
        self.range_index = self.ranges.index(option)

    def set_metric(self, metric_index):
        self.metric_index = metric_index

    def show_summary(self):
        self.cancel_input()
        self.view = "summary"

    def show_chart(self):
        if not self.exercises:
            self.app.inform("Workout", "No exercises recorded")
            return
        self.view = "chart"

    def browse_exercises(self, direction):
        if not self.exercises:
            return
        self.exercise_index = max(0, min(len(self.exercises) - 1,
                                         self.exercise_index + direction))
        self.load_records()

    def activate(self):
        if self.view == "summary":
            self.show_chart()
        else:
            self.cancel_input()
            self.range_modal.open()
            self.range_modal.selected = self.range_index

    repeat_keys = ("1", "2", "UP", "DOWN", "LEFT", "RIGHT")

    def repeat_target(self):
        for modal in (self.menu, self.range_modal):
            if modal.is_open:
                return modal
        return self

    def repeat_state(self):
        return self.view

    def input_down(self, key, source):
        if (key == "4" and self.view == "chart" and not self.menu.is_open
                and not self.range_modal.is_open):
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

    def navigate(self, key):
        if self.menu.is_open:
            self.menu.navigate(key)
        elif self.range_modal.is_open:
            self.range_modal.navigate(key)
        elif self.view == "chart" and key in ("1", "UP", "LEFT"):
            self.browse_exercises(-1)
        elif self.view == "chart" and key in ("2", "DOWN", "RIGHT"):
            self.browse_exercises(1)
        elif key in ("SELECT", "3"):
            self.activate()
        elif key == "4" and self.view == "summary":
            self.app.go_to("home")
        elif key == "4" and self.view == "chart":
            self.menu.open()
        elif key == "BACK":
            if self.view == "chart":
                self.show_summary()
            else:
                self.app.go_to("home")

    def click(self, position):
        if self.menu.is_open:
            self.menu.click(position)
        elif self.range_modal.is_open:
            self.range_modal.click(position)
        else:
            for index in range(4):
                if self.shortcut_rect(index).collidepoint(position):
                    if index == 3 and self.view == "chart":
                        if self.press_source is None:
                            self.press_source = "mouse"
                            self.menu_button.press()
                    else:
                        self.navigate(str(index + 1))
                    return

    def mouse_up(self, position):
        if self.press_source == "mouse":
            self.press_source = None
            self.menu_button.release(self.shortcut_rect(3).collidepoint(position))

    def draw(self):
        previous_page = self.app.page
        self.menu_button.update()
        if self.app.page != previous_page:
            self.app.pages[self.app.page].draw()
            return
        if self.view == "summary":
            self.draw_summary()
        else:
            self.draw_chart()
        self.menu.draw("")
        if self.menu.is_open:
            self.draw_metric_selection()
        self.range_modal.draw()
        if self.range_modal.is_open:
            _, rows = self.range_modal.list_layout()
            row = self.range_index - self.range_modal.scroll
            if 0 <= row < len(rows):
                self.draw_selection_tick(rows[row])
        self.present()

    def draw_metric_selection(self):
        self.draw_selection_tick(self.menu.button_rect(self.metric_index - 1))

    def draw_selection_tick(self, button):
        rect = pygame.Rect(0, 0, 72, 72)
        rect.midright = (button.right * 3 - 18, button.centery * 3)
        self.draw_footer_content("SELECT", rect, self.success)

    def draw_summary(self):
        self.draw_frame("Workout Complete")
        if not self.sessions:
            self.fitted_text("No completed workouts", self.detail_font, self.muted,
                             pygame.Rect(30, 250, 900, 70), centered=True)
            self.draw_footer(("", "", "CHART", "HOME"), disabled=(0, 1))
            return
        session = self.sessions[self.session_index]
        previous = (self.sessions[self.session_index + 1]
                    if self.session_index + 1 < len(self.sessions) else None)
        date = session[2][:10] if session[2] else "Unknown date"
        self.fitted_text(f"{session[1]}  -  {date}", self.detail_font,
                         self.muted, pygame.Rect(24, 93, 912, 48), centered=True)
        pygame.draw.line(self.canvas, self.border, (480, 150), (480, 602), 3)
        pygame.draw.line(self.canvas, self.border, (36, 375), (924, 375), 3)
        values = (f"{session[3] // 60} min", str(session[4]), str(session[5]),
                  f"{session[6]:,.1f}".rstrip("0").rstrip(".") + f" {self.app.unit}")
        labels = ("DURATION", "EXERCISES", "SETS", "VOLUME")
        for index, (label, value) in enumerate(zip(labels, values)):
            x = 240 + 480 * (index % 2)
            delta = None
            suffix = " min" if index == 0 else f" {self.app.unit}" if index == 3 else ""
            if previous is not None:
                delta = (session[3] // 60 - previous[3] // 60 if index == 0
                         else session[index + 3] - previous[index + 3])
            label_rect, value_rect, change_rect = self.summary_metric_layout(
                x, 150 + 225 * (index // 2), 225, bool(delta)
            )
            self.fitted_text(label, self.metric_label_font, self.muted, label_rect,
                             centered=True)
            self.draw_summary_icon(index, x + 180, value_rect.centery)
            self.fitted_text(value, self.metric_font, WHITE, value_rect, centered=True)
            if delta is not None:
                self.draw_delta(delta, suffix, change_rect)
        self.draw_footer(("", "", "CHART", "HOME"), disabled=(0, 1))

    def draw_delta(self, delta, suffix, rect):
        if delta == 0:
            return
        color = self.success if delta > 0 else (255, 108, 108)
        label = f"{delta:+g}{suffix}"
        width = min(rect.width, self.delta_font.size(label)[0] + 30)
        badge = pygame.Rect(rect.x, rect.y, width, rect.height)
        badge.centerx = rect.centerx
        pygame.draw.rect(self.canvas, color, badge, 3, border_radius=20)
        self.fitted_text(label, self.delta_font, color, badge.inflate(-12, -2), centered=True)

    def visible_records(self):
        limit = (6, 12, 24, None)[self.range_index]
        return self.records[-limit:] if limit else self.records

    def exercise_strength(self):
        body_weight = self.app.db.body_weight()
        if body_weight is None:
            return None
        name = self.exercises[self.exercise_index][0]
        sets = self.app.db.session_exercise_sets(
            self.sessions[self.session_index][0], name, "kg"
        )
        best = max((weight * (1 + min(reps, 12) / 30)
                    for _, _, weight, reps in sets), default=0)
        return strength_ratio(name, best, body_weight)

    def draw_chart(self):
        name = self.exercises[self.exercise_index][0]
        self.draw_list_header(name, f"{self.exercise_index + 1} / {len(self.exercises)}",
                              self.badge_font)
        values = [record[self.metric_index] for record in self.visible_records()]
        plot = pygame.Rect(120, 166, 798, 310)
        high = max(values, default=0)
        high = high * 1.15 if high > 0 else 1
        for tick in range(5):
            y = plot.bottom - tick * plot.height // 4
            pygame.draw.line(self.canvas, self.border, (plot.left, y), (plot.right, y), 2)
            self.fitted_text(f"{high * tick / 4:,.0f}", self.small_font, self.muted,
                             pygame.Rect(6, y - 18, 102, 36), centered=True)
        pygame.draw.line(self.canvas, self.muted, plot.bottomleft, plot.topleft, 3)
        pygame.draw.line(self.canvas, self.muted, plot.bottomleft, plot.bottomright, 3)
        if values:
            points = [
                (plot.left + (index * plot.width // max(1, len(values) - 1)
                              if len(values) > 1 else plot.width // 2),
                 plot.bottom - round(value / high * plot.height))
                for index, value in enumerate(values)
            ]
            if len(points) > 1:
                shade = pygame.Surface(self.canvas.get_size(), pygame.SRCALPHA)
                pygame.draw.polygon(shade, (0, 190, 235, 45),
                                    [plot.bottomleft, *points, plot.bottomright])
                self.canvas.blit(shade, (0, 0))
                pygame.draw.lines(self.canvas, self.accent, False, points, 6)
            for point in points:
                pygame.draw.circle(self.canvas, self.accent, point, 9)
                pygame.draw.circle(self.canvas, WHITE, point, 9, 2)
            step = max(1, math.ceil(len(values) / 6))
            for index, point in enumerate(points):
                if index % step == 0 or index == len(points) - 1:
                    self.fitted_text(str(index + 1), self.small_font, self.muted,
                                     pygame.Rect(point[0] - 25, 480, 50, 36), centered=True)
        metric_label = "Volume" if self.metric_index == 1 else "Max Weight"
        ratio = self.strength
        metric_width = 500 if ratio is not None else 798
        self.fitted_text(f"{metric_label} ({self.app.unit})  -  {self.ranges[self.range_index]}",
                         self.small_font, self.muted, pygame.Rect(120, 112, metric_width, 36),
                         centered=True)
        if ratio is not None:
            self.fitted_text(f"Strength {ratio:.0%}", self.small_font, self.accent,
                             pygame.Rect(630, 112, 288, 36), centered=True)
        self.fitted_text("Session", self.small_font, self.muted,
                         pygame.Rect(120, 516, 798, 36), centered=True)
        if len(self.records) >= 2:
            previous, current = (self.records[-2][self.metric_index],
                                 self.records[-1][self.metric_index])
            self.fitted_text(f"Previous: {previous:,.1f}".rstrip("0").rstrip(".")
                             + f" {self.app.unit}", self.small_font, WHITE,
                             pygame.Rect(36, 566, 420, 42))
            delta = current - previous
            percent = f" ({delta / previous:+.0%})" if previous else ""
            self.fitted_text(f"{delta:+,.1f}".rstrip("0").rstrip(".")
                             + f" {self.app.unit}{percent}", self.small_font,
                             self.success if delta > 0 else (
                                 (255, 108, 108) if delta < 0 else self.muted
                             ), pygame.Rect(486, 566, 438, 42), centered=True)
        self.draw_controls(("BACK", "NEXT", "RANGE", "MENU/HOME"))
        self.draw_footer_hold_progress(3, self.menu_button, "MENU/HOME")

    def draw_controls(self, labels):
        self.draw_footer(labels)

    def draw_summary_icon(self, index, x, y):
        if index == 0:
            pygame.draw.circle(self.canvas, self.accent, (x, y), 27, 6)
            pygame.draw.lines(self.canvas, self.accent, False,
                              [(x, y - 18), (x, y), (x + 14, y + 9)], 6)
        elif index == 1:
            pygame.draw.line(self.canvas, self.accent, (x - 30, y), (x + 30, y), 6)
            for offset, height in ((-26, 22), (-16, 38), (16, 38), (26, 22)):
                pygame.draw.line(self.canvas, self.accent, (x + offset, y - height // 2),
                                 (x + offset, y + height // 2), 7)
        elif index == 2:
            for offset in (-14, 0, 14):
                pygame.draw.lines(self.canvas, self.accent, False,
                                  [(x - 25, y + offset), (x, y + offset + 13),
                                   (x + 25, y + offset)], 6)
            pygame.draw.lines(self.canvas, self.accent, False,
                              [(x - 25, y - 14), (x, y - 27), (x + 25, y - 14)], 6)
        else:
            for offset, height in ((-20, 22), (0, 37), (20, 52)):
                pygame.draw.rect(self.canvas, self.accent,
                                 (x + offset - 6, y + 26 - height, 12, height),
                                 border_radius=4)
