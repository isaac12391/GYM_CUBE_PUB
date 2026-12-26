import time
import logging
import sqlite3
import os
from datetime import datetime
from queue import Empty, SimpleQueue

import pygame

from battery import BatteryMonitor
from config import BACKGROUND, DATABASE, HEADER_CENTER_Y, HEIGHT, PANEL_ALT, WHITE, WIDTH
from database import GymDatabase, convert_weight
from pages import create_pages
from pages.base import ReferencePage
from pages.charging import ChargingPage
from pages.notification import (LevelUpNotification, WorkoutProgressNotification,
                                WorkoutStartedNotification)
from typography import FONT_SIZES, FontSettings, ui_font, using_font_settings
from ui import InfoModal, MenuButton, ModalMenu, UI
from wifi import WifiMonitor
from update_supervisor import HealthReporter, INSTALL_EXIT

try:
    from gpiozero import Button, LED
    from gpiozero.exc import GPIODeviceError
except ImportError:
    Button = None
    LED = None
    GPIODeviceError = RuntimeError


class GymLogger(UI):
    def __init__(self, database_path=DATABASE, enable_gpio=True):
        self.db = GymDatabase(database_path)
        try:
            self.font_settings = FontSettings(self.db.font_size())
            self.unit = self.db.unit()
            self.rest_length = self.db.rest_length()
            with using_font_settings(self.font_settings):
                super().__init__()
        except (ValueError, sqlite3.Error, pygame.error):
            self.db.close()
            raise
        self.resume_prompt_session = self.db.unfinished_session()
        self.page = "home"
        self.selected = 0
        self.plan = ""
        self.active_exercises = []
        self.active_rests = []
        self.exercise_index = 0
        self.weight = 60.0
        self.reps = 8
        self.current_rest_length = 120
        self.rest_end = 0
        self.session_id = None
        self.started = 0
        self.set_count = 0
        self.volume = 0
        self.completed_sets = {}
        self.additional_sets = {}
        self.active_supersets = []
        self.exercise_values = {}
        self.history = []
        self.toast_text = ""
        self.workout_notification = False
        self.workout_award = None
        self.progress_notification = None
        self.toast_until = 0
        self.button_events = SimpleQueue()
        self.held_adjustments = {}
        self.gpio_buttons = {}
        self.gpio_pressed = set()
        self.blocked_gpio = set()
        self.blocked_inputs = set()
        self.sleeping = False
        self.charging_visible = False
        self.charging_dismissed = False
        self.backlight = None
        self.battery = None
        self.wifi_monitor = None
        self.display = self.screen
        self.reference_canvas = None
        self.modal_visible = False
        self.update_requested = False
        self.update_health = HealthReporter()
        with using_font_settings(self.font_settings):
            if enable_gpio and Button is not None:
                self.battery = BatteryMonitor()
                self.screen = pygame.Surface((WIDTH, HEIGHT))
                self.battery_font = ui_font(12)
            self.pages = create_pages(self)
            self.charging_page = ChargingPage(self)
            self.resume_page = ReferencePage(self)
            self.resume_page.accent = (0, 207, 222)
            self.resume_page.border = (63, 105, 127)
            self.resume_menu = ModalMenu(self.resume_page, "Unfinished Workout", (
                MenuButton("Continue workout", lambda: self.resolve_resume_prompt(0)),
                MenuButton("End workout", lambda: self.resolve_resume_prompt(1), "destructive"),
            ), vertical=True)
            self.info_page = ReferencePage(self)
            self.info = InfoModal(self.info_page, "Information")
            self.start_notification = WorkoutStartedNotification(self)
            self.progress_notification_page = WorkoutProgressNotification(self)
            self.level_up_notification_page = LevelUpNotification(self)
        if self.resume_prompt_session is not None:
            self.resume_menu.open(self.resume_prompt_session[1])
        if enable_gpio:
            self.setup_buttons()
        update_notice = os.environ.get("GYM_CUBE_UPDATE_NOTICE")
        if self.update_health.trial:
            self.go_to("updates")
            self.pages["updates"].show_trial()
        elif update_notice:
            self.go_to("updates")
            self.pages["updates"].show("Update status", update_notice)

    def cycle_font_size(self):
        sizes = tuple(FONT_SIZES)
        size = sizes[(sizes.index(self.font_settings.size) + 1) % len(sizes)]
        try:
            self.db.set_font_size(size)
        except sqlite3.Error:
            logging.exception("Could not save font size")
            self.inform("Settings", "Could not save font size")
            return
        self.font_settings.size = size

    def cycle_unit(self):
        unit = "lb" if self.unit == "kg" else "kg"
        try:
            self.db.set_unit(unit)
        except sqlite3.Error:
            logging.exception("Could not save weight unit")
            self.inform("Settings", "Could not save weight unit")
            return
        self.weight = convert_weight(self.weight, self.unit, unit)
        self.volume = convert_weight(self.volume, self.unit, unit)
        self.exercise_values = {
            index: (convert_weight(weight, self.unit, unit), reps)
            for index, (weight, reps) in self.exercise_values.items()
        }
        self.unit = unit

    def cycle_rest_length(self):
        rest = {60: 120, 120: 180, 180: 60}[self.rest_length]
        try:
            self.db.set_rest_length(rest)
        except sqlite3.Error:
            logging.exception("Could not save rest setting")
            self.inform("Settings", "Could not save rest setting")
            return
        self.rest_length = rest

    def clear_workouts_and_sessions(self):
        try:
            self.db.clear_workouts_and_sessions()
        except sqlite3.Error:
            logging.exception("Could not clear workouts and sessions")
            self.inform("Settings", "Could not clear workout data")
            return
        self.resume_prompt_session = None
        self.resume_menu.close()
        self.session_id = None
        self.plan = ""
        self.active_exercises = []
        self.active_rests = []
        self.active_supersets = []
        self.exercise_index = 0
        self.started = 0
        self.set_count = 0
        self.volume = 0
        self.rest_end = 0
        self.completed_sets = {}
        self.additional_sets = {}
        self.exercise_values = {}
        self.history = []
        self.held_adjustments.clear()
        self.say("Workout data cleared")

    def setup_buttons(self):
        # BCM pins in the physical left-to-right button order.
        if Button is None:
            print("gpiozero unavailable; mouse and keyboard controls remain enabled.")
            return
        for name, pin in {"1": 17, "2": 22, "3": 23, "4": 27}.items():
            try:
                button = Button(pin, pull_up=True, bounce_time=0.08)
                button.when_pressed = lambda key=name: self.button_events.put(key)
                button.when_released = lambda key=name: self.button_events.put(("release", key))
                self.gpio_buttons[name] = button
            except Exception as error:
                print(f"{name} GPIO{pin} unavailable: {error}")
        try:
            button = Button(16, pull_up=True, bounce_time=0.08)
            button.when_pressed = lambda: self.button_events.put("sleep")
            self.gpio_buttons["sleep"] = button
        except Exception as error:
            print(f"Sleep button GPIO16 unavailable: {error}")

    def toggle_sleep(self):
        if self.sleeping:
            self.backlight.on()
            self.sleeping = False
            return
        try:
            if self.backlight is None:
                self.backlight = LED(18, initial_value=True)
            self.backlight.off()
        except (GPIODeviceError, OSError) as error:
            print(f"Cannot turn off GPIO18 backlight: {error}")
            self.inform("Display", "Backlight control unavailable")
            return
        self.pages[self.page].cancel_input()
        self.held_adjustments.clear()
        self.blocked_gpio.update(self.gpio_pressed)
        self.sleeping = True
        self.charging_visible = False

    def handle_gpio_event(self, event):
        if event == "sleep":
            self.toggle_sleep()
            return
        if isinstance(event, tuple):
            key = event[1]
            self.gpio_pressed.discard(key)
            self.held_adjustments.pop(("gpio", key), None)
            if key in self.blocked_gpio:
                self.blocked_gpio.discard(key)
                self.blocked_inputs.discard(("gpio", key))
            elif not self.sleeping:
                self.input_up(key, ("gpio", key))
        else:
            self.gpio_pressed.add(event)
            if self.sleeping:
                self.blocked_gpio.add(event)
            elif event not in self.blocked_gpio:
                source = ("gpio", event)
                if not self.input_down(event, source):
                    self.hold_adjustment(source, event)

    def say(self, text):
        self.workout_notification = False
        self.toast_text = text
        self.toast_until = time.time() + 1.7

    def inform(self, title, summary):
        self.pages[self.page].cancel_input()
        self.blocked_gpio.update(self.gpio_pressed)
        self.blocked_inputs.update(self.held_adjustments)
        self.held_adjustments.clear()
        self.toast_until = 0
        self.workout_notification = False
        self.info.title = title
        self.info.open(summary)

    def go_to(self, page):
        if page not in self.pages:
            raise ValueError(f"Unknown page: {page}")
        self.pages[self.page].cancel_input()
        self.info.close()
        self.page = page
        self.held_adjustments.clear()
        self.selected = 0
        if page == "home":
            self.pages["home"].refresh()
        elif page == "history":
            self.pages["history"].refresh()
        if self.workout_notification:
            self.toast_until = 0
            self.workout_notification = False
        if page == "workout":
            self.pages["workout"].begin_set()
        elif page == "exercise_complete":
            self.pages["exercise_complete"].refresh()
        elif page == "complete":
            self.pages["complete"].refresh()

    def exercises(self):
        return self.active_exercises

    def exercise_data(self):
        return self.exercises()[self.exercise_index]

    def set_target(self, index=None):
        name, target, _, _, _ = self.exercises()[
            self.exercise_index if index is None else index
        ]
        return target + self.additional_sets.get(name, 0)

    def workout_groups(self):
        names = [exercise[0] for exercise in self.exercises()]
        groups = [[names.index(name) for name in group] for group in self.active_supersets]
        used = {index for group in groups for index in group}
        groups.extend([index] for index in range(len(names)) if index not in used)
        return sorted(groups, key=lambda group: min(group))

    def exercise_group(self):
        return next(group for group in self.workout_groups() if self.exercise_index in group)

    def pending_exercises(self, group):
        return [
            index for index in group
            if self.completed_sets.get(self.exercises()[index][0], 0)
            < self.set_target(index)
        ]

    def prepare_exercise(self, index):
        self.exercise_index = index
        self.weight, self.reps = self.exercise_values.get(
            index, (0.0 if self.exercise_data().kind == "reps_only" else 60.0,
                    self.exercise_data().low)
        )
        if self.exercise_data().kind == "reps_only":
            self.weight = 0.0

    def start_group(self, group):
        pending = self.pending_exercises(group)
        if not pending:
            self.inform("Workout", "All sets in this group complete")
            return
        index = min(pending, key=lambda index: self.completed_sets.get(
            self.exercises()[index][0], 0
        ))
        self.prepare_exercise(index)
        self.go_to("workout")

    def start_or_continue(self, plan):
        session = next((session for session in self.db.unfinished_sessions()
                        if session[1] == plan), None)
        if session is None:
            self.start(plan)
        elif session[0] == self.session_id:
            self.show_exercises()
        else:
            self.continue_unfinished_workout(session)

    def start(self, plan):
        workout = self.db.workout_exercises(plan)
        if not workout:
            self.inform("Workout", "Workout has no exercises")
            return
        self.plan = plan
        self.active_exercises = [exercise for exercise, _ in workout]
        self.active_rests = [rest for _, rest in workout]
        self.exercise_index = 0
        self.weight = 0.0 if self.exercises()[0].kind == "reps_only" else 60.0
        self.reps = self.exercises()[0].low
        self.completed_sets = {}
        self.additional_sets = {}
        self.rest_end = 0
        self.active_supersets = self.db.supersets(plan)
        self.exercise_values = {}
        self.set_count = 0
        self.volume = 0
        self.started = time.time()
        self.session_id = self.db.start_session(plan, workout, self.active_supersets)
        self.go_to("exercises")
        self.say(f"{plan} workout started")
        self.workout_notification = True
        self.toast_until = time.time() + 2.5

    def resolve_resume_prompt(self, choice=None):
        if self.resume_prompt_session is None:
            return
        if choice is None:
            choice = self.resume_menu.selected
        if choice == 0:
            self.continue_unfinished_workout()
            if self.resume_prompt_session is not None:
                self.resume_menu.open(self.resume_prompt_session[1])
        else:
            self.db.finish_unfinished_sessions()
            self.resume_prompt_session = None
            self.session_id = None
            self.go_to("home")
            self.say("Workout ended and saved")

    def continue_unfinished_workout(self, session=None):
        session_id, plan, started = (
            self.resume_prompt_session if session is None else session
        )
        snapshot = self.db.session_workout(session_id)
        if snapshot is None:
            self.inform("Workout", f"Cannot resume {plan}")
            return

        workout, groups = snapshot
        self.resume_prompt_session = None
        self.session_id = session_id
        self.plan = plan
        self.active_exercises = [exercise for exercise, _ in workout]
        self.active_rests = [rest for _, rest in workout]
        try:
            self.started = datetime.fromisoformat(started).timestamp()
        except (TypeError, ValueError, OSError):
            self.started = time.time()
        self.exercise_index = 0
        self.completed_sets = {}
        self.additional_sets = {}
        self.active_supersets = groups
        self.exercise_values = {}
        self.set_count = 0
        self.volume = 0

        exercise_indices = {
            exercise[0]: index for index, exercise in enumerate(self.exercises())
        }
        for exercise, set_number, weight, reps in self.db.session_sets(session_id, self.unit):
            self.completed_sets[exercise] = max(
                self.completed_sets.get(exercise, 0), set_number
            )
            self.set_count += 1
            self.volume += weight * reps
            if exercise in exercise_indices:
                self.exercise_values[exercise_indices[exercise]] = (weight, reps)

        for group in self.workout_groups():
            pending = self.pending_exercises(group)
            if not pending:
                continue
            if len(group) > 1:
                self.start_group(group)
            else:
                self.prepare_exercise(pending[0])
                self.go_to("workout")
            return
        if not self.exercises():
            self.go_to("exercises")
            return
        self.prompt_workout_completion()

    def save_set(self):
        name = self.exercise_data()[0]
        set_number = self.completed_sets.get(name, 0) + 1
        if self.exercise_data().kind == "reps_only":
            self.weight = 0.0
        unit = None if self.exercise_data().kind == "reps_only" else self.unit
        self.db.save_set(self.session_id, name, set_number, self.weight, self.reps, unit=unit)
        self.completed_sets[name] = set_number
        self.set_count += 1
        self.volume += self.weight * self.reps
        self.exercise_values[self.exercise_index] = (self.weight, self.reps)
        group = self.exercise_group()
        round_complete = all(
            self.completed_sets.get(self.exercises()[index][0], 0)
            >= min(set_number, self.set_target(index))
            for index in group
        )
        needs_rest = round_complete and bool(self.pending_exercises(group))
        self.current_rest_length = self.active_rests[self.exercise_index]
        self.rest_end = time.time() + self.current_rest_length if needs_rest else 0
        self.toast_until = 0
        if needs_rest:
            self.go_to("rest")
        else:
            self.next_set()

    def next_set(self):
        self.rest_end = 0
        group = self.exercise_group()
        if len(group) > 1:
            if self.pending_exercises(group):
                self.start_group(group)
            else:
                self.go_to("exercise_complete")
            return
        name = self.exercise_data()[0]
        if self.completed_sets.get(name, 0) < self.set_target():
            self.prepare_exercise(self.exercise_index)
            self.go_to("workout")
        else:
            self.go_to("exercise_complete")

    def next_exercise(self):
        groups = self.workout_groups()
        current = groups.index(self.exercise_group())
        for group in groups[current + 1:] + groups[:current]:
            if self.pending_exercises(group):
                self.start_group(group)
                return
        self.prompt_workout_completion()

    def prompt_workout_completion(self):
        if self.page != "exercise_complete":
            self.go_to("exercise_complete")
        self.pages["exercise_complete"].completion_menu.open()

    def add_set(self):
        name = self.exercise_data()[0]
        self.additional_sets[name] = self.additional_sets.get(name, 0) + 1
        self.go_to("workout")

    def skip_set(self):
        if self.session_id is None:
            raise RuntimeError("Cannot skip a set without an active workout session")
        index = self.exercise_index
        exercise = self.exercises()[index]
        name = exercise.name
        target = self.set_target(index)
        if self.completed_sets.get(name, 0) >= target:
            raise ValueError(f"No pending set to skip for {name}")

        updated_exercises = list(self.active_exercises)
        updated_exercises[index] = exercise._replace(sets=target - 1)
        self.db.update_session_workout(
            self.session_id, list(zip(updated_exercises, self.active_rests)),
            self.active_supersets,
        )
        self.active_exercises = updated_exercises
        self.additional_sets.pop(name, None)

        if self.completed_sets.get(name, 0) < self.set_target(index):
            self.start_group(self.exercise_group())
        elif any(self.pending_exercises(group) for group in self.workout_groups()):
            self.show_exercises()
        else:
            self.prompt_workout_completion()

    def show_exercises(self):
        selected = self.workout_groups().index(self.exercise_group())
        self.go_to("exercises")
        self.selected = selected

    def finish(self, destination="complete"):
        if self.session_id:
            award = self.db.finish_session_with_experience(
                self.session_id, int(time.time() - self.started)
            )
        else:
            award = None
        self.go_to(destination)
        self.rest_end = 0
        if award is not None:
            self.workout_award = award
            self.progress_notification = "progress"

    def dismiss_progress_notification(self):
        if self.progress_notification == "progress" and self.workout_award.leveled_up:
            self.progress_notification = "level_up"
        else:
            self.progress_notification = None
            self.workout_award = None

    def cancel_workout(self):
        if self.session_id:
            self.db.cancel_session(self.session_id)
        self.session_id = None
        self.started = 0
        self.set_count = 0
        self.volume = 0
        self.completed_sets = {}
        self.additional_sets = {}
        self.exercise_values = {}
        self.rest_end = 0
        self.go_to("home")
        self.say("Workout cancelled")

    def back(self):
        if self.page != "home":
            self.go_to(self.pages[self.page].back_page)

    def items(self):
        return self.pages[self.page].items()

    def activate(self):
        items = self.items()
        if items:
            self.selected = max(0, min(self.selected, len(items) - 1))
        self.pages[self.page].activate()

    def show_history(self):
        self.go_to("history")

    def navigate(self, key):
        if self.progress_notification:
            if key in ("3", "4", "SELECT", "BACK"):
                self.dismiss_progress_notification()
            return
        if self.info.is_open:
            self.info.navigate(key)
            return
        if self.resume_prompt_session is not None:
            self.resume_menu.navigate(key)
            if not self.resume_menu.is_open:
                self.resume_prompt_session = None
            return
        if (key in ("3", "4", "SELECT", "BACK")
                and key not in self.repeat_context()[1].repeat_keys):
            self.held_adjustments.clear()
        if self.workout_notification:
            self.toast_until = 0
            self.workout_notification = False
        self.pages[self.page].navigate(key)

    def click(self, position):
        if self.charging_visible:
            self.charging_visible = False
            self.charging_dismissed = True
            self.blocked_inputs.add("mouse")
            return True
        if self.progress_notification:
            if self.progress_notification_page.button_rect.collidepoint(position):
                self.dismiss_progress_notification()
            self.blocked_inputs.add("mouse")
            return True
        if self.info.is_open:
            self.info.click(position)
            self.blocked_inputs.add("mouse")
            return True
        if self.resume_prompt_session is not None:
            rects = [self.resume_menu.button_rect(i)
                     for i in range(len(self.resume_menu.buttons))]
            rects.extend(self.resume_menu.footer_rect(i) for i in range(4))
            if any(rect.collidepoint(position) for rect in rects):
                self.resume_menu.click(position)
                if not self.resume_menu.is_open:
                    self.resume_prompt_session = None
            return
        if self.workout_notification:
            self.toast_until = 0
            self.workout_notification = False
        self.pages[self.page].click(position)

    def input_down(self, key, source):
        if source in self.blocked_inputs or source in self.held_adjustments:
            return True
        if self.charging_visible:
            self.charging_visible = False
            self.charging_dismissed = True
            self.blocked_inputs.add(source)
            return True
        if self.progress_notification:
            self.blocked_inputs.add(source)
            self.navigate(key)
            return True
        if self.info.is_open:
            self.blocked_inputs.add(source)
            self.navigate(key)
            return True
        if self.resume_prompt_session is None:
            if self.workout_notification:
                self.toast_until = 0
                self.workout_notification = False
            if self.pages[self.page].input_down(key, source):
                return False
        self.navigate(key)
        return False

    def input_up(self, key, source):
        self.held_adjustments.pop(source, None)
        if source in self.blocked_inputs:
            self.blocked_inputs.discard(source)
            return
        if self.info.is_open:
            return
        self.pages[self.page].input_up(key, source)

    def mouse_up(self, position):
        self.held_adjustments.pop("mouse", None)
        if "mouse" in self.blocked_inputs:
            self.blocked_inputs.discard("mouse")
        elif not self.info.is_open:
            self.pages[self.page].mouse_up(position)

    def update_charging_view(self):
        state = getattr(self.battery, "charging", None)
        if state is False:
            self.charging_dismissed = False
        if self.sleeping or state is False:
            self.charging_visible = False
        elif state is True and not self.charging_dismissed and not self.charging_visible:
            self.pages[self.page].cancel_input()
            self.blocked_gpio.update(self.gpio_pressed)
            self.blocked_inputs.update(self.held_adjustments)
            self.held_adjustments.clear()
            self.charging_visible = True

    def repeat_context(self):
        page = self.pages[self.page]
        target = (self.info if self.info.is_open
                  else self.resume_menu if self.resume_prompt_session is not None
                  else page.repeat_target())
        return self.page, target, page.repeat_state()

    def movement_button(self, position):
        target = self.repeat_context()[1]
        for index in range(4):
            key = str(index + 1)
            if key in target.repeat_keys:
                rect = target.repeat_rect(index)
                if rect is not None and rect.collidepoint(position):
                    return key
        return None

    def hold_adjustment(self, source, key):
        context = self.repeat_context()
        if (not self.sleeping and not self.charging_visible
                and source not in self.blocked_inputs and key in context[1].repeat_keys):
            self.held_adjustments[source] = (
                key, context, time.monotonic() + 0.4,
            )

    def repeat_adjustments(self):
        now = time.monotonic()
        for source, (key, context, due) in list(self.held_adjustments.items()):
            if (self.sleeping or self.charging_visible or source in self.blocked_inputs
                    or self.repeat_context() != context):
                self.held_adjustments.pop(source, None)
            elif now >= due:
                self.navigate(key)
                if source in self.held_adjustments and self.repeat_context() == context:
                    self.held_adjustments[source] = (key, context, now + 0.075)
                else:
                    self.held_adjustments.pop(source, None)

    def draw(self):
        self.update_charging_view()
        self.reference_canvas = None
        self.modal_visible = False
        self.screen.fill(BACKGROUND)
        self.pages[self.page].draw()
        if self.resume_prompt_session is not None and not self.update_health.trial:
            self.draw_resume_prompt()
        if self.toast_text and time.time() < self.toast_until:
            if self.workout_notification:
                self.start_notification.draw()
            else:
                pygame.draw.rect(self.screen, PANEL_ALT, (20, 3, 280, 27), border_radius=7)
                self.text(self.toast_text[:31], 28, 9, self.small_font)
                self.reference_canvas = None
        if self.progress_notification == "progress":
            self.progress_notification_page.draw(self.workout_award)
        elif self.progress_notification == "level_up":
            self.level_up_notification_page.draw(self.workout_award.level)
        if self.info.is_open:
            source = self.reference_canvas if self.reference_canvas is not None else self.screen
            pygame.transform.scale(source, self.info_page.canvas.get_size(), self.info_page.canvas)
            self.info.draw()
            self.info_page.present()
        if self.charging_visible:
            self.charging_page.draw(self.battery.percent, self.battery.charging)
        if self.battery is not None:
            source = self.reference_canvas if self.reference_canvas is not None else self.screen
            if not self.charging_visible and not self.modal_visible:
                self.draw_battery(source)
            if source is not self.display:
                pygame.transform.smoothscale(source, (WIDTH, HEIGHT), self.display)
        pygame.display.flip()

    def draw_battery(self, surface):
        scale = surface.get_width() // WIDTH
        level = self.battery.percent
        charging = self.battery.charging is True
        color = WHITE if level is None else ((238, 88, 75) if level < 20 else (55, 205, 115))
        body = pygame.Rect((WIDTH - 34) * scale, 0, 24 * scale, 12 * scale)
        body.centery = HEADER_CENTER_Y * scale
        pygame.draw.rect(surface, color, body, 2 * scale, border_radius=3 * scale)
        pygame.draw.rect(surface, color,
                         (body.right, body.y + 3 * scale, 3 * scale, 6 * scale))
        if level is None and not charging:
            with using_font_settings(self.font_settings):
                font = self.battery_font if scale == 1 else ui_font(12 * scale)
            text = font.render("?", True, WHITE)
            surface.blit(text, text.get_rect(center=body.center))
        elif level is not None:
            pygame.draw.rect(surface, color,
                             (body.x + 3 * scale, body.y + 3 * scale,
                              round(18 * scale * max(0, min(level, 100)) / 100), 6 * scale))
        if charging:
            pygame.draw.polygon(surface, (238, 88, 75), [
                (body.x + 13 * scale, body.y + 3 * scale),
                (body.x + 10 * scale, body.y + 6 * scale),
                (body.x + 12 * scale, body.y + 6 * scale),
                (body.x + 11 * scale, body.y + 9 * scale),
                (body.x + 15 * scale, body.y + 5 * scale),
                (body.x + 13 * scale, body.y + 5 * scale),
            ])

    def mouse_position(self, position):
        return position

    def draw_resume_prompt(self):
        pygame.transform.scale(self.screen, self.resume_page.canvas.get_size(),
                               self.resume_page.canvas)
        self.resume_menu.draw(self.resume_prompt_session[1])
        self.resume_page.present()

    def close(self):
        try:
            if self.wifi_monitor is not None:
                self.wifi_monitor.close()
            if self.battery is not None:
                self.battery.close()
            if self.backlight is not None:
                self.backlight.on()
                self.backlight.close()
            for button in self.gpio_buttons.values():
                button.close()
        finally:
            self.db.close()
            pygame.quit()

    def run(self):
        keys = {
            pygame.K_ESCAPE: "BACK", pygame.K_BACKSPACE: "BACK",
            pygame.K_UP: "UP", pygame.K_w: "UP",
            pygame.K_DOWN: "DOWN", pygame.K_s: "DOWN",
            pygame.K_RETURN: "SELECT", pygame.K_SPACE: "SELECT",
            pygame.K_LEFT: "LEFT", pygame.K_RIGHT: "RIGHT",
            pygame.K_1: "1", pygame.K_2: "2",
            pygame.K_3: "3", pygame.K_4: "4",
        }
        running = True
        try:
            if self.wifi_monitor is None:
                self.wifi_monitor = WifiMonitor()
            pygame.mouse.set_visible(False)
            while running:
                self.update_charging_view()
                for event in pygame.event.get():
                    if event.type == pygame.QUIT:
                        running = False
                    elif self.update_health.trial:
                        continue
                    elif self.sleeping:
                        continue
                    elif event.type == pygame.KEYDOWN and event.key in keys:
                        source = ("keyboard", event.key)
                        if not self.input_down(keys[event.key], source):
                            self.hold_adjustment(source, keys[event.key])
                    elif event.type == pygame.KEYUP:
                        source = ("keyboard", event.key)
                        self.held_adjustments.pop(source, None)
                        if event.key in keys:
                            self.input_up(keys[event.key], source)
                    elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                        position = self.mouse_position(event.pos)
                        if position[1] < 0:
                            continue
                        context = self.repeat_context()
                        key = self.movement_button(position)
                        dismissed = self.click(position)
                        if not dismissed and key is not None and self.repeat_context() == context:
                            self.hold_adjustment("mouse", key)
                    elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
                        self.mouse_up(self.mouse_position(event.pos))
                    elif event.type == pygame.MOUSEMOTION and "mouse" in self.held_adjustments:
                        key = self.held_adjustments["mouse"][0]
                        if self.movement_button(self.mouse_position(event.pos)) != key:
                            self.held_adjustments.pop("mouse", None)
                    elif event.type == pygame.WINDOWFOCUSLOST:
                        self.held_adjustments.clear()
                        self.pages[self.page].cancel_input()
                while True:
                    try:
                        key = self.button_events.get_nowait()
                    except Empty:
                        break
                    if not self.update_health.trial:
                        self.handle_gpio_event(key)
                if self.sleeping:
                    if self.page == "rest" and time.time() >= self.rest_end:
                        self.pages["rest"].activate()
                    self.clock.tick(5)
                else:
                    self.repeat_adjustments()
                    self.draw()
                    if self.update_health.tick(self.db.unit):
                        self.pages["updates"].show("Update complete", "Update verified successfully")
                        self.go_to("updates")
                    self.clock.tick(30)
                if self.update_requested:
                    running = False
        finally:
            self.close()
        if self.update_requested:
            raise SystemExit(INSTALL_EXIT)
