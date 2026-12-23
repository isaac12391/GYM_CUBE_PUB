import math

import pygame

from config import HOME_BACKGROUND, WHITE
from pages.base import ReferencePage
from typography import text_font


class ChargingPage(ReferencePage):
    def __init__(self, app):
        super().__init__(app)
        self.status_font = text_font("primary")
        self.value_font = text_font("result")
        self.footer_font = text_font("caption")

    def draw(self, percent, charging):
        self.canvas.fill(HOME_BACKGROUND)
        center = (480, 330)
        radius = 282
        accent = (126, 234, 249)
        pygame.draw.circle(self.canvas, (37, 57, 75), center, radius, 27)
        if percent is not None and percent > 0:
            if percent >= 100:
                pygame.draw.circle(self.canvas, accent, center, radius, 27)
            else:
                angles = [math.tau * percent * i / (100 * 240)
                          for i in range(241)]
                points = [
                    (center[0] + math.sin(angle) * edge,
                     center[1] - math.cos(angle) * edge)
                    for edge, arc in ((radius, angles), (radius - 27, reversed(angles)))
                    for angle in arc
                ]
                pygame.draw.polygon(self.canvas, accent, points)

        pygame.draw.rect(self.canvas, accent, (426, 139, 102, 57),
                         width=6, border_radius=10)
        pygame.draw.rect(self.canvas, accent, (528, 156, 10, 23), border_radius=3)
        pygame.draw.polygon(self.canvas, accent,
                            [(483, 145), (459, 174), (477, 174),
                             (469, 193), (497, 163), (480, 163)])
        status = "Charging" if charging is True else "Status unavailable"
        gap = 12
        status_y = center[1] - (
            self.status_font.get_height() + gap + self.value_font.get_height()
        ) // 2
        self.text(status, self.status_font, accent, (center[0], status_y), centered=True)
        value = f"{percent}%" if percent is not None else "--%"
        value_y = status_y + self.status_font.get_height() + gap
        self.text(value, self.value_font, WHITE, (center[0], value_y), centered=True)
        self.text("PRESS ANY BUTTON TO CLOSE", self.footer_font, self.muted,
                  (480, 664), centered=True)
        self.present()
