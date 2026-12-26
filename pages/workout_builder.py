import logging
import sqlite3
from dataclasses import replace
from math import ceil
from typing import NamedTuple

import pygame

from config import (HOME_BACKGROUND, PLANS, WHITE,
                    ExerciseType)
from pages.base import ReferencePage, visible_list_rows
from pages.reorder_modal import ExerciseReorderModal
from ui import ListModal, MenuButton, ModalMenu, TapHoldButton
from typography import LIST_TEXT_PADDING, limited_lines, text_font, wrap_text

MUSCLES = {
    "Bench Press": "Chest",
    "Incline Dumbbell Press": "Chest",
    "Shoulder Press": "Shoulders",
    "Lateral Raises": "Shoulders",
    "Triceps Pushdown": "Triceps",
    "Lat Pulldown": "Back",
    "Seated Cable Row": "Back",
    "Face Pull": "Rear Delts",
    "Dumbbell Curl": "Biceps",
    "Squat": "Quads",
    "Romanian Deadlift": "Hamstrings",
    "Leg Press": "Quads",
    "Calf Raise": "Calves",
    "Overhead Press": "Shoulders",
    "Chest-Supported Row": "Back",
    "Incline Bench Press": "Chest",
    "Cable Lateral Raise": "Shoulders",
    "Pull Up": "Back",
}
MUSCLES.update({
    name: muscle
    for muscle, names in {
        "Chest": ("Dumbbell Bench Press", "Decline Bench Press", "Chest Press Machine",
                  "Dumbbell Fly", "Cable Fly", "Pec Deck", "Push Up", "Chest Dip",
                  "Dips (with weight)", "Chest Machine Plates", "Chest Machine"),
        "Back": ("Deadlift", "Barbell Row", "Dumbbell Row", "T-Bar Row", "Machine Row",
                 "Straight Arm Pulldown", "Chin Up", "Inverted Row", "Back Extension",
                 "Pullups"),
        "Shoulders": ("Dumbbell Shoulder Press", "Arnold Press", "Front Raise",
                      "Reverse Pec Deck", "Rear Delt Raise", "Dumbbell Shrug",
                      "Barbell Shrug"),
        "Biceps": ("Barbell Curl", "Hammer Curl", "Cable Curl", "Preacher Curl",
                   "Incline Dumbbell Curl", "Concentration Curl"),
        "Triceps": ("Overhead Triceps Extension", "Skull Crusher", "Close Grip Bench Press",
                    "Triceps Kickback", "Triceps Dip", "Triceps Pull Downs",
                    "Skull Crushers"),
        "Quads": ("Front Squat", "Goblet Squat", "Hack Squat", "Leg Extension",
                  "Bulgarian Split Squat", "Dumbbell Lunge", "Bodyweight Squat",
                  "Bodyweight Lunge"),
        "Hamstrings": ("Leg Curl", "Seated Leg Curl", "Lying Leg Curl", "Good Morning",
                       "Nordic Curl"),
        "Glutes": ("Barbell Hip Thrust", "Cable Glute Kickback", "Hip Abduction",
                   "Glute Bridge"),
        "Calves": ("Seated Calf Raise", "Standing Calf Raise"),
        "Core": ("Cable Crunch", "Crunch", "Reverse Crunch", "Hanging Knee Raise",
                 "Hanging Leg Raise", "Sit Up", "Bicycle Crunch", "Dead Bug"),
    }.items()
    for name in names
})


class DraftExercise(NamedTuple):
    name: str
    sets: int
    low: int
    high: int
    rest: int
    kind: ExerciseType


class WorkoutBuilderPage(ReferencePage):
    back_page = "create_workout"
    primary_footer_labels = (*ReferencePage.primary_footer_labels, "+")

    def __init__(self, app):
        super().__init__(app)
        self.name_font = self.list_label_font
        self.detail_font = self.list_detail_font
        self.pill_font = text_font("caption")
        self.count_font = text_font("caption")
        self.workout_name = ""
        self.exercises = []
        self.supersets = []
        self.superset_source = None
        self.exercise_catalog = {}
        for plan in PLANS.values():
            for exercise in plan:
                self.exercise_catalog.setdefault(exercise.name, exercise)
        self.exercise_picker = ListModal(
            self, "Select Exercise", sorted(self.exercise_catalog), self.select_exercise
        )
        self.superset_picker = ListModal(
            self, "Select Exercise", sorted(self.exercise_catalog), self.add_to_superset
        )
        categories = sorted({MUSCLES.get(name, "Other") for name in self.exercise_catalog})
        self.category_picker = ListModal(
            self, "Exercise Category", ["All exercises", *categories], self.select_category
        )
        self.category_target = None
        self.reorder_modal = ExerciseReorderModal(self, self.save_reordered_exercises)
        self.exercise_menu = ModalMenu(self, "Workout Menu", (
            MenuButton("Save Workout", self.save_workout),
            MenuButton("Add Exercise", self.open_exercise_categories),
            MenuButton("Edit Exercise", self.activate),
            MenuButton("Reorder", self.reorder_exercise),
            MenuButton("Superset", self.superset_exercise),
            MenuButton("Remove", self.remove_exercise, "destructive"),
            MenuButton("Exit", self.exit_to_home),
        ), vertical=True)
        self.exercise_menu_buttons = self.exercise_menu.buttons
        self.exit_menu = ModalMenu(self, "Save Workout?", (
            MenuButton("Save", lambda: self.save_workout(self.exit_destination)),
            MenuButton("Discard", lambda: self.discard_workout(self.exit_destination),
                       "destructive"),
            MenuButton("Stay"),
        ), vertical=True)
        self.menu_button = TapHoldButton(self.open_exercise_menu, self.open_exit_menu)
        self.press_source = None
        self.exit_destination = "create_workout"
        self.initial_exercises = ()
        self.initial_supersets = ()

    def begin(self, name, editing=False):
        self.workout_name = name
        self.cancel_input()
        self.exercise_picker.close()
        self.superset_picker.close()
        self.category_picker.close()
        self.category_target = None
        self.reorder_modal.close()
        self.exercise_menu.close()
        self.exit_menu.close()
        self.editing = editing
        self.exercises = [
            DraftExercise(exercise.name, exercise.sets, exercise.low, exercise.high,
                          rest, exercise.kind)
            for exercise, rest in self.app.db.workout_exercises(name)
        ] if editing else []
        names = self.items()
        self.supersets = [
            [names.index(name) for name in group]
            for group in self.app.db.supersets(name)
        ] if editing else []
        self.initial_exercises = tuple(self.exercises)
        self.initial_supersets = tuple(tuple(group) for group in self.supersets)
        self.exit_destination = "create_workout"
        self.superset_source = None

    def save_workout(self, destination="create_workout"):
        if not self.exercises:
            self.app.inform("Workout builder", "Add at least one exercise")
            return
        if not self.editing and self.workout_name in self.app.db.workout_names():
            self.app.inform("Workout builder", "Workout name already exists")
            return
        groups = [[self.exercises[index].name for index in group]
                  for group in self.supersets]
        try:
            self.app.db.save_workout(self.workout_name, self.exercises, groups)
        except (sqlite3.Error, ValueError):
            logging.exception("Could not save workout")
            self.app.inform("Workout builder", "Could not save workout")
            return
        self.app.go_to(destination)
        self.app.say("Workout saved")

    def discard_workout(self, destination="create_workout"):
        self.app.go_to(destination)

    def items(self):
        return [exercise[0] for exercise in self.exercises]

    def groups(self):
        used = {index for group in self.supersets for index in group}
        groups = self.supersets + [
            [index] for index in range(len(self.exercises)) if index not in used
        ]
        return sorted(groups, key=min)

    def visible_members(self, group):
        selected = group.index(self.app.selected) if self.app.selected in group else 0
        start = selected
        used = self.superset_member_height(self.member_data(group[selected]))
        while start and selected - start + 1 < self.superset_visible_members:
            height = self.superset_member_height(self.member_data(group[start - 1]))
            if used + height > 390:
                break
            start -= 1
            used += height
        return self.take_superset_members(group, start, self.member_data)

    def member_data(self, index):
        return (index, *self.exercises[index][:5])

    def group_rects(self):
        groups = self.groups()
        if not groups:
            return []
        heights = [
            self.superset_card_height([self.member_data(index)
                                       for index in self.visible_members(group)])
            if len(group) > 1 else self.exercise_height(self.exercises[group[0]])
            for group in groups
        ]
        selected = next(index for index, group in enumerate(groups)
                        if self.app.selected in group)
        return [(groups[index], rect)
                for index, rect in visible_list_rows(heights, selected, 43, 197)]

    def exercise_lines(self, exercise, max_height):
        name, sets, low, high, rest, _ = exercise
        detail_width = 316 * 3 - 2 * LIST_TEXT_PADDING - 108
        name_lines = wrap_text(name, self.name_font, detail_width)
        detail = f"{sets} sets \u2022 {low}\u2013{high} reps \u2022 {rest} s rest"
        detail_lines = wrap_text(detail, self.detail_font, detail_width)
        badge_height = self.pill_font.get_height() + 12
        text_height = max_height - 8 - badge_height
        name_limit = max(1, (text_height - 8 - self.detail_font.get_height())
                         // self.name_font.get_height())
        name_lines = limited_lines(name_lines, self.name_font, detail_width, name_limit)
        detail_limit = max(1, (text_height - 8 - len(name_lines) * self.name_font.get_height())
                           // self.detail_font.get_height())
        detail_lines = limited_lines(detail_lines, self.detail_font, detail_width, detail_limit)
        height = (len(name_lines) * self.name_font.get_height() + 8
                  + len(detail_lines) * self.detail_font.get_height() + 8 + badge_height)
        return name_lines, detail_lines, height

    def exercise_height(self, exercise):
        _, _, height = self.exercise_lines(exercise, 154 * 3 - 24)
        return max(46, ceil((height + 24) / 3))

    def menu_rects(self):
        rows = []
        for group, rect in self.group_rects():
            if len(group) == 1:
                rows.append((group[0], rect))
                continue
            members = self.visible_members(group)
            canvas_rect = pygame.Rect(rect.x * 3, rect.y * 3,
                                      rect.width * 3, rect.height * 3)
            member_rects = self.superset_member_rects(
                canvas_rect, [self.member_data(index) for index in members])
            for index, member_rect in zip(members, member_rects):
                top = member_rect.top // 3
                bottom = member_rect.bottom // 3
                rows.append((index, pygame.Rect(rect.x, top, rect.width, bottom - top)))
        return rows

    def activate(self):
        if not self.exercises:
            self.app.inform("Workout builder", "No exercise selected")
            return
        editor = self.app.pages["edit_exercise"]
        editor.begin(self.app.selected, self.exercises[self.app.selected])
        self.app.go_to("edit_exercise")

    def reorder_exercise(self):
        if not self.exercises:
            self.app.inform("Workout builder", "No exercise selected")
            return
        self.reorder_modal.open(self.exercises, self.app.selected, self.workout_name)

    def save_reordered_exercises(self, exercises, original_indices, selected_original):
        new_index = {
            original_index: index for index, original_index in enumerate(original_indices)
        }
        self.exercises = list(exercises)
        self.supersets = [
            sorted(new_index[index] for index in group)
            for group in self.supersets
        ]
        self.app.selected = new_index[selected_original]

    def superset_exercise(self):
        if not self.exercises:
            self.app.inform("Workout builder", "No exercise selected")
            return
        self.superset_source = self.app.selected
        self.category_target = self.superset_picker
        self.category_picker.open()

    def open_exercise_categories(self):
        self.category_target = self.exercise_picker
        self.category_picker.open()

    def select_category(self, category):
        if self.category_target is None:
            raise RuntimeError("No exercise picker selected")
        names = sorted(
            name for name in self.exercise_catalog
            if category == "All exercises" or MUSCLES.get(name, "Other") == category
        )
        self.category_target.open(names)

    def cancel_category_selection(self):
        self.category_target = None
        self.superset_source = None

    def back_to_categories(self, picker):
        picker.close()
        self.category_picker.open()

    def remove_exercise(self):
        if not self.exercises:
            self.app.inform("Workout builder", "No exercise selected")
            return
        removed = self.app.selected
        self.exercises.pop(removed)
        groups = [
            [index - 1 if index > removed else index
             for index in group if index != removed]
            for group in self.supersets
        ]
        self.supersets = [group for group in groups if len(group) > 1]
        self.app.selected = min(self.app.selected, max(0, len(self.exercises) - 1))

    def add_exercise(self, name):
        if name in self.items():
            self.app.inform("Workout builder", "Exercise already in workout")
            return False
        exercise = self.exercise_catalog[name]
        self.exercises.append(DraftExercise(
            exercise.name, exercise.sets, exercise.low, exercise.high,
            self.app.rest_length, exercise.kind,
        ))
        self.app.selected = len(self.exercises) - 1
        return True

    def select_exercise(self, name):
        self.category_target = None
        if self.add_exercise(name):
            self.activate()

    def add_to_superset(self, name):
        self.category_target = None
        source = self.superset_source
        if source is None or not 0 <= source < len(self.exercises):
            raise RuntimeError("No exercise selected for the superset")
        if not self.add_exercise(name):
            self.superset_source = None
            return
        group = next((group for group in self.supersets if source in group), None)
        if group is None:
            self.supersets.append([source, self.app.selected])
        else:
            group.append(self.app.selected)
        self.superset_source = None
        self.activate()

    def open_exercise_menu(self):
        self.exercise_menu.buttons = (
            *self.exercise_menu_buttons[:2],
            *(replace(button, enabled=bool(self.exercises))
              for button in self.exercise_menu_buttons[2:-1]),
            self.exercise_menu_buttons[-1],
        )
        subtitle = self.exercises[self.app.selected][0] if self.exercises else "No exercises"
        self.exercise_menu.open(subtitle)

    def open_exit_menu(self, destination="create_workout"):
        self.cancel_input()
        self.exit_destination = destination
        self.exit_menu.open(self.workout_name)

    def exit_to_home(self):
        changed = (tuple(self.exercises) != self.initial_exercises
                   or tuple(tuple(group) for group in self.supersets) != self.initial_supersets)
        if changed:
            self.open_exit_menu("home")
        else:
            self.app.go_to("home")

    def input_down(self, key, source):
        if key == "4" and self.repeat_target() is self:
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
        self.reorder_modal.close()

    def repeat_target(self):
        if self.exit_menu.is_open:
            return self.exit_menu
        if self.reorder_modal.is_open:
            return self.reorder_modal.repeat_target()
        for modal in (self.category_picker, self.exercise_picker,
                      self.superset_picker, self.exercise_menu):
            if modal.is_open:
                return modal
        return self

    def navigate(self, key):
        if self.exit_menu.is_open:
            self.exit_menu.navigate(key)
            return
        if self.reorder_modal.is_open:
            self.reorder_modal.navigate(key)
            return
        if self.category_picker.is_open:
            self.category_picker.navigate(key)
            if not self.category_picker.is_open and not (
                self.exercise_picker.is_open or self.superset_picker.is_open
            ):
                self.cancel_category_selection()
            return
        if self.exercise_picker.is_open:
            if key in ("BACK", "4") and self.category_target is self.exercise_picker:
                self.back_to_categories(self.exercise_picker)
                return
            self.exercise_picker.navigate(key)
            return
        if self.superset_picker.is_open:
            if key in ("BACK", "4") and self.category_target is self.superset_picker:
                self.back_to_categories(self.superset_picker)
                return
            self.superset_picker.navigate(key)
            if not self.superset_picker.is_open:
                self.cancel_category_selection()
            return
        if self.exercise_menu.is_open:
            self.exercise_menu.navigate(key)
            return
        if key == "BACK":
            self.open_exit_menu()
        elif key in ("3", "SELECT"):
            self.open_exercise_categories()
        elif key == "4":
            self.open_exercise_menu()
        elif key in ("1", "2", "UP", "DOWN") and self.exercises:
            order = [index for group in self.groups() for index in group]
            offset = -1 if key in ("1", "UP") else 1
            self.app.selected = order[(order.index(self.app.selected) + offset) % len(order)]
        else:
            super().navigate(key)

    def click(self, position):
        if self.exit_menu.is_open:
            self.exit_menu.click(position)
            return
        if self.reorder_modal.is_open:
            self.reorder_modal.click(position)
            return
        if self.category_picker.is_open:
            self.category_picker.click(position)
            if not self.category_picker.is_open and not (
                self.exercise_picker.is_open or self.superset_picker.is_open
            ):
                self.cancel_category_selection()
            return
        if self.exercise_picker.is_open:
            if (self.category_target is self.exercise_picker
                    and self.exercise_picker.footer_rect(3).collidepoint(position)):
                self.back_to_categories(self.exercise_picker)
                return
            self.exercise_picker.click(position)
            if not self.exercise_picker.is_open and self.category_target is not None:
                self.cancel_category_selection()
            return
        if self.superset_picker.is_open:
            if (self.category_target is self.superset_picker
                    and self.superset_picker.footer_rect(3).collidepoint(position)):
                self.back_to_categories(self.superset_picker)
                return
            self.superset_picker.click(position)
            if not self.superset_picker.is_open:
                self.cancel_category_selection()
            return
        if self.exercise_menu.is_open:
            self.exercise_menu.click(position)
            return
        for index, key in enumerate(("1", "2", "3", "4")):
            if self.shortcut_rect(index).collidepoint(position):
                if index == 3:
                    if self.press_source is None:
                        self.press_source = "mouse"
                        self.menu_button.press()
                else:
                    self.navigate(key)
                return
        for index, rect in self.menu_rects():
            if rect.collidepoint(position):
                self.app.selected = index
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
        self.canvas.fill(HOME_BACKGROUND)
        if self.workout_name:
            self.draw_list_header("Create Workout", self.workout_name, self.count_font)
        else:
            self.draw_header("Create Workout")

        if not self.exercises:
            self.text("No exercises yet", self.name_font, self.muted,
                      (480, 300), centered=True)
            self.text("Use + to add the first exercise", self.detail_font,
                      self.muted, (480, 352), centered=True)
        groups = self.groups()
        rows = self.group_rects()
        for group, rect in rows:
            if len(group) == 1:
                self.draw_exercise(group[0], rect)
            else:
                visible = self.visible_members(group)
                members = [self.member_data(index) for index in visible]
                canvas_rect = pygame.Rect(rect.x * 3, rect.y * 3,
                                          rect.width * 3, rect.height * 3)
                self.draw_superset_card(canvas_rect, members, self.app.selected in group,
                                        self.app.selected)
                if len(group) > len(visible):
                    start = group.index(visible[0]) + 1
                    self.text(f"{start}-{start + len(visible) - 1} / {len(group)}",
                              self.footer_font, WHITE,
                              (canvas_rect.right - 255, canvas_rect.y + 14))
                    self.draw_superset_scroll_indicators(canvas_rect, group, visible)

        self.draw_list_scroll_indicators([(groups.index(group), rect) for group, rect in rows],
                                         len(groups))
        self.draw_footer(("UP", "DOWN", "+", "MENU"))
        self.draw_footer_hold_progress(3, self.menu_button, "MENU")
        subtitle = self.exercises[self.app.selected][0] if self.exercises else "No exercises"
        self.exercise_menu.draw(subtitle)
        self.category_picker.draw()
        self.exercise_picker.draw()
        self.superset_picker.draw()
        self.reorder_modal.draw()
        self.exit_menu.draw(self.workout_name)
        self.present()

    def draw_exercise(self, index, rect):
        rect = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
        selected = index == self.app.selected
        self.draw_selection_card(rect, selected)
        name = self.exercises[index].name
        names, details, text_height = self.exercise_lines(self.exercises[index], rect.height - 24)
        text_y = rect.centery - text_height // 2
        self.text(f"{index + 1}.", self.name_font, (194, 212, 234),
                  (rect.x + LIST_TEXT_PADDING, text_y))
        name_x = rect.x + LIST_TEXT_PADDING + 72
        muscle = MUSCLES.get(name, "Other")
        pill_width = self.pill_font.size(muscle)[0] + 30
        line_y = text_y
        for line in names:
            self.text(line, self.name_font, WHITE, (name_x, line_y))
            line_y += self.name_font.get_height()
        line_y += 8
        for line in details:
            self.text(line, self.detail_font, (170, 211, 229), (name_x, line_y))
            line_y += self.detail_font.get_height()
        pill = pygame.Rect(name_x, line_y + 8, pill_width, self.pill_font.get_height() + 12)
        self.draw_badge(pill, muscle, self.pill_font)
        self.draw_list_chevron(rect)
