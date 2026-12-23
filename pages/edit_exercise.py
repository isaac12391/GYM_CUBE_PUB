from typing import Optional

import pygame

from config import HOME_BACKGROUND, WHITE
from pages.base import SetFlowPage
from pages.workout_builder import DraftExercise
from typography import text_font, ui_font


class EditExercisePage(SetFlowPage):
    repeat_keys = ("1", "2", "UP", "DOWN", "LEFT", "RIGHT")
    back_page = "workout_builder"
    primary_footer_labels = (*SetFlowPage.primary_footer_labels, "NEXT")

    def __init__(self, app):
        super().__init__(app)
        self.title_font = text_font("title")
        self.label_font = text_font("primary")
        self.value_font = ui_font(112)
        self.subtitle_font = text_font("secondary")
        self.index = 0
        self.draft: Optional[DraftExercise] = None
        self.field_index = 0

    def begin(self, index, exercise):
        self.index = index
        self.draft = exercise
        self.field_index = 0

    def current_draft(self):
        if self.draft is None:
            raise RuntimeError("No exercise is being edited")
        return self.draft

    def fields(self):
        exercise = self.current_draft()
        fields = ("sets", "low", "high")
        return fields + ("rest",) if exercise.kind == "weight_reps" else fields

    def adjust(self, direction):
        exercise = self.current_draft()
        field = self.fields()[self.field_index]
        if field == "sets":
            self.draft = exercise._replace(sets=max(1, exercise.sets + direction))
        elif field == "low":
            self.draft = exercise._replace(
                low=max(1, min(exercise.high, exercise.low + direction))
            )
        elif field == "high":
            self.draft = exercise._replace(high=max(exercise.low, exercise.high + direction))
        else:
            self.draft = exercise._replace(rest=max(0, exercise.rest + direction * 15))

    def return_to_builder(self, save):
        builder = self.app.pages["workout_builder"]
        if save:
            builder.exercises[self.index] = self.current_draft()
        self.draft = None
        self.app.go_to("workout_builder")
        self.app.selected = self.index

    def repeat_state(self):
        return self.field_index

    def navigate(self, key):
        if key in ("1", "DOWN", "LEFT"):
            self.adjust(-1)
        elif key in ("2", "UP", "RIGHT"):
            self.adjust(1)
        elif key in ("3", "SELECT"):
            if self.field_index + 1 == len(self.fields()):
                self.return_to_builder(True)
            else:
                self.field_index += 1
        elif key in ("4", "BACK"):
            if self.field_index:
                self.field_index -= 1
            else:
                self.return_to_builder(False)

    def draw(self):
        exercise = self.current_draft()
        field = self.fields()[self.field_index]
        self.canvas.fill(HOME_BACKGROUND)
        header = self.draw_header(exercise.name)
        footer_top = self.shortcut_rect(0).top * 3
        content_top = header.bottom + 18
        card_height = footer_top - content_top - 18
        cards = [("Sets", str(exercise.sets), field == "sets"),
                 ("Reps", f"{exercise.low}\u2013{exercise.high}",
                  field in ("low", "high"))]
        if exercise.kind == "weight_reps":
            cards.append(("Rest (s)", str(exercise.rest), field == "rest"))
        count = len(cards)
        width = (924 - 24 * (count - 1)) // count
        for index, (label, value, selected) in enumerate(cards):
            rect = pygame.Rect(18 + index * (width + 24), content_top, width, card_height)
            self.draw_selection_card(rect, selected)
            self.text(label, self.label_font, WHITE, (rect.centerx, rect.y + 20),
                      centered=True)
            surface = self.value_font.render(value, True, WHITE)
            if surface.get_width() > rect.width - 30:
                surface = pygame.transform.smoothscale(
                    surface, (rect.width - 30, surface.get_height())
                )
            self.canvas.blit(surface, surface.get_rect(center=(rect.centerx, rect.centery + 20)))
            if selected and field in ("low", "high"):
                hint = "Minimum" if field == "low" else "Maximum"
                self.text(hint, self.subtitle_font, self.muted,
                          (rect.centerx, rect.bottom - self.subtitle_font.get_height() - 18),
                          centered=True)
        self.draw_footer(("-", "+", "Save" if self.field_index == len(self.fields()) - 1
                          else "Next", "Back"))
        self.present()
