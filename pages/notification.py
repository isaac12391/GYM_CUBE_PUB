import math

import pygame

from config import HEIGHT, WHITE, WIDTH
from pages.base import ReferencePage
from typography import fit_list_text, text_font
from ui import draw_modal_panel


class WorkoutStartedNotification(ReferencePage):
    def __init__(self, app):
        super().__init__(app)
        self.heading_font = text_font("title")
        self.plan_font = text_font("primary")
        self.detail_font = text_font("secondary")

    def draw(self):
        blurred = pygame.transform.smoothscale(self.app.screen, (WIDTH // 4, HEIGHT // 4))
        pygame.transform.smoothscale(blurred, self.canvas.get_size(), self.canvas)
        shade = pygame.Surface(self.canvas.get_size(), pygame.SRCALPHA)
        shade.fill((0, 8, 15, 155))
        self.canvas.blit(shade, (0, 0))
        card = pygame.Rect(66, 96, 828, 528)
        draw_modal_panel(self, card)
        self.text("Workout Started", self.heading_font, WHITE, (480, 114), centered=True)
        self.text(fit_list_text(self.app.plan, self.plan_font, 720), self.plan_font,
                  (184, 215, 241), (480, 190), centered=True)
        center = (480, 310)
        for radius, color in ((77, (7, 37, 51)), (68, (6, 49, 68))):
            pygame.draw.circle(self.canvas, color, center, radius)
        pygame.draw.circle(self.canvas, self.accent, center, 59, 5)
        x, y = center
        pygame.draw.line(self.canvas, WHITE, (x - 30, y), (x + 30, y), 9)
        for offset, height in ((-29, 40), (-41, 23), (17, 40), (29, 23)):
            pygame.draw.rect(self.canvas, WHITE, (x + offset, y - height // 2, 11, height),
                             border_radius=4)
        self.text(f"{len(self.app.exercises())} exercises", self.plan_font, WHITE,
                  (480, 390), centered=True)
        sets = sum(exercise[1] for exercise in self.app.exercises())
        rest_seconds = sum((exercise.sets - 1) * rest
                           for exercise, rest in zip(self.app.exercises(), self.app.active_rests))
        minutes = (sets * 45 + rest_seconds) / 60
        low = max(5, math.floor(minutes / 5) * 5)
        self.text(f"~{low}-{low + 10} min", self.detail_font, WHITE,
                  (480, 452), centered=True)
        self.text("Closes automatically", self.footer_font, self.muted,
                  (480, 552), centered=True)
        self.present()
