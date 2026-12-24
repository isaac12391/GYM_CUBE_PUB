import time
from dataclasses import dataclass
from functools import lru_cache
from math import ceil
from typing import Callable, Optional

import pygame

from config import (BORDER, BLUE, GREEN, HEADER_CENTER_Y, HEIGHT, HOME_BLUE,
                    HOME_TILE, LIGHT_BLUE, MUTED, PANEL, PANEL_ALT, WHITE, WIDTH)
from typography import LIST_TEXT_PADDING, fit_list_text, limited_lines, text_font, wrap_text


MODAL_VISIBLE_ROWS = 4
MODAL_ROW_HEIGHT = 28
MODAL_ROW_GAP = 4
MODAL_MAX_CONTENT_HEIGHT = HEIGHT - 96


def modal_panel_rect(count):
    rows = max(1, min(MODAL_VISIBLE_ROWS, count))
    height = 88 + rows * MODAL_ROW_HEIGHT + (rows - 1) * MODAL_ROW_GAP
    return pygame.Rect(22, (HEIGHT - height) // 2, 276, height)


def modal_row_rect(index, count):
    panel = modal_panel_rect(count)
    return pygame.Rect(30, panel.y + 50 + index * (MODAL_ROW_HEIGHT + MODAL_ROW_GAP),
                       260, MODAL_ROW_HEIGHT)


def modal_footer_rect(index, count):
    panel = modal_panel_rect(count)
    return pygame.Rect(30 + index * 65, panel.bottom - 30, 60, 24)


@lru_cache(maxsize=32)
def _modal_row_heights(labels, font, width, _preset):
    return tuple(
        min(MODAL_MAX_CONTENT_HEIGHT,
            max(MODAL_ROW_HEIGHT, ceil((len(wrap_text(label, font, width))
                                      * font.get_height() + 18) / 3)))
        for label in labels
    )


def modal_list_layout(labels, font, width, selected, scroll, header=True, subtitle=False):
    preset = getattr(getattr(font, "settings", None), "size", None)
    heights = _modal_row_heights(tuple(labels), font, width, preset)
    if not heights:
        heights = [MODAL_ROW_HEIGHT]
        selected = scroll = 0
    else:
        selected = max(0, min(selected, len(heights) - 1))
        scroll = max(0, min(scroll, selected))

    def visible_from(start):
        used = 0
        end = start
        while end < len(heights) and end - start < MODAL_VISIBLE_ROWS:
            height = heights[end] + (MODAL_ROW_GAP if end > start else 0)
            if used + height > MODAL_MAX_CONTENT_HEIGHT:
                break
            used += height
            end += 1
        return end, used

    end, content_height = visible_from(scroll)
    while selected >= end:
        scroll += 1
        end, content_height = visible_from(scroll)
    row_top = 50 if subtitle else 32 if header else 8
    panel_height = row_top + 38 + content_height
    panel = pygame.Rect(22, (HEIGHT - panel_height) // 2, 276, panel_height)
    rows = []
    y = panel.y + row_top
    for height in heights[scroll:end]:
        rows.append(pygame.Rect(30, y, 260, height))
        y += height + MODAL_ROW_GAP
    return panel, rows, scroll


def draw_modal_label(page, value, font, color, rect, x, width):
    lines = limited_lines(wrap_text(value, font, width), font, width,
                          max(1, (rect.height - 18) // font.get_height()))
    y = rect.centery - len(lines) * font.get_height() // 2
    for line in lines:
        page.text(line, font, color, (x, y))
        y += font.get_height()


def draw_modal_header(page, panel, title, title_font, subtitle="", subtitle_font=None):
    if title:
        page.text(fit_list_text(title, title_font, 756), title_font, WHITE,
                  (panel.centerx * 3, (panel.y + 5) * 3), centered=True)
    if subtitle:
        font = subtitle_font if subtitle_font is not None else text_font("caption")
        page.text(fit_list_text(subtitle, font, 720), font, MUTED,
                  (panel.centerx * 3, (panel.y + 29) * 3), centered=True)


def draw_scroll_chevron(surface, center, color, direction):
    x, y = center
    pygame.draw.lines(surface, color, False, [
        (x - 17, y - 6 * direction),
        (x, y + 6 * direction),
        (x + 17, y - 6 * direction),
    ], 5)


def draw_modal_scroll_indicators(page, count, scroll, rows=None):
    if rows is None:
        rows = [modal_row_rect(index, count) for index in range(MODAL_VISIBLE_ROWS)]
    visible = len(rows)
    if not rows or count <= visible:
        return
    first, last = rows[0], rows[-1]
    track = pygame.Rect(879, first.y * 3, 6, (last.bottom - first.y) * 3)
    pygame.draw.rect(page.canvas, page.border, track, border_radius=3)
    thumb_height = max(12, track.height * visible // count)
    thumb_y = track.y + (track.height - thumb_height) * scroll // (count - visible)
    pygame.draw.rect(page.canvas, page.accent,
                     (track.x, thumb_y, track.width, thumb_height), border_radius=3)
    if scroll == 0 and visible < count:
        draw_scroll_chevron(page.canvas, (480, (rows[-1].bottom + 4) * 3), page.accent, 1)


def draw_modal_panel(page, rect):
    page.panel(rect, (7, 16, 20), page.accent, radius=42, width=6)


def draw_modal_backdrop(page):
    page.app.modal_visible = True
    shade = pygame.Surface(page.canvas.get_size(), pygame.SRCALPHA)
    shade.fill((0, 0, 0, 190))
    page.canvas.blit(shade, (0, 0))


def draw_modal_row(page, rect, selected, destructive=False, success=False):
    if selected and destructive:
        fill = (72, 27, 30)
        border = (224, 109, 102)
    elif success:
        fill = (18, 52, 35) if selected else HOME_TILE
        border = GREEN
    else:
        fill = HOME_BLUE if selected else HOME_TILE
        border = page.accent if selected else page.border
    page.panel(rect, fill, border, radius=30, width=6 if selected else 3)


@dataclass(frozen=True)
class MenuButton:
    label: str
    on_select: Optional[Callable[[], None]] = None
    kind: str = "normal"
    enabled: bool = True


class InfoModal:
    """A title and summary with acknowledgment controls, not selectable items."""

    repeat_keys = ()

    def __init__(self, page, title):
        self.page = page
        self.title = title
        self.summary = ""
        self.subtitle = ""
        self.dismissible = True
        self.is_open = False
        self.title_font = text_font("title")
        self.subtitle_font = text_font("caption")
        self.summary_font = text_font("primary")

    def open(self, summary, subtitle="", dismissible=True):
        self.summary = summary
        self.subtitle = subtitle
        self.dismissible = dismissible
        self.is_open = True

    def close(self):
        self.is_open = False

    def layout(self):
        panel, rows, _ = modal_list_layout(
            (self.summary,), self.summary_font, 260 * 3 - 2 * LIST_TEXT_PADDING,
            0, 0, header=bool(self.title or self.subtitle), subtitle=bool(self.subtitle))
        return panel, rows[0]

    def panel_rect(self):
        return self.layout()[0]

    def summary_rect(self):
        return self.layout()[1]

    def footer_rect(self, index):
        panel = self.panel_rect()
        return pygame.Rect(30 + index * 65, panel.bottom - 30, 60, 24)

    def navigate(self, key):
        if self.is_open and self.dismissible and key in ("SELECT", "BACK", "3", "4"):
            self.close()

    def click(self, position):
        if not self.is_open or not self.dismissible:
            return
        if (self.footer_rect(2).collidepoint(position)
                or self.footer_rect(3).collidepoint(position)
                or not self.panel_rect().collidepoint(position)):
            self.close()

    def draw(self):
        if not self.is_open:
            return
        page = self.page
        draw_modal_backdrop(page)
        panel, summary = self.layout()
        draw_modal_panel(page, pygame.Rect(panel.x * 3, panel.y * 3,
                                          panel.width * 3, panel.height * 3))
        draw_modal_header(page, panel, self.title, self.title_font,
                          self.subtitle, self.subtitle_font)
        rect = pygame.Rect(summary.x * 3, summary.y * 3,
                           summary.width * 3, summary.height * 3)
        draw_modal_label(page, self.summary, self.summary_font, WHITE, rect,
                         rect.x + LIST_TEXT_PADDING, rect.width - 2 * LIST_TEXT_PADDING)
        for index, label in enumerate(("", "", "SELECT", "BACK")):
            footer = self.footer_rect(index)
            rect = pygame.Rect(footer.x * 3, footer.y * 3, footer.width * 3, footer.height * 3)
            page.draw_footer_panel(label, rect, radius=18)
            page.draw_footer_content(label, rect, WHITE)


class ModalMenu:
    """A centered action menu rendered on a ReferencePage canvas."""

    repeat_keys = ("1", "2", "UP", "DOWN")

    def __init__(self, page, title, buttons, vertical=False):
        self.page = page
        self.title = title
        self.subtitle = ""
        self.buttons = tuple(buttons)
        self.vertical = vertical
        if not 1 <= len(self.buttons) <= 8:
            raise ValueError("ModalMenu requires between 1 and 8 buttons")
        if any(button.kind not in ("normal", "destructive", "secondary", "success")
               for button in self.buttons):
            raise ValueError("Unknown menu button kind")
        self.is_open = False
        self.selected = 0
        self.scroll = 0
        self.visible_rows = MODAL_VISIBLE_ROWS
        self.title_font = text_font("title")
        self.subtitle_font = text_font("caption")
        self.button_font = text_font("primary")

    def open(self, subtitle=""):
        self.subtitle = subtitle
        self.selected = next((index for index, button in enumerate(self.buttons)
                              if button.enabled), 0)
        self.scroll = max(0, self.selected - self.visible_rows + 1)
        self.is_open = True

    def close(self):
        self.is_open = False

    def vertical_layout(self):
        panel = self.panel_rect()
        return panel.y, panel.height, MODAL_ROW_HEIGHT, self.footer_rect(0).y

    def list_layout(self):
        panel, rows, self.scroll = modal_list_layout(
            [button.label for button in self.buttons], self.button_font,
            260 * 3 - 2 * LIST_TEXT_PADDING,
            self.selected, self.scroll, header=bool(self.title or self.subtitle),
            subtitle=bool(self.subtitle))
        return panel, rows

    def visible_indices(self):
        _, rows = self.list_layout()
        return range(self.scroll, min(len(self.buttons), self.scroll + len(rows)))

    def panel_rect(self):
        if self.vertical:
            return self.list_layout()[0]
        return pygame.Rect(22, 63, 276, 108)

    def button_rect(self, index):
        if not 0 <= index < len(self.buttons):
            raise IndexError("menu button index out of range")
        count = len(self.buttons)
        if self.vertical:
            return self.list_layout()[1][index - self.scroll]
        available = 260 - 10 * (count - 1)
        left = 30 + index * 10 + available * index // count
        right = 30 + index * 10 + available * (index + 1) // count
        return pygame.Rect(left, 128, right - left, MODAL_ROW_HEIGHT)

    def footer_rect(self, index):
        if self.vertical:
            panel = self.panel_rect()
            return pygame.Rect(30 + index * 65, panel.bottom - 30, 60, 24)
        return pygame.Rect(30 + index * 65, 178, 60, 24)

    def repeat_rect(self, index):
        return self.footer_rect(index) if self.vertical else None

    def activate(self):
        button = self.buttons[self.selected]
        if not button.enabled:
            return
        self.close()
        if button.on_select is not None:
            button.on_select()

    def click(self, position):
        if not self.is_open:
            return
        for index in self.visible_indices() if self.vertical else range(len(self.buttons)):
            if self.button_rect(index).collidepoint(position):
                if self.buttons[index].enabled:
                    self.selected = index
                    self.activate()
                return
        if self.vertical:
            for index, key in enumerate(("UP", "DOWN", "SELECT", "BACK")):
                if self.footer_rect(index).collidepoint(position):
                    self.navigate(key)
                    return
        self.close()

    def navigate(self, key):
        if not self.is_open:
            return
        if key in ("BACK", "4"):
            self.close()
        elif key in ("UP", "DOWN", "1", "2"):
            direction = -1 if key in ("UP", "1") else 1
            for offset in range(1, len(self.buttons) + 1):
                index = (self.selected + direction * offset) % len(self.buttons)
                if self.buttons[index].enabled:
                    self.selected = index
                    if self.vertical:
                        self.list_layout()
                    break
        elif key in ("SELECT", "3"):
            self.activate()

    def draw(self, subtitle):
        if not self.is_open:
            return
        self.subtitle = subtitle
        page = self.page
        draw_modal_backdrop(page)

        panel_rect = self.panel_rect()
        panel = pygame.Rect(panel_rect.x * 3, panel_rect.y * 3,
                            panel_rect.width * 3, panel_rect.height * 3)
        draw_modal_panel(page, panel)
        draw_modal_header(page, panel_rect, self.title, self.title_font,
                          subtitle, self.subtitle_font)

        for index in self.visible_indices() if self.vertical else range(len(self.buttons)):
            button = self.buttons[index]
            rect = self.button_rect(index)
            rect = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
            selected = button.enabled and index == self.selected
            destructive = button.kind == "destructive"
            success = button.kind == "success"
            draw_modal_row(page, rect, selected, destructive, success)
            font = self.button_font
            color = MUTED if not button.enabled else (
                (224, 109, 102) if destructive else (
                    GREEN if success else WHITE
                )
            )
            if self.vertical:
                draw_modal_label(page, button.label, font, color, rect,
                                 rect.x + LIST_TEXT_PADDING,
                                 rect.width - 2 * LIST_TEXT_PADDING)
            else:
                page.list_text(button.label, font, color,
                               (rect.x + LIST_TEXT_PADDING,
                                rect.centery - font.get_height() // 2),
                               rect.width - 2 * LIST_TEXT_PADDING)
        if self.vertical:
            draw_modal_scroll_indicators(page, len(self.buttons), self.scroll,
                                         self.list_layout()[1])
            for index, label in enumerate(("UP", "DOWN", "SELECT", "BACK")):
                rect = self.footer_rect(index)
                rect = pygame.Rect(rect.x * 3, rect.y * 3,
                                   rect.width * 3, rect.height * 3)
                page.draw_footer_panel(label, rect, radius=18)
                page.draw_footer_content(label, rect, WHITE)


class ListModal:
    """A scrollable single-selection list for a ReferencePage."""

    visible_rows = MODAL_VISIBLE_ROWS
    repeat_keys = ModalMenu.repeat_keys

    def __init__(self, page, title, options, on_select):
        self.page = page
        self.title = title
        self.options = tuple(options)
        self.on_select = on_select
        self.is_open = False
        self.selected = 0
        self.scroll = 0
        self.title_font = text_font("title")
        self.item_font = page.list_label_font

    def open(self, options=None):
        if options is not None:
            self.options = tuple(options)
        self.selected = 0
        self.scroll = 0
        self.is_open = True

    def close(self):
        self.is_open = False

    def row_rect(self, index):
        return self.list_layout()[1][index]

    def list_layout(self):
        panel, rows, self.scroll = modal_list_layout(
            self.options, self.item_font,
            260 * 3 - 2 * LIST_TEXT_PADDING,
            self.selected, self.scroll)
        return panel, rows

    def panel_rect(self):
        return self.list_layout()[0]

    def footer_rect(self, index):
        panel = self.panel_rect()
        return pygame.Rect(30 + index * 65, panel.bottom - 30, 60, 24)

    def repeat_rect(self, index):
        return self.footer_rect(index)

    def activate(self):
        if self.options:
            option = self.options[self.selected]
            self.close()
            self.on_select(option)

    def navigate(self, key):
        if not self.is_open:
            return
        if key in ("BACK", "4"):
            self.close()
        elif key in ("UP", "1", "DOWN", "2") and self.options:
            self.selected = (self.selected + (
                -1 if key in ("UP", "1") else 1
            )) % len(self.options)
            self.list_layout()
        elif key in ("SELECT", "3"):
            self.activate()

    def click(self, position):
        if not self.is_open:
            return
        for row in range(min(len(self.list_layout()[1]), len(self.options) - self.scroll)):
            if self.row_rect(row).collidepoint(position):
                self.selected = self.scroll + row
                self.activate()
                return
        for index, key in enumerate(("UP", "DOWN", "SELECT", "BACK")):
            if self.footer_rect(index).collidepoint(position):
                self.navigate(key)
                return
        self.close()

    def draw(self):
        if not self.is_open:
            return
        page = self.page
        draw_modal_backdrop(page)

        panel = self.panel_rect()
        draw_modal_panel(page, pygame.Rect(panel.x * 3, panel.y * 3,
                                          panel.width * 3, panel.height * 3))
        draw_modal_header(page, panel, self.title, self.title_font)

        rows = self.list_layout()[1]
        for row, option in enumerate(self.options[self.scroll:self.scroll + len(rows)]):
            rect = self.row_rect(row)
            rect = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
            selected = self.scroll + row == self.selected
            draw_modal_row(page, rect, selected)
            draw_modal_label(page, option, self.item_font, WHITE, rect,
                             rect.x + LIST_TEXT_PADDING,
                             rect.width - 2 * LIST_TEXT_PADDING)

        draw_modal_scroll_indicators(page, len(self.options), self.scroll, rows)
        if not self.options:
            rect = self.row_rect(0)
            page.list_text("No options available", self.item_font, MUTED,
                           (rect.x * 3 + LIST_TEXT_PADDING,
                            rect.centery * 3 - self.item_font.get_height() // 2),
                           rect.width * 3 - 2 * LIST_TEXT_PADDING)
        for index, label in enumerate(("Up", "Down", "Select", "Back")):
            rect = self.footer_rect(index)
            rect = pygame.Rect(rect.x * 3, rect.y * 3, rect.width * 3, rect.height * 3)
            page.draw_footer_panel(label, rect, radius=18)
            page.draw_footer_content(label, rect, WHITE)


class TapHoldButton:
    """Handle a tap on release or a hold after a configurable duration."""

    tap_seconds = 0.4

    def __init__(self, on_tap, on_hold, hold_seconds=1.5):
        if hold_seconds <= 0:
            raise ValueError("hold_seconds must be positive")
        self.on_tap = on_tap
        self.on_hold = on_hold
        self.hold_seconds = hold_seconds
        self.press_start = None

    def press(self):
        self.press_start = time.monotonic()

    def cancel(self):
        self.press_start = None

    def update(self):
        if self.press_start is not None and self.progress() >= 1:
            self.cancel()
            self.on_hold()

    def release(self, inside=True):
        if self.press_start is None:
            return
        progress = self.progress()
        self.cancel()
        if inside and progress >= 1:
            self.on_hold()
        elif inside and progress < self.tap_seconds / self.hold_seconds:
            self.on_tap()

    def progress(self):
        if self.press_start is None:
            return 0.0
        return min(1.0, max(0.0, (time.monotonic() - self.press_start)
                            / self.hold_seconds))

    def draw_progress(self, surface, rect, radius=16, color=(0, 204, 239, 70)):
        if self.press_start is None:
            return
        progress = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(progress, color, progress.get_rect(), border_radius=radius)
        surface.blit(
            progress, rect.topleft,
            pygame.Rect(0, 0, int(rect.width * self.progress()), rect.height),
        )


class UI:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("GYM CUBE")
        self.screen = pygame.display.set_mode(
            (WIDTH, HEIGHT), pygame.FULLSCREEN | pygame.SCALED
        )
        self.clock = pygame.time.Clock()
        self.font = text_font("primary", scale=1)
        self.small_font = text_font("secondary", scale=1)
        self.tiny_font = text_font("caption", scale=1)
        self.large_font = text_font("result", scale=1)
        self.title_font = text_font("title", scale=1)

    def text(self, value, x, y, font=None, color=WHITE):
        surface = (font or self.font).render(str(value), True, color)
        self.screen.blit(surface, (x, y))

    def header(self, title, back=True):
        pygame.draw.rect(self.screen, PANEL, (0, 0, WIDTH, 35))
        if back:
            self.text("<", 2, HEADER_CENTER_Y - self.large_font.get_height() // 2,
                      self.large_font)
        self.text(title, 26 if back else 8,
                  HEADER_CENTER_Y - self.title_font.get_height() // 2, self.title_font)
        pygame.draw.line(self.screen, BORDER, (0, 35), (WIDTH, 35))

    def button(self, rect, label, selected=False, color=None, font=None):
        pygame.draw.rect(
            self.screen, color or (BLUE if selected else PANEL_ALT), rect, border_radius=8
        )
        if selected:
            pygame.draw.rect(self.screen, LIGHT_BLUE, rect, 1, border_radius=8)
        button_font = font or self.small_font
        self.text(
            label, rect.x + LIST_TEXT_PADDING // 3,
            rect.y + (rect.height - button_font.get_height()) // 2, button_font,
        )
        return rect
