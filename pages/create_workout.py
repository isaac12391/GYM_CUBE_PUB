from dataclasses import replace

import pygame

from config import WHITE
from pages.base import ReferencePage, visible_list_rows
from typography import LIST_CHEVRON_SPACE, LIST_TEXT_PADDING
from ui import ListModal, MenuButton, ModalMenu, TapHoldButton


class CreateWorkoutPage(ReferencePage):
    back_page = "home"
    primary_footer_labels = (*ReferencePage.primary_footer_labels, "+")
    name_options = (
        "Push Day", "Pull Day", "Leg Day", "Upper Body", "Lower Body", "Full Body",
        "Push A", "Push B", "Pull A", "Pull B", "Legs A", "Legs B",
        "Upper A", "Upper B", "Lower A", "Lower B", "Full Body A", "Full Body B",
        "Chest", "Back", "Shoulders", "Arms", "Biceps", "Triceps",
        "Chest & Triceps", "Back & Biceps", "Shoulders & Arms",
        "Quads", "Hamstrings", "Glutes", "Calves", "Core", "Abs",
        "Cardio", "Conditioning", "Strength", "Power", "Endurance",
        "Mobility", "Recovery", "Workout A", "Workout B", "Workout C",
    )

    def __init__(self, app):
        super().__init__(app)
        self.label_font = self.list_label_font
        self.detail_font = self.list_detail_font
        self.name_modal = ListModal(
            self, "Select Workout Name", self.name_options, self.choose_name
        )
        self.workout_menu = ModalMenu(self, "Workout Actions", (
            MenuButton("Start Workout", self.open_selected),
            MenuButton("Edit Workout", self.edit_selected),
            MenuButton("Delete Workout", self.delete_selected, "destructive"),
        ), vertical=True)
        self.workout_menu_buttons = self.workout_menu.buttons
        self.delete_menu = ModalMenu(self, "Delete Workout?", (
            MenuButton("Delete", self.confirm_delete, "destructive"),
        ), vertical=True)
        self.menu_button = TapHoldButton(self.open_workout_menu,
                                         lambda: self.app.go_to("home"))
        self.press_source = None

    def items(self):
        return self.app.db.workout_names()

    @staticmethod
    def row_rect(index):
        return pygame.Rect(2, 43 + index * 53, 316, 46)

    def menu_rects(self):
        heights = [
            self.paired_list_height(plan, self.plan_details(plan),
                                    316 * 3 - 2 * LIST_TEXT_PADDING - LIST_CHEVRON_SPACE,
                                    self.label_font, self.detail_font)
            for plan in self.items()
        ]
        return visible_list_rows(heights, self.app.selected, 43, 197)

    def plan_details(self, plan):
        names = [exercise.name for exercise, _ in self.app.db.workout_exercises(plan)]
        details = ", ".join(names[:3])
        return details + ", ..." if len(names) > 3 else details

    def open_names(self):
        self.cancel_input()
        names = [name for name in self.name_options if name not in self.items()]
        if not names:
            self.app.inform("Create workout", "All workout names are in use")
            return
        self.name_modal.open(names)

    def open_workout_menu(self):
        items = self.items()
        plan = items[self.app.selected] if items else ""
        active = any(session[1] == plan for session in self.app.db.unfinished_sessions())
        self.workout_menu.buttons = (
            replace(self.workout_menu_buttons[0],
                    label="Continue Workout" if active else "Start Workout",
                    enabled=bool(items)),
            *(replace(button, enabled=bool(items))
              for button in self.workout_menu_buttons[1:]),
        )
        self.workout_menu.open(plan)

    def activate(self):
        self.open_workout_menu()

    def open_selected(self):
        if self.items():
            self.app.start_or_continue(self.items()[self.app.selected])

    def choose_name(self, name):
        self.app.pages["workout_builder"].begin(name)
        self.app.go_to("workout_builder")

    def edit_selected(self):
        plan = self.items()[self.app.selected]
        self.app.pages["workout_builder"].begin(plan, editing=True)
        self.app.go_to("workout_builder")

    def delete_selected(self):
        self.delete_menu.open(self.items()[self.app.selected])

    def confirm_delete(self):
        self.app.db.delete_workout(self.items()[self.app.selected])
        self.app.selected = min(self.app.selected, max(0, len(self.items()) - 1))
        self.app.say("Workout deleted")

    def input_down(self, key, source):
        if (key == "4" and not self.delete_menu.is_open and not self.name_modal.is_open
                and not self.workout_menu.is_open):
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

    def click(self, position):
        if self.delete_menu.is_open:
            self.delete_menu.click(position)
            return
        if self.name_modal.is_open:
            self.name_modal.click(position)
            return
        if self.workout_menu.is_open:
            self.workout_menu.click(position)
            return
        for index, rect in self.menu_rects():
            if rect.collidepoint(position):
                self.app.selected = index
                self.open_workout_menu()
                return
        for index, rect in enumerate(self.shortcut_rect(i) for i in range(4)):
            if rect.collidepoint(position):
                if index == 0:
                    self.navigate("UP")
                elif index == 1:
                    self.navigate("DOWN")
                elif index == 2:
                    self.open_names()
                elif self.press_source is None:
                    self.press_source = "mouse"
                    self.menu_button.press()
                return

    def mouse_up(self, position):
        if self.press_source == "mouse":
            self.press_source = None
            self.menu_button.release(self.shortcut_rect(3).collidepoint(position))

    def repeat_target(self):
        for modal in (self.delete_menu, self.name_modal, self.workout_menu):
            if modal.is_open:
                return modal
        return self

    def navigate(self, key):
        if self.delete_menu.is_open:
            self.delete_menu.navigate(key)
            return
        if self.name_modal.is_open:
            self.name_modal.navigate(key)
            return
        if self.workout_menu.is_open:
            self.workout_menu.navigate(key)
            return
        if key == "BACK":
            self.app.go_to("home")
        elif key == "SELECT":
            self.open_workout_menu()
        elif key == "3":
            self.open_names()
        elif key == "4":
            self.open_workout_menu()
        elif key == "1":
            self.navigate("UP")
        elif key == "2":
            self.navigate("DOWN")
        elif key in ("UP", "DOWN") and self.items():
            self.app.selected = (
                self.app.selected + (-1 if key == "UP" else 1)
            ) % len(self.items())

    def draw(self):
        previous_page = self.app.page
        self.menu_button.update()
        if self.app.page != previous_page:
            self.app.pages[self.app.page].draw()
            return
        self.draw_frame("WORKOUTS")
        rows = self.menu_rects()
        for index, row in rows:
            plan = self.items()[index]
            rect = row
            rect = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
            selected = index == self.app.selected
            self.draw_selection_card(rect, selected)
            label = plan
            self.draw_paired_list_text(rect, label, self.plan_details(plan),
                                       self.label_font, self.detail_font, (194, 212, 234),
                                       rect.width - 2 * LIST_TEXT_PADDING - LIST_CHEVRON_SPACE)
            self.draw_list_chevron(rect)

        self.draw_list_scroll_indicators(rows, len(self.items()))
        self.draw_footer(("UP", "DOWN", "+", "MENU/HOME"))
        self.draw_footer_hold_progress(3, self.menu_button, "MENU/HOME")
        if not self.items():
            self.text("No saved workouts", self.detail_font, self.muted,
                      (480, 300), centered=True)
        selected_name = self.items()[self.app.selected] if self.items() else ""
        self.workout_menu.draw(selected_name)
        self.delete_menu.draw(selected_name)
        self.name_modal.draw()
        self.present()


