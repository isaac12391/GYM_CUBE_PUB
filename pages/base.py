import pygame
from math import ceil

from config import HEADER_CENTER_Y, HEIGHT, HOME_BACKGROUND, HOME_BLUE, HOME_TILE, MUTED, WHITE, WIDTH
from typography import (LIST_CHEVRON_SPACE, LIST_TEXT_PADDING, fit_list_text, limited_lines, list_fonts,
                        text_font, wrap_text)
from ui import draw_scroll_chevron


def visible_list_rows(heights, selected, top, bottom, gap=7):
    if not heights:
        return []
    selected = min(max(0, selected), len(heights) - 1)
    limit = bottom - top
    heights = [min(limit, height) for height in heights]
    start = selected
    used = heights[start]
    while start and used + gap + heights[start - 1] <= limit:
        start -= 1
        used += gap + heights[start]
    rows = []
    y = top
    for index in range(start, len(heights)):
        if y + heights[index] > bottom:
            break
        rows.append((index, pygame.Rect(2, y, 316, heights[index])))
        y += heights[index] + gap
    return rows


def draw_list_scroll_indicators(surface, rows, count, top, bottom, color, scale=3,
                                footer_top=210):
    if not rows or len(rows) >= count:
        return
    first = rows[0][0]
    visible = len(rows)
    track = pygame.Rect(315 * scale, top * scale, 3 * scale, (bottom - top) * scale)
    pygame.draw.rect(surface, (28, 38, 48), track, border_radius=scale)
    thumb_height = max(12 * scale, track.height * visible // count)
    thumb_y = track.y + (track.height - thumb_height) * first // (count - visible)
    pygame.draw.rect(surface, color, (track.x, thumb_y, track.width, thumb_height),
                     border_radius=scale)
    if first == 0 and rows[-1][0] < count - 1:
        y = (rows[-1][1].bottom + footer_top) * scale // 2
        draw_scroll_chevron(surface, (160 * scale, y), color, 1)


def paired_list_lines(label, detail, label_font, detail_font, width, max_height, gap=8):
    label_lines = wrap_text(label, label_font, width)
    detail_lines = wrap_text(detail, detail_font, width)
    label_height = label_font.get_height()
    detail_height = detail_font.get_height()
    label_limit = max(1, (max_height - gap - detail_height) // label_height)
    label_lines = limited_lines(label_lines, label_font, width, label_limit)
    detail_limit = max(1, (max_height - gap - len(label_lines) * label_height)
                       // detail_height)
    detail_lines = limited_lines(detail_lines, detail_font, width, detail_limit)
    height = len(label_lines) * label_height + gap + len(detail_lines) * detail_height
    return label_lines, detail_lines, height


class Page:
    back_page = "home"
    repeat_keys = ("UP", "DOWN")

    def __init__(self, app):
        self.app = app

    def items(self):
        return []

    def menu_rects(self):
        return []

    def activate(self):
        raise NotImplementedError

    def draw(self):
        raise NotImplementedError

    def click(self, position):
        for index, rect in self.menu_rects():
            if rect.collidepoint(position):
                self.app.selected = index
                self.activate()
                return

    def mouse_up(self, position):
        pass

    def input_down(self, key, source):
        return False

    def input_up(self, key, source):
        pass

    def cancel_input(self):
        pass

    def repeat_target(self):
        return self

    def repeat_state(self):
        return None

    def repeat_rect(self, index):
        return None

    def navigate(self, key):
        app = self.app
        if key == "BACK":
            app.back()
        elif key == "UP":
            app.selected = (app.selected - 1) % max(1, len(self.items()))
        elif key == "DOWN":
            app.selected = (app.selected + 1) % max(1, len(self.items()))
        elif key == "SELECT":
            self.activate()


class ReferencePage(Page):
    repeat_keys = ("1", "2", "UP", "DOWN")
    accent = (0, 204, 239)
    border = (76, 100, 118)
    muted = (179, 191, 203)
    header_center = HEADER_CENTER_Y * 3
    primary_footer_labels = ("SELECT", "SAVE")
    superset_visible_members = 3

    def __init__(self, app):
        super().__init__(app)
        # Render at 3x to keep text and rounded borders smooth on the TFT.
        self.canvas = pygame.Surface((WIDTH * 3, HEIGHT * 3))
        self.title_font = text_font("title")
        self.number_font = text_font("primary")
        self.footer_font = text_font("caption")
        self.list_label_font, self.list_detail_font = list_fonts()
        self.superset_name_font = self.list_label_font
        self.superset_detail_font = self.list_detail_font

    @staticmethod
    def shortcut_rect(index):
        return pygame.Rect(2 + index * 80, 210, 77, 28)

    def repeat_rect(self, index):
        return self.shortcut_rect(index)

    def panel(self, rect, color, border, radius=18, width=4):
        pygame.draw.rect(self.canvas, color, rect, border_radius=radius)
        glow = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(glow, (255, 255, 255, 8), glow.get_rect(), border_radius=radius)
        fade = pygame.Surface((1, rect.height), pygame.SRCALPHA)
        for y in range(rect.height):
            fade.set_at((0, y), (255, 255, 255, 255 * (rect.height - y) // rect.height))
        glow.blit(pygame.transform.scale(fade, rect.size), (0, 0),
                  special_flags=pygame.BLEND_RGBA_MULT)
        self.canvas.blit(glow, rect)
        pygame.draw.rect(self.canvas, border, rect, width, border_radius=radius)

    def text(self, value, font, color, position, centered=False):
        surface = font.render(value, True, color)
        rect = surface.get_rect()
        if centered:
            rect.midtop = position
        else:
            rect.topleft = position
        self.canvas.blit(surface, rect)

    def list_text(self, value, font, color, position, width):
        self.text(fit_list_text(value, font, width), font, color, position)

    def paired_list_height(self, label, detail, width, label_font, detail_font):
        _, _, height = paired_list_lines(label, detail, label_font, detail_font,
                                         width, 154 * 3 - 24)
        return max(46, ceil((height + 24) / 3))

    def draw_paired_list_text(self, rect, label, detail, label_font, detail_font,
                              detail_color, width):
        labels, details, height = paired_list_lines(
            label, detail, label_font, detail_font, width, rect.height - 24)
        y = rect.centery - height // 2
        x = rect.x + LIST_TEXT_PADDING
        for line in labels:
            self.text(line, label_font, WHITE, (x, y))
            y += label_font.get_height()
        y += 8
        for line in details:
            self.text(line, detail_font, detail_color, (x, y))
            y += detail_font.get_height()

    def fitted_text(self, value, font, color, rect, centered=False):
        surface = font.render(value, True, color)
        scale = min(1, rect.width / max(1, surface.get_width()),
                    rect.height / max(1, surface.get_height()))
        if scale < 1:
            surface = pygame.transform.smoothscale(
                surface, (max(1, round(surface.get_width() * scale)),
                          max(1, round(surface.get_height() * scale)))
            )
        position = (
            surface.get_rect(center=rect.center).topleft if centered
            else (rect.x, rect.centery - surface.get_height() // 2)
        )
        if scale < 1:
            self.canvas.blit(surface, position)
        else:
            self.text(value, font, color, position)

    def fitted_wrapped_text(self, value, font, color, rect, centered=False):
        lines = wrap_text(value, font, rect.width)
        if len(lines) == 1:
            self.fitted_text(value, font, color, rect, centered=centered)
            return

        surfaces = [font.render(line, True, color) for line in lines]
        width = max(surface.get_width() for surface in surfaces)
        height = sum(surface.get_height() for surface in surfaces)
        content = pygame.Surface((max(1, width), max(1, height)), pygame.SRCALPHA)
        y = 0
        for surface in surfaces:
            content.blit(surface, (0, y))
            y += surface.get_height()

        scale = min(1, rect.width / content.get_width(),
                    rect.height / content.get_height())
        if scale < 1:
            content = pygame.transform.smoothscale(
                content, (max(1, round(content.get_width() * scale)),
                          max(1, round(content.get_height() * scale)))
            )
        position = (
            (rect.centerx - content.get_width() // 2 if centered else rect.x),
            rect.centery - content.get_height() // 2,
        )
        self.canvas.blit(content, position)

    def header_text(self, value, font, color, x):
        self.text(value, font, color, (x, self.header_center - font.get_height() // 2))

    def header_rect(self, x, width, height):
        rect = pygame.Rect(x, 0, width, height)
        rect.centery = self.header_center
        return rect

    def draw_frame(self, title):
        self.canvas.fill(HOME_BACKGROUND)
        self.draw_header(title)

    def draw_header(self, title, badge=None, badge_font=None):
        right = 834 if self.app.battery is not None else 954
        if badge:
            badge_rect = self.draw_count_pill(badge, badge_font or self.footer_font)
            right = badge_rect.left - 24
        rect = self.header_rect(24, right - 24, 63)
        if title:
            self.fitted_text(title, self.title_font, WHITE, rect)
        return rect

    def draw_badge(self, rect, label, font):
        self.panel(rect, HOME_BLUE, self.accent, radius=27, width=3)
        self.fitted_text(label, font, WHITE, rect.inflate(-18, 0), centered=True)

    def draw_selection_card(self, rect, selected):
        self.panel(rect, HOME_BLUE if selected else HOME_TILE,
                   self.accent if selected else self.border,
                   radius=24, width=6 if selected else 3)

    def draw_list_chevron(self, rect, color=WHITE):
        x, y = rect.right - LIST_TEXT_PADDING - 12, rect.centery
        pygame.draw.lines(self.canvas, color, False,
                          [(x - 8, y - 14), (x + 5, y), (x - 8, y + 14)], 5)

    def draw_count_pill(self, label, font):
        label = fit_list_text(label, font, 312)
        badge = self.header_rect(0, font.size(label)[0] + 48, 54)
        badge.right = 834 if self.app.battery is not None else 954
        self.draw_badge(badge, label, font)
        return badge

    def draw_list_header(self, title, badge, font):
        self.canvas.fill(HOME_BACKGROUND)
        self.draw_header(title, badge, font)

    def draw_footer(self, labels, disabled=()):
        for index, label in enumerate(labels):
            rect = self.shortcut_rect(index)
            rect = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
            self.draw_footer_panel(label, rect, enabled=index not in disabled)
            self.draw_footer_content(label, rect, self.muted if index in disabled else WHITE)

    def draw_footer_hold_progress(self, index, button, label):
        if button.press_start is None:
            return
        rect = self.shortcut_rect(index)
        rect = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
        button.draw_progress(self.canvas, rect)
        self.draw_footer_content(label, rect, WHITE)

    def draw_list_scroll_indicators(self, rows, count, top=43, bottom=197):
        draw_list_scroll_indicators(self.canvas, rows, count, top, bottom, self.accent,
                                    footer_top=self.shortcut_rect(0).top)

    def draw_superset_scroll_indicators(self, rect, group, visible):
        if not visible:
            return
        start = group.index(visible[0])
        if start == 0 and len(visible) < len(group):
            draw_scroll_chevron(self.canvas, (rect.right - 30, rect.top + 45),
                                self.accent, 1)

    def draw_footer_panel(self, label, rect, fill=HOME_TILE, radius=16, width=3,
                          enabled=True):
        primary = enabled and label.upper() in self.primary_footer_labels
        self.panel(rect, fill, self.accent if primary else self.border, radius=radius,
                   width=max(6, width + 2) if primary else width)

    def draw_footer_content(self, label, rect, color):
        x, y = rect.center
        size = min(rect.width, rect.height) // 4
        width = max(3, size // 3)
        name = label.upper()
        if name in ("MENU/HOME", "MENU/SAVE", "MENU/BACK", "DELETE/BACK"):
            menu_rect = pygame.Rect(rect.x + 18, rect.y, 72, rect.height)
            action_rect = pygame.Rect(rect.right - 90, rect.y, 72, rect.height)
            self.draw_footer_content("DELETE" if name == "DELETE/BACK" else "MENU",
                                     menu_rect, color)
            pygame.draw.line(self.canvas, color, (x - 6, y + 18), (x + 6, y - 18), 4)
            action = {"MENU/HOME": "HOME", "MENU/SAVE": "SAVE_ICON",
                      "MENU/BACK": "BACK", "DELETE/BACK": "BACK"}[name]
            self.draw_footer_content(action, action_rect, color)
            return
        if name == "UP":
            points = [(x - size, y + size // 2), (x, y - size // 2),
                      (x + size, y + size // 2)]
        elif name == "DOWN":
            points = [(x - size, y - size // 2), (x, y + size // 2),
                      (x + size, y - size // 2)]
        elif name in ("LEFT", "RIGHT"):
            direction = -1 if name == "LEFT" else 1
            points = [(x - direction * size // 2, y - size),
                      (x + direction * size // 2, y),
                      (x - direction * size // 2, y + size)]
        elif name in ("SELECT", "SAVE"):
            points = [(x - size, y), (x - size // 3, y + size // 2),
                      (x + size, y - size // 2)]
        elif name == "SAVE_ICON":
            pygame.draw.rect(self.canvas, color,
                             (x - size, y - size, size * 2, size * 2), width)
            pygame.draw.rect(self.canvas, color,
                             (x - size // 2, y - size, size, size * 2 // 3), width)
            pygame.draw.rect(self.canvas, color,
                             (x - size // 2, y + size // 4, size, size * 3 // 4), width)
            return
        elif name == "HOME":
            points = [(x - size, y), (x, y - size), (x + size, y),
                      (x + size * 3 // 4, y)]
            pygame.draw.lines(self.canvas, color, False, points, width)
            points = [(x + size * 3 // 4, y), (x + size * 3 // 4, y + size),
                      (x + size // 4, y + size), (x + size // 4, y + size // 3),
                      (x - size // 4, y + size // 3), (x - size // 4, y + size),
                      (x - size * 3 // 4, y + size), (x - size * 3 // 4, y),
                      (x - size, y)]
        elif name == "BACK":
            arrow_size = max(6, size * 4 // 5)
            arrow_width = max(3, width * 4 // 5)
            self.draw_arrow((x, y), arrow_size, color, arrow_width, direction=-1)
            return
        elif name == "DELETE":
            color = (224, 109, 102) if color == WHITE else color
            pygame.draw.rect(self.canvas, color,
                             (x - size * 2 // 3, y - size // 2,
                              size * 4 // 3, size * 3 // 2), width, border_radius=3)
            pygame.draw.line(self.canvas, color,
                             (x - size, y - size * 3 // 4),
                             (x + size, y - size * 3 // 4), width)
            pygame.draw.line(self.canvas, color,
                             (x - size // 3, y - size),
                             (x + size // 3, y - size), width)
            return
        elif name == "ADD SET":
            plus_x = x - size
            pygame.draw.line(self.canvas, color, (plus_x - size // 2, y),
                             (plus_x + size // 2, y), width)
            pygame.draw.line(self.canvas, color, (plus_x, y - size // 2),
                             (plus_x, y + size // 2), width)
            weight_x = x + size
            half_bar = size * 3 // 4
            pygame.draw.line(self.canvas, color, (weight_x - half_bar, y),
                             (weight_x + half_bar, y), width)
            for offset, height in ((-half_bar, size * 3 // 4), (-size // 2, size),
                                   (size // 2, size), (half_bar, size * 3 // 4)):
                pygame.draw.line(self.canvas, color,
                                 (weight_x + offset, y - height // 2),
                                 (weight_x + offset, y + height // 2), width)
            return
        elif name in ("-", "+"):
            pygame.draw.line(self.canvas, color, (x - size, y), (x + size, y), width)
            if name == "+":
                pygame.draw.line(self.canvas, color, (x, y - size), (x, y + size), width)
            return
        elif name in ("MENU", "MENU_ICON", "LIST", "EXERCISE"):
            self.draw_bulleted_menu_icon((x, y), color, size, width)
            return
        elif name == "RANGE":
            pygame.draw.circle(self.canvas, color, (x, y), size, width)
            pygame.draw.lines(self.canvas, color, False, [
                (x, y - size * 2 // 3), (x, y), (x + size // 2, y + size // 3),
            ], width)
            return
        elif name == "CHART":
            for offset, height in ((-size, size), (0, size * 3 // 2),
                                   (size, size * 2)):
                pygame.draw.line(self.canvas, color, (x + offset, y + size),
                                 (x + offset, y + size - height), width)
            return
        elif name == "TABLE":
            pygame.draw.rect(self.canvas, color,
                             (x - size, y - size, size * 2, size * 2), width)
            pygame.draw.line(self.canvas, color, (x, y - size), (x, y + size), width)
            for offset in (-size // 3, size // 3):
                pygame.draw.line(self.canvas, color, (x - size, y + offset),
                                 (x + size, y + offset), width)
            return
        elif name == "SKIP":
            chevron_size = max(6, size * 2 // 5)
            arrow_width = max(3, width * 4 // 5)
            for center_x in (x - chevron_size, x + chevron_size):
                pygame.draw.lines(self.canvas, color, False, [
                    (center_x - chevron_size, y - chevron_size),
                    (center_x + chevron_size, y),
                    (center_x - chevron_size, y + chevron_size),
                ], arrow_width)
            return
        elif name == "NEXT":
            arrow_size = max(6, size * 4 // 5)
            arrow_width = max(3, width * 4 // 5)
            self.draw_arrow((x, y), arrow_size, color, arrow_width)
            return
        else:
            self.text(label, self.footer_font, color,
                      (x, y - self.footer_font.get_height() // 2), centered=True)
            return
        pygame.draw.lines(self.canvas, color, False, points, width)

    def draw_bulleted_menu_icon(self, center, color, size, width):
        x, y = center
        for offset in (-size, 0, size):
            pygame.draw.circle(self.canvas, color, (x - size, y + offset),
                               max(2, width // 2))
            pygame.draw.line(self.canvas, color, (x - size // 3, y + offset),
                             (x + size, y + offset), width)

    def draw_arrow(self, center, size, color, width, direction=1):
        x, y = center
        shaft_start = x - size if direction > 0 else x + size
        head_base = x + size // 3 if direction > 0 else x - size // 3
        tip = x + size if direction > 0 else x - size
        pygame.draw.line(self.canvas, color, (shaft_start, y), (tip, y), width)
        pygame.draw.lines(self.canvas, color, False, [
            (head_base, y - size), (tip, y), (head_base, y + size),
        ], width)

    def superset_member_height(self, member):
        _, name, sets, low, high, rest = member
        detail = f"{sets} sets \u2022 {low}\u2013{high} reps \u2022 {rest} s rest"
        _, _, height = paired_list_lines(name, detail, self.superset_name_font,
                                         self.superset_detail_font,
                                         732 - LIST_CHEVRON_SPACE, 372, gap=3)
        return min(390, max(120, ceil((height + 18) / 3) * 3))

    def take_superset_members(self, group, start, member_data):
        visible = []
        used = 0
        for index in group[start:start + self.superset_visible_members]:
            height = self.superset_member_height(member_data(index))
            if visible and used + height > 390:
                break
            visible.append(index)
            used += height
        return visible

    def superset_card_height(self, members):
        return min(154, ceil((72 + sum(self.superset_member_height(member)
                                      for member in members)) / 3))

    def superset_member_rects(self, rect, members):
        heights = [self.superset_member_height(member) for member in members]
        extra, remainder = divmod(max(0, rect.height - 62 - sum(heights)), len(heights))
        y = rect.y + 56
        rows = []
        for offset, height in enumerate(heights):
            height += extra + (1 if offset < remainder else 0)
            rows.append(pygame.Rect(rect.x, y, rect.width, height))
            y += height
        return rows

    def draw_superset_card(self, rect, members, selected, selected_member=None):
        """Draw a group using canvas coordinates and exercise data tuples."""
        self.draw_selection_card(rect, selected)
        badge = pygame.Rect(rect.x + LIST_TEXT_PADDING, rect.y + 6,
                            self.footer_font.size("Superset")[0] + 78, 44)
        self.panel(badge, HOME_BLUE, self.accent, radius=22, width=3)
        pygame.draw.ellipse(self.canvas, self.accent,
                            (badge.x + 12, badge.y + 10, 23, 16), 3)
        pygame.draw.ellipse(self.canvas, self.accent,
                            (badge.x + 23, badge.y + 18, 23, 16), 3)
        self.text("Superset", self.footer_font, WHITE,
                  (badge.centerx + 15, badge.centery - self.footer_font.get_height() // 2),
                  centered=True)
        content_top = rect.y + 56
        member_rects = self.superset_member_rects(rect, members)
        bracket_x = rect.x + 36
        pygame.draw.lines(self.canvas, self.accent, False, [
            (bracket_x + 16, content_top + 8), (bracket_x, content_top + 8),
            (bracket_x, rect.bottom - 16), (bracket_x + 16, rect.bottom - 16),
        ], 4)
        for offset, (member, member_rect) in enumerate(zip(members, member_rects)):
            top = member_rect.y
            if offset:
                pygame.draw.line(self.canvas, self.border,
                                 (rect.x + 70, top),
                                 (rect.right - LIST_TEXT_PADDING - LIST_CHEVRON_SPACE, top), 3)
            self.draw_superset_member(rect, member_rect, member, selected_member)
        self.draw_list_chevron(rect)

    def draw_superset_member(self, rect, member_rect, member, selected_member):
        index, name, sets, low, high, rest = member
        name_font = self.superset_name_font
        detail_font = self.superset_detail_font
        name_x = rect.x + LIST_TEXT_PADDING + 108
        max_width = rect.right - LIST_TEXT_PADDING - LIST_CHEVRON_SPACE - name_x
        detail = f"{sets} sets \u2022 {low}\u2013{high} reps \u2022 {rest} s rest"
        names, details, content_height = paired_list_lines(
            name, detail, name_font, detail_font, max_width, member_rect.height - 18, gap=3)
        y = member_rect.y + max(0, (member_rect.height - content_height) // 2)
        color = self.accent if index == selected_member else WHITE
        self.text(f"{index + 1}.", name_font, color,
                  (rect.x + LIST_TEXT_PADDING + 18, y))
        for line in names:
            self.text(line, name_font, WHITE, (name_x, y))
            y += name_font.get_height()
        y += 3
        for line in details:
            self.text(line, detail_font, (170, 211, 229), (name_x, y))
            y += detail_font.get_height()

    def present(self):
        pygame.transform.smoothscale(self.canvas, (WIDTH, HEIGHT), self.app.screen)
        self.app.reference_canvas = self.canvas


class SetFlowPage(ReferencePage):
    muted = (186, 198, 208)
    success = (38, 244, 94)

    def __init__(self, app):
        super().__init__(app)
        self.subtitle_font = text_font("secondary")
        self.exercise_font = text_font("primary")
        self.badge_font = text_font("caption")
        self.label_font = text_font("primary")
        self.detail_font = text_font("secondary")

    @staticmethod
    def summary_metric_layout(x, top, height, has_change):
        content_height = 30 + 6 + 70 + (8 + 50 if has_change else 0)
        y = top + (height - content_height) // 2
        label = pygame.Rect(x - 210, y, 335, 30)
        value = pygame.Rect(x - 210, label.bottom + 6, 335, 70)
        change = pygame.Rect(x - 210, value.bottom + 8, 335, 50)
        return label, value, change

    def draw_flow_frame(self, title, instruction, badge=None, show_exercise_name=True,
                        wrap_exercise_name=False, exercise_name=None):
        self.canvas.fill(HOME_BACKGROUND)
        offset = 0 if title else -105
        if title:
            self.fitted_text(title, self.title_font, WHITE, self.header_rect(24, 510, 63))
            self.fitted_text(instruction, self.subtitle_font, self.muted,
                             self.header_rect(600, 354, 63))
        pygame.draw.rect(self.canvas, (7, 11, 14),
                         pygame.Rect(6, 123 + offset, 948, 579 - offset),
                         border_radius=30)
        # Without a title, the exercise name and badge form the screen header.
        name_rect = (pygame.Rect(24, 139 + offset, 912, 63) if title
                     else self.header_rect(24, 912, 63))
        badge_rect = None
        if badge:
            badge_rect = (pygame.Rect(729, 144 + offset, 207, 54) if title
                          else self.header_rect(729, 207, 54))
            if self.app.battery is not None:
                badge_rect.right = 834
            name_rect.width = min(642, badge_rect.left - 42)
        elif self.app.battery is not None:
            name_rect.right = min(name_rect.right, (WIDTH - 34) * 3 - 12)
        if show_exercise_name:
            draw_text = self.fitted_wrapped_text if wrap_exercise_name else self.fitted_text
            name = self.app.exercise_data()[0] if exercise_name is None else exercise_name
            draw_text(name, self.title_font, WHITE, name_rect)
        if badge_rect:
            self.draw_badge(badge_rect, badge, self.badge_font)

    def draw_check(self, center, radius):
        pygame.draw.circle(self.canvas, self.success, center, radius)
        x, y = center
        pygame.draw.lines(self.canvas, (0, 25, 10), False,
                          [(x - radius // 2, y), (x - radius // 8, y + radius // 3),
                           (x + radius // 2, y - radius // 3)], max(4, radius // 5))

    def click(self, position):
        for index in range(4):
            if self.shortcut_rect(index).collidepoint(position):
                self.navigate(str(index + 1))
                return
        super().click(position)


class ListPage(ReferencePage):
    title = ""
    subtitle = None
    def menu_rects(self):
        items = self.items()
        top = 62 if self.subtitle else 43
        width = 316 * 3 - 2 * LIST_TEXT_PADDING - LIST_CHEVRON_SPACE
        heights = [
            max(46, ceil((len(wrap_text(item, self.list_label_font, width))
                          * self.list_label_font.get_height() + 36) / 3))
            for item in items
        ]
        return visible_list_rows(heights, self.app.selected, top, 197, gap=6)

    def click(self, position):
        for index, key in enumerate(("UP", "DOWN", "SELECT", "BACK")):
            if self.shortcut_rect(index).collidepoint(position):
                self.navigate(key)
                return
        super().click(position)

    def draw(self):
        self.draw_frame(self.title)
        if self.subtitle:
            self.fitted_text(self.subtitle, self.list_detail_font, self.muted,
                             pygame.Rect(36, 112, 888, 60))
        items = self.items()
        rows = self.menu_rects()
        for index, row in rows:
            rect = pygame.Rect(row.x * 3, row.y * 3, row.width * 3, row.height * 3)
            selected = index == self.app.selected
            self.draw_selection_card(rect, selected)
            width = rect.width - 2 * LIST_TEXT_PADDING - LIST_CHEVRON_SPACE
            line_height = self.list_label_font.get_height()
            lines = limited_lines(wrap_text(items[index], self.list_label_font, width),
                                  self.list_label_font, width,
                                  max(1, (rect.height - 36) // line_height))
            text_y = rect.centery - len(lines) * line_height // 2
            for line in lines:
                self.text(line, self.list_label_font, WHITE,
                          (rect.x + LIST_TEXT_PADDING, text_y))
                text_y += line_height
            self.draw_list_chevron(rect)
        self.draw_list_scroll_indicators(rows, len(items), 62 if self.subtitle else 43, 197)
        self.draw_footer(("UP", "DOWN", "SELECT", "BACK"))
        self.present()
