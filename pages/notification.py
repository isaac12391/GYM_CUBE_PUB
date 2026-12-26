import math
import time

import pygame

from config import HEIGHT, WHITE, WIDTH
from database import convert_weight
from pages.base import ReferencePage
from progression import XP_PER_LEVEL
from typography import fit_list_text, text_font
from ui import draw_modal_backdrop, draw_modal_panel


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


class WorkoutProgressNotification(ReferencePage):
    button_rect = pygame.Rect(38, 172, 244, 30)
    xp_animation_seconds = 1.2

    def __init__(self, app):
        super().__init__(app)
        self.heading_font = text_font("title")
        self.value_font = text_font("result")
        self.detail_font = text_font("secondary")
        self.button_font = text_font("primary")
        self._animated_award = None
        self._xp_animation_start = None

    def animated_xp(self, award):
        award_key = (award.xp, award.volume_kg, award.previous_total, award.total)
        if award_key != self._animated_award:
            self._animated_award = award_key
            self._xp_animation_start = time.monotonic()

        elapsed = time.monotonic() - self._xp_animation_start
        ratio = min(1.0, elapsed / self.xp_animation_seconds)
        eased = ratio * ratio * (3.0 - 2.0 * ratio)
        earned = round(award.xp * eased)
        animated_total = round(
            award.previous_total
            + (award.total - award.previous_total) * eased
        )
        return earned, animated_total

    def background(self):
        pygame.transform.scale(self.app.screen, self.canvas.get_size(), self.canvas)
        draw_modal_backdrop(self)
        draw_modal_panel(self, pygame.Rect(60, 30, 840, 615))

    def button(self):
        rect = pygame.Rect(self.button_rect.x * 3, self.button_rect.y * 3,
                           self.button_rect.width * 3, self.button_rect.height * 3)
        self.panel(rect, (13, 33, 48), self.accent, radius=18, width=5)
        self.fitted_text("CONTINUE", self.button_font, WHITE, rect, centered=True)

    def draw(self, award):
        earned_xp, animated_total = self.animated_xp(award)
        self.background()
        self.fitted_text("Workout Progress", self.heading_font, WHITE,
                         pygame.Rect(90, 50, 780, 75), centered=True)
        self.fitted_text(f"+{earned_xp:,} XP", self.value_font, WHITE,
                         pygame.Rect(90, 128, 780, 93), centered=True)
        volume = convert_weight(award.volume_kg, "kg", self.app.unit)
        self.fitted_text(f"Volume  {volume:,.1f} {self.app.unit}", self.detail_font, self.muted,
                         pygame.Rect(90, 230, 780, 54), centered=True)
        animated_level = animated_total // XP_PER_LEVEL + 1
        self.fitted_text(f"Level {animated_level}", self.detail_font, WHITE,
                         pygame.Rect(90, 292, 780, 54), centered=True)
        progress = animated_total % XP_PER_LEVEL
        bar = pygame.Rect(135, 360, 690, 24)
        pygame.draw.rect(self.canvas, (43, 74, 101), bar, border_radius=12)
        if progress:
            pygame.draw.rect(self.canvas, self.accent,
                             (bar.x, bar.y, max(1, bar.width * progress // XP_PER_LEVEL),
                              bar.height), border_radius=12)
        self.fitted_text(f"{progress:,} / {XP_PER_LEVEL:,} XP", self.detail_font, self.muted,
                         pygame.Rect(90, 394, 780, 54), centered=True)
        self.button()
        self.present()


class LevelUpNotification(WorkoutProgressNotification):
    def draw(self, level):
        self.background()
        self.fitted_text("Level Up!", self.heading_font, WHITE,
                         pygame.Rect(90, 55, 780, 85), centered=True)
        center = (480, 240)
        pygame.draw.circle(self.canvas, self.accent, center, 75, 5)
        x, y = center
        pygame.draw.line(self.canvas, WHITE, (x - 37, y), (x + 37, y), 9)
        for offset, height in ((-38, 34), (-28, 54), (17, 54), (28, 34)):
            pygame.draw.rect(self.canvas, WHITE, (x + offset, y - height // 2, 10, height),
                             border_radius=4)
        self.fitted_text(f"LEVEL {level}", self.value_font, WHITE,
                         pygame.Rect(90, 330, 780, 85), centered=True)
        self.fitted_text("Keep up the great work", self.detail_font, self.muted,
                         pygame.Rect(90, 430, 780, 55), centered=True)
        self.button()
        self.present()
