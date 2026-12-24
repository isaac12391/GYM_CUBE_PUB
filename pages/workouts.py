import pygame

from pages.base import ReferencePage, visible_list_rows
from typography import LIST_TEXT_PADDING, text_font, ui_font


class WorkoutsPage(ReferencePage):
    title = "SELECT WORKOUT"
    def __init__(self, app):
        super().__init__(app)
        self.label_font = self.list_label_font
        self.detail_font = self.list_detail_font
        self.count_font = text_font("caption")
        self.active_font = ui_font(26)

    def items(self):
        return self.app.db.workout_names()

    @staticmethod
    def row_rect(index):
        return pygame.Rect(2, 43 + index * 53, 316, 46)

    def menu_rects(self):
        active_plans = {session[1] for session in self.app.db.unfinished_sessions()}
        heights = [
            self.paired_list_height(plan, f"{len(self.app.db.workout_exercises(plan))} exercises",
                                    self.list_text_width(316 * 3, plan in active_plans),
                                    self.label_font, self.detail_font)
            for plan in self.items()
        ]
        return visible_list_rows(heights, self.app.selected, 43, 197)

    def list_text_width(self, row_width, active):
        if active:
            badge_width = self.active_font.size("ACTIVE")[0] + 78
            return row_width - LIST_TEXT_PADDING - 134 - badge_width - 18
        return row_width - 2 * LIST_TEXT_PADDING - 30

    def activate(self):
        if self.items():
            plan = self.items()[self.app.selected]
            session = next((session for session in self.app.db.unfinished_sessions()
                            if session[1] == plan), None)
            if session is None:
                self.app.start(plan)
            elif session[0] == self.app.session_id:
                self.app.show_exercises()
            else:
                self.app.continue_unfinished_workout(session)
        else:
            self.app.inform("Workout", "Create a workout first")

    def navigate(self, key):
        super().navigate({"1": "UP", "2": "DOWN", "3": "SELECT", "4": "BACK"}.get(key, key))

    def click(self, position):
        for index, key in enumerate(("UP", "DOWN", "SELECT", "BACK")):
            if self.shortcut_rect(index).collidepoint(position):
                self.navigate(key)
                return
        super().click(position)

    def draw(self):
        self.draw_frame(self.title)
        active_plans = {session[1] for session in self.app.db.unfinished_sessions()}
        if not self.items():
            self.text("Create a workout first", self.detail_font, self.muted,
                      (480, 300), centered=True)
        rows = self.menu_rects()
        for index, row in rows:
            plan = self.items()[index]
            rect = row
            rect = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
            selected = index == self.app.selected
            self.draw_card(rect, selected)
            label = plan
            count = len(self.app.db.workout_exercises(plan))
            detail = f"{count} exercises"
            self.draw_paired_list_text(rect, label, detail, self.label_font,
                                       self.detail_font, (194, 212, 234),
                                       self.list_text_width(rect.width, plan in active_plans))
            if plan in active_plans:
                self.draw_active_badge(rect)
            self.draw_list_chevron(rect)
        self.draw_list_scroll_indicators(rows, len(self.items()))
        self.draw_footer(("UP", "DOWN", "SELECT", "HOME"))
        self.present()

    def draw_card(self, rect, selected):
        self.draw_selection_card(rect, selected)

    def draw_active_badge(self, row):
        width = self.active_font.size("ACTIVE")[0] + 78
        badge = pygame.Rect(0, 0, width, 50)
        badge.right = row.right - 134
        badge.centery = row.centery
        pygame.draw.rect(self.canvas, (17, 58, 42), badge, border_radius=25)
        pygame.draw.rect(self.canvas, (32, 140, 80), badge, width=2, border_radius=25)
        center = (badge.left + 31, badge.centery)
        phase = pygame.time.get_ticks() % 2400 / 1200
        pulse = 1 - abs(1 - phase)
        radius = round(15 + 12 * pulse)
        alpha = round(150 - 115 * pulse)
        glow = pygame.Surface((radius * 2 + 1, radius * 2 + 1), pygame.SRCALPHA)
        pygame.draw.circle(glow, (20, 185, 93, alpha), (radius, radius), radius)
        self.canvas.blit(glow, (center[0] - radius, center[1] - radius))
        pygame.draw.circle(self.canvas, (36, 228, 118), center, 9)
        self.text("ACTIVE", self.active_font, (154, 244, 187),
                  (badge.left + 51, badge.centery - self.active_font.get_height() // 2))
