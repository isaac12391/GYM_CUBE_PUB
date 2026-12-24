from math import ceil

import pygame

from config import GREEN, WHITE
from pages.base import ReferencePage, visible_list_rows
from pages.workout_builder import MUSCLES
from typography import (LIST_CHEVRON_SPACE, LIST_TEXT_PADDING, fit_list_text,
                        limited_lines, text_font, wrap_text)
from ui import ListModal, MenuButton, ModalMenu, TapHoldButton


class ExercisesPage(ReferencePage):
    back_page = "workouts"
    primary_footer_labels = ReferencePage.primary_footer_labels

    def __init__(self, app):
        super().__init__(app)
        self.label_font = self.list_label_font
        self.detail_font = self.list_detail_font
        self.badge_font = self.list_detail_font
        self.count_font = text_font("caption")
        self.member_scroll = 0
        self.scroll_group = None
        self.picker_action = None
        self.primary_menu = ModalMenu(self, "", (
            MenuButton("Substitute Exercise", self.open_substitute_picker),
            MenuButton("Add Exercise", self.open_add_categories),
            MenuButton("Start Timer", self.start_timer),
            MenuButton("Finish Workout", self.open_finish_menu),
            MenuButton("Remove Exercise", self.remove_selected_exercise, "destructive"),
        ), vertical=True)
        self.finish_menu = ModalMenu(self, "Finish workout?", (
            MenuButton("Yes", lambda: self.app.finish("home")),
            MenuButton("No"),
        ), vertical=True)
        self.category_picker = ListModal(
            self, "Exercise Category", [], self.select_category
        )
        self.exercise_picker = ListModal(
            self, "Select Exercise", [], self.select_picker_exercise
        )
        self.set_picker = ListModal(self, "Edit Sets", [], self.select_logged_set)
        self.editable_sets = []
        self.edit_exercise_index = None
        self.menu_button = TapHoldButton(self.open_primary_menu, self.open_finish_menu)
        self.press_source = None

    @property
    def exercise_catalog(self):
        return self.app.pages["workout_builder"].exercise_catalog

    def selected_exercise_index(self):
        groups = self.app.workout_groups()
        if not groups:
            return None
        group = groups[min(max(0, self.app.selected), len(groups) - 1)]
        if len(group) == 1:
            return group[0]
        visible = self.visible_members(group)
        return visible[0] if visible else None

    def exercise_options(self, muscle=None, category=None, exclude_index=None,
                          exclude_name=None):
        active_names = {
            exercise.name for index, exercise in enumerate(self.app.exercises())
            if index != exclude_index
        }
        used_names = (
            active_names | set(self.app.completed_sets) | set(self.app.additional_sets)
        )
        return sorted(
            name for name in self.exercise_catalog
            if name not in used_names and name != exclude_name
            and (muscle is None or MUSCLES.get(name, "Other") == muscle)
            and (category is None or category == "All exercises"
                 or MUSCLES.get(name, "Other") == category)
        )

    def open_primary_menu(self):
        exercise_index = self.selected_exercise_index()
        substitutions = (
            self.exercise_options(
                MUSCLES.get(self.app.exercises()[exercise_index].name, "Other"),
                exclude_index=exercise_index,
                exclude_name=self.app.exercises()[exercise_index].name,
            )
            if exercise_index is not None else []
        )
        logged_sets = (
            self.app.db.session_exercise_sets(
                self.app.session_id, self.app.exercises()[exercise_index].name, self.app.unit
            )
            if exercise_index is not None and self.app.session_id is not None else []
        )
        self.primary_menu.buttons = (
            MenuButton("Substitute Exercise", self.open_substitute_picker,
                       enabled=bool(substitutions)),
            MenuButton("Add Exercise", self.open_add_categories),
            MenuButton("Start Timer", self.start_timer),
            *((MenuButton("Edit Sets", self.open_logged_sets),) if logged_sets else ()),
            MenuButton("Finish Workout", self.open_finish_menu),
            MenuButton("Remove Exercise", self.remove_selected_exercise, "destructive",
                       enabled=exercise_index is not None),
        )
        self.primary_menu.open()

    def open_finish_menu(self):
        self.primary_menu.close()
        self.finish_menu.open()

    def start_timer(self):
        self.app.pages["rest"].start_manual()

    def open_logged_sets(self):
        index = self.selected_exercise_index()
        if index is None or self.app.session_id is None:
            raise RuntimeError("No active workout exercise selected")
        exercise = self.app.exercises()[index]
        self.editable_sets = self.app.db.session_exercise_sets(
            self.app.session_id, exercise.name, self.app.unit
        )
        if not self.editable_sets:
            self.app.inform("Edit sets", "No sets to edit")
            return
        self.edit_exercise_index = index
        labels = []
        for _, number, weight, reps in self.editable_sets:
            detail = f"{reps} reps"
            if exercise.kind != "reps_only":
                detail += f" x {weight:g} {self.app.unit}"
            labels.append(f"Set {number}: {detail}")
        self.set_picker.open(labels)

    def select_logged_set(self, _label):
        if self.edit_exercise_index is None:
            raise RuntimeError("No workout exercise selected for editing")
        set_id, number, weight, reps = self.editable_sets[self.set_picker.selected]
        self.app.prepare_exercise(self.edit_exercise_index)
        self.app.go_to("workout")
        self.app.pages["workout"].begin_edit(set_id, number, weight, reps)

    def start_selected_exercise(self):
        groups = self.app.workout_groups()
        if not groups:
            return
        group = groups[min(max(0, self.app.selected), len(groups) - 1)]
        if len(group) > 1:
            self.app.start_group(group)
            return
        self.app.prepare_exercise(group[0])
        name = self.app.exercise_data()[0]
        self.app.go_to(
            "exercise_complete" if self.app.completed_sets.get(name, 0)
            >= self.app.set_target() else "workout"
        )

    def open_substitute_picker(self):
        index = self.selected_exercise_index()
        if index is None:
            return
        exercise = self.app.exercises()[index]
        muscle = MUSCLES.get(exercise.name, "Other")
        self.picker_action = "substitute"
        self.exercise_picker.open(self.exercise_options(
            muscle, exclude_index=index, exclude_name=exercise.name
        ))

    def open_add_categories(self):
        self.picker_action = "add"
        categories = self.app.pages["workout_builder"].category_picker.options
        self.category_picker.open(categories)

    def select_category(self, category):
        if self.picker_action != "add":
            raise RuntimeError("No active-workout exercise action selected")
        self.exercise_picker.open(self.exercise_options(category=category))

    def select_picker_exercise(self, name):
        action = self.picker_action
        self.picker_action = None
        if action == "add":
            self.add_exercise(name)
        elif action == "substitute":
            self.substitute_selected_exercise(name)
        else:
            raise RuntimeError("No active-workout exercise action selected")

    def save_session_workout(self, exercises, rests, supersets):
        if self.app.session_id is not None:
            self.app.db.update_session_workout(
                self.app.session_id, list(zip(exercises, rests)), supersets
            )

    def add_exercise(self, name):
        if name in {exercise.name for exercise in self.app.exercises()}:
            self.app.inform("Workout", "Exercise already in workout")
            return
        if name in self.app.completed_sets or name in self.app.additional_sets:
            self.app.inform("Workout", "Exercise already used in this workout")
            return
        exercises = [*self.app.active_exercises, self.exercise_catalog[name]]
        rests = [*self.app.active_rests, self.app.rest_length]
        self.save_session_workout(exercises, rests, self.app.active_supersets)
        self.app.active_exercises = exercises
        self.app.active_rests = rests
        self.scroll_group = None
        self.member_scroll = 0
        self.app.selected = len(self.app.workout_groups()) - 1

    def substitute_selected_exercise(self, name):
        index = self.selected_exercise_index()
        if index is None:
            return
        current = self.app.active_exercises[index]
        replacement = self.exercise_catalog[name]
        exercises = list(self.app.active_exercises)
        exercises[index] = replacement
        supersets = [
            [replacement.name if member == current.name else member for member in group]
            for group in self.app.active_supersets
        ]
        self.save_session_workout(exercises, self.app.active_rests, supersets)
        self.app.active_exercises = exercises
        self.app.active_supersets = supersets
        self.app.exercise_values.pop(index, None)
        if self.app.exercise_index == index:
            self.app.prepare_exercise(index)
        self.scroll_group = None
        self.member_scroll = 0

    def remove_selected_exercise(self):
        index = self.selected_exercise_index()
        if index is None:
            return
        selected_group = self.app.selected
        removed = self.app.active_exercises[index]
        exercises = [
            exercise for position, exercise in enumerate(self.app.active_exercises)
            if position != index
        ]
        rests = [rest for position, rest in enumerate(self.app.active_rests)
                 if position != index]
        supersets = []
        for group in self.app.active_supersets:
            remaining = [name for name in group if name != removed.name]
            if len(remaining) > 1:
                supersets.append(remaining)
        values = {
            position if position < index else position - 1: value
            for position, value in self.app.exercise_values.items()
            if position != index
        }
        self.save_session_workout(exercises, rests, supersets)
        self.app.active_exercises = exercises
        self.app.active_rests = rests
        self.app.active_supersets = supersets
        self.app.exercise_values = values
        if not exercises:
            self.app.exercise_index = 0
        elif self.app.exercise_index > index:
            self.app.exercise_index -= 1
        elif self.app.exercise_index == index:
            self.app.exercise_index = min(index, len(exercises) - 1)
            self.app.prepare_exercise(self.app.exercise_index)
        self.app.selected = min(
            selected_group, max(0, len(self.app.workout_groups()) - 1)
        )
        self.scroll_group = None
        self.member_scroll = 0

    def visible_members(self, group):
        groups = self.app.workout_groups()
        if group != groups[self.app.selected]:
            return self.take_superset_members(group, 0, self.member_data)
        if self.scroll_group != tuple(group):
            self.scroll_group = tuple(group)
            self.member_scroll = 0
        self.member_scroll = min(self.member_scroll, len(group) - 1)
        return self.take_superset_members(group, self.member_scroll, self.member_data)

    def member_data(self, index):
        name, _, low, high, _ = self.app.exercises()[index]
        return (index, name, self.app.set_target(index), low, high,
                self.app.active_rests[index])

    def is_exercise_complete(self, index):
        name = self.app.exercises()[index][0]
        return self.app.completed_sets.get(name, 0) >= self.app.set_target(index)

    def draw_completion_dot(self, center):
        radius = max(12, self.label_font.get_height() // 5)
        pygame.draw.circle(self.canvas, GREEN, center, radius)

    @property
    def title(self):
        return {"Push": "PUSH DAY", "Pull": "PULL DAY", "Legs": "LEG DAY"}.get(
            self.app.plan, self.app.plan.upper()
        )

    def items(self):
        groups = self.app.workout_groups()
        supersets = [group for group in groups if len(group) > 1]
        return [
            f"Superset {chr(65 + supersets.index(group))}" if len(group) > 1
            else self.app.exercises()[group[0]][0]
            for group in groups
        ]

    def menu_rects(self):
        groups = self.app.workout_groups()
        heights = [
            self.superset_card_height([self.member_data(index)
                                       for index in self.visible_members(group)])
            if len(group) > 1 else self.exercise_height(self.app.exercises()[group[0]][0])
            for group in groups
        ]
        return visible_list_rows(heights, self.app.selected, 43, 197)

    def exercise_height(self, name):
        width = 316 * 3 - 2 * LIST_TEXT_PADDING - 36
        lines = wrap_text(name, self.label_font, width)
        height = (len(lines) * self.label_font.get_height() + 8
                  + 2 * max(42, self.badge_font.get_height() + 6) + 6 + 24)
        return max(46, ceil(height / 3))

    def superset_member_lines(self, member, max_height):
        _, name, sets, low, high, rest = member
        width = 316 * 3 - 2 * LIST_TEXT_PADDING - 32 - LIST_CHEVRON_SPACE - 42
        name_font = self.superset_name_font
        detail_font = self.superset_detail_font
        names = wrap_text(name, name_font, width)
        name_limit = max(1, (max_height - 2 * detail_font.get_height() - 6)
                         // name_font.get_height())
        names = limited_lines(names, name_font, width, name_limit)
        details = [
            fit_list_text(f"{sets} sets \u2022 {low}\u2013{high} reps", detail_font, width),
            fit_list_text(f"Rest {rest} s", detail_font, width),
        ]
        height = len(names) * name_font.get_height() + 2 * detail_font.get_height() + 6
        return names, details, height

    def superset_member_height(self, member):
        _, _, height = self.superset_member_lines(member, 372)
        return min(390, max(120, ceil((height + 18) / 3) * 3))

    def draw_superset_member(self, rect, member_rect, member, selected_member):
        names, details, height = self.superset_member_lines(member, member_rect.height - 18)
        x = rect.x + LIST_TEXT_PADDING + 32
        y = member_rect.centery - height // 2
        index = member[0]
        completed = self.is_exercise_complete(index)
        if completed:
            self.draw_completion_dot(
                (x + 18, y + self.superset_name_font.get_height() // 2)
            )
            x += 42
        for line in names:
            self.text(line, self.superset_name_font, WHITE, (x, y))
            y += self.superset_name_font.get_height()
        y += 3
        for line in details:
            self.text(line, self.superset_detail_font, (170, 211, 229), (x, y))
            y += self.superset_detail_font.get_height() + 3

    def activate(self):
        self.start_selected_exercise()

    def repeat_target(self):
        for modal in (self.set_picker, self.exercise_picker, self.category_picker,
                      self.primary_menu, self.finish_menu):
            if modal.is_open:
                return modal
        return self

    def cancel_input(self):
        self.press_source = None
        self.menu_button.cancel()
        self.primary_menu.close()
        self.finish_menu.close()
        self.category_picker.close()
        self.exercise_picker.close()
        self.set_picker.close()
        self.picker_action = None
        self.editable_sets = []
        self.edit_exercise_index = None

    def input_down(self, key, source):
        if (key == "4" and not any(modal.is_open for modal in (
                self.finish_menu, self.primary_menu, self.category_picker,
                self.exercise_picker, self.set_picker))):
            if self.press_source is None:
                self.press_source = source
                self.menu_button.press()
            return True
        return False

    def input_up(self, key, source):
        if source == self.press_source:
            self.press_source = None
            self.menu_button.release()

    def navigate(self, key):
        key = {"1": "UP", "2": "DOWN", "3": "SELECT", "4": "BACK"}.get(key, key)
        if self.finish_menu.is_open:
            self.finish_menu.navigate(key)
            return
        if self.primary_menu.is_open:
            self.primary_menu.navigate(key)
            return
        if self.set_picker.is_open:
            self.set_picker.navigate(key)
            return
        if self.category_picker.is_open:
            self.category_picker.navigate(key)
            if not self.category_picker.is_open and not self.exercise_picker.is_open:
                self.picker_action = None
            return
        if self.exercise_picker.is_open:
            if key in ("BACK", "4") and self.picker_action == "add":
                self.exercise_picker.close()
                self.category_picker.open(
                    self.app.pages["workout_builder"].category_picker.options
                )
                return
            self.exercise_picker.navigate(key)
            if not self.exercise_picker.is_open:
                self.picker_action = None
            return
        groups = self.app.workout_groups()
        if groups and key in ("UP", "DOWN"):
            group = groups[self.app.selected]
            visible = self.visible_members(group)
            if key == "DOWN" and self.member_scroll + len(visible) < len(group):
                self.member_scroll += 1
                return
            if key == "UP" and self.member_scroll:
                self.member_scroll -= 1
                return
        if key in ("BACK", "4"):
            self.open_primary_menu()
            return
        super().navigate(key)

    def click(self, position):
        if self.finish_menu.is_open:
            self.finish_menu.click(position)
            return
        if self.primary_menu.is_open:
            self.primary_menu.click(position)
            return
        if self.set_picker.is_open:
            self.set_picker.click(position)
            return
        if self.category_picker.is_open:
            self.category_picker.click(position)
            if not self.category_picker.is_open and not self.exercise_picker.is_open:
                self.picker_action = None
            return
        if self.exercise_picker.is_open:
            if (self.picker_action == "add"
                    and self.exercise_picker.footer_rect(3).collidepoint(position)):
                self.exercise_picker.close()
                self.category_picker.open(
                    self.app.pages["workout_builder"].category_picker.options
                )
                return
            self.exercise_picker.click(position)
            if not self.exercise_picker.is_open:
                self.picker_action = None
            return
        for index, key in enumerate(("UP", "DOWN", "SELECT", "BACK")):
            if self.shortcut_rect(index).collidepoint(position):
                if index == 3:
                    if self.press_source is None:
                        self.press_source = "mouse"
                        self.menu_button.press()
                else:
                    self.navigate(key)
                return
        for index, rect in self.menu_rects():
            if not rect.collidepoint(position):
                continue
            self.app.selected = index
            group = self.app.workout_groups()[index]
            if len(group) > 1:
                visible = self.visible_members(group)
                members = [self.member_data(member) for member in visible]
                canvas_rect = pygame.Rect(
                    rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3
                )
                canvas_position = (position[0] * 3, position[1] * 3)
                for member, member_rect in zip(
                    members, self.superset_member_rects(canvas_rect, members)
                ):
                    if member_rect.collidepoint(canvas_position):
                        self.member_scroll = group.index(member[0])
                        self.scroll_group = tuple(group)
                        break
            # Selecting a row or member only updates the selection; the tick
            # footer button starts the exercise.
            return

    def mouse_up(self, position):
        if self.press_source == "mouse":
            self.press_source = None
            self.menu_button.release(self.shortcut_rect(3).collidepoint(position))

    def draw(self):
        self.menu_button.update()
        self.draw_frame(self.title)
        rows = self.menu_rects()
        if not self.app.workout_groups():
            self.text("No exercises in this workout", self.detail_font, self.muted,
                      (480, 330), centered=True)
        for index, rect in rows:
            rect = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
            selected = index == self.app.selected
            group = self.app.workout_groups()[index]
            if len(group) > 1:
                visible = self.visible_members(group)
                members = [self.member_data(exercise_index) for exercise_index in visible]
                selected_member = visible[0] if selected and visible else None
                self.draw_superset_card(rect, members, selected, selected_member)
                if len(visible) < len(group):
                    start = group.index(visible[0]) + 1
                    self.text(f"{start}-{start + len(visible) - 1} / {len(group)}",
                              self.footer_font, self.muted, (rect.right - 240, rect.y + 9))
                    self.draw_superset_scroll_indicators(rect, group, visible)
                continue
            self.draw_selection_card(rect, selected)
            name, _, low, high, _ = self.app.exercises()[group[0]]
            sets = self.app.set_target(group[0])
            self.draw_exercise(index, rect, name, sets, low, high, selected, group[0])
        self.draw_list_scroll_indicators(rows, len(self.app.workout_groups()))
        self.draw_footer(("UP", "DOWN", "SELECT", "MENU/HOME"))
        self.draw_footer_hold_progress(3, self.menu_button, "MENU/HOME")
        if self.finish_menu.is_open:
            self.finish_menu.draw("")
        elif self.primary_menu.is_open:
            self.primary_menu.draw("")
        elif self.set_picker.is_open:
            self.set_picker.draw()
        elif self.category_picker.is_open:
            self.category_picker.draw()
        elif self.exercise_picker.is_open:
            self.exercise_picker.draw()
        self.present()

    def draw_exercise(self, index, rect, name, sets, low, high, selected, exercise_index):
        label_font = self.label_font
        label_x = rect.x + LIST_TEXT_PADDING
        completed = self.is_exercise_complete(exercise_index)
        content_x = label_x + (42 if completed else 0)
        available = rect.right - LIST_TEXT_PADDING - 36 - content_x
        gap = 8
        badge_height = max(42, self.badge_font.get_height() + 6)
        max_lines = max(1, (rect.height - 24 - gap - 2 * badge_height - 6)
                        // label_font.get_height())
        lines = limited_lines(wrap_text(name, label_font, available),
                              label_font, available, max_lines)
        content_height = len(lines) * label_font.get_height() + gap + 2 * badge_height + 6
        content_y = rect.centery - content_height // 2
        if completed:
            self.draw_completion_dot(
                (label_x + 18, content_y + label_font.get_height() // 2)
            )
        for line in lines:
            self.text(line, label_font, WHITE, (content_x, content_y))
            content_y += label_font.get_height()
        badge_y = content_y + gap
        value = f"{sets} sets \u00d7 {low}\u2013{high} reps"
        badge_width = min(available, self.badge_font.size(value)[0] + 32)
        badge = pygame.Rect(content_x, badge_y, badge_width, badge_height)
        self.panel(badge, (40, 59, 75) if selected else (39, 49, 59),
                   (77, 99, 117), radius=19, width=2)
        self.fitted_text(value, self.badge_font, WHITE, badge.inflate(-16, 0), centered=True)
        rest = self.app.active_rests[exercise_index]
        rest_width = min(available, self.badge_font.size(f"Rest {rest} s")[0] + 32)
        self.draw_rest(
            pygame.Rect(content_x, badge.bottom + 6, rest_width, badge_height), rest
        )
        self.draw_list_chevron(rect)

    def draw_rest(self, rect, rest):
        self.panel(rect, (28, 38, 48), (53, 65, 77), radius=19, width=2)
        self.fitted_text(f"Rest {rest} s", self.badge_font, WHITE,
                         rect.inflate(-16, 0), centered=True)

