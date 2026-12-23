import pygame

from config import HOME_TILE, WHITE
from ui import (MODAL_VISIBLE_ROWS, MenuButton, ModalMenu, draw_modal_header, draw_modal_label,
                draw_modal_panel, draw_modal_row, draw_modal_scroll_indicators, modal_list_layout)
from typography import LIST_TEXT_PADDING, text_font


class ExerciseReorderModal:
    visible_rows = MODAL_VISIBLE_ROWS
    repeat_keys = ModalMenu.repeat_keys

    def __init__(self, page, on_save):
        self.page = page
        self.on_save = on_save
        self.items = []
        self.original_indices = []
        self.selected = 0
        self.scroll = 0
        self.subtitle = ""
        self.is_open = False
        self.title_font = text_font("title")
        self.subtitle_font = text_font("caption")
        self.row_font = page.list_label_font
        self.number_font = page.list_label_font
        self.action_menu = ModalMenu(self.page, "Reorder Menu", (
            MenuButton("Move Up", lambda: self.move_item(-1)),
            MenuButton("Move Down", lambda: self.move_item(1)),
        ), vertical=True)

    def open(self, items, selected=0, subtitle=""):
        self.items = list(items)
        self.original_indices = list(range(len(self.items)))
        self.selected = max(0, min(selected, len(self.items) - 1))
        self.scroll = 0
        self.subtitle = subtitle
        self.is_open = True
        self.action_menu.close()
        self.ensure_selected_visible()

    def close(self):
        self.is_open = False
        self.action_menu.close()

    def row_rect(self, index):
        return self.list_layout()[1][index]

    def list_layout(self):
        panel, rows, self.scroll = modal_list_layout(
            [item.name for item in self.items], self.row_font,
            260 * 3 - 156 - LIST_TEXT_PADDING,
            self.selected, self.scroll, subtitle=bool(self.subtitle))
        return panel, rows

    def panel_rect(self):
        return self.list_layout()[0]

    def control_rect(self, index):
        panel = self.panel_rect()
        return pygame.Rect(30 + index * 65, panel.bottom - 30, 60, 24)

    def repeat_rect(self, index):
        return self.control_rect(index)

    def repeat_target(self):
        return self.action_menu if self.action_menu.is_open else self

    def ensure_selected_visible(self):
        self.list_layout()

    def select_item(self, offset):
        if not self.items:
            return
        self.selected = max(0, min(self.selected + offset, len(self.items) - 1))
        self.ensure_selected_visible()

    def move_item(self, offset):
        target = self.selected + offset
        if not 0 <= target < len(self.items):
            return
        self.items[self.selected], self.items[target] = (
            self.items[target], self.items[self.selected]
        )
        self.original_indices[self.selected], self.original_indices[target] = (
            self.original_indices[target], self.original_indices[self.selected]
        )
        self.selected = target
        self.ensure_selected_visible()

    def save(self):
        self.on_save(
            list(self.items), list(self.original_indices),
            self.original_indices[self.selected],
        )
        self.close()

    def click(self, position):
        if not self.is_open:
            return
        if self.action_menu.is_open:
            self.action_menu.click(position)
            return
        for row in range(min(len(self.list_layout()[1]), len(self.items) - self.scroll)):
            if self.row_rect(row).collidepoint(position):
                self.selected = self.scroll + row
                return
        for index, rect in enumerate(self.control_rect(i) for i in range(4)):
            if rect.collidepoint(position):
                if index == 0:
                    self.select_item(-1)
                elif index == 1:
                    self.select_item(1)
                elif index == 2:
                    self.action_menu.open()
                else:
                    self.save()
                return
        self.close()

    def navigate(self, key):
        if not self.is_open:
            return
        if self.action_menu.is_open:
            self.action_menu.navigate(key)
            return
        if key in ("BACK", "4"):
            self.save()
        elif key in ("UP", "1"):
            self.select_item(-1)
        elif key in ("DOWN", "2"):
            self.select_item(1)
        elif key in ("SELECT", "3"):
            self.action_menu.open()

    def draw(self):
        if not self.is_open:
            return
        page = self.page
        page.app.modal_visible = True
        shade = pygame.Surface(page.canvas.get_size(), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 190))
        page.canvas.blit(shade, (0, 0))

        panel = self.panel_rect()
        draw_modal_panel(page, pygame.Rect(panel.x * 3, panel.y * 3,
                                          panel.width * 3, panel.height * 3))
        draw_modal_header(page, panel, "Reorder Exercises", self.title_font,
                          self.subtitle, self.subtitle_font)

        rows = self.list_layout()[1]
        for row in range(min(len(rows), len(self.items) - self.scroll)):
            index = self.scroll + row
            logical_rect = self.row_rect(row)
            rect = pygame.Rect(logical_rect.x * 3, logical_rect.y * 3,
                               logical_rect.width * 3, logical_rect.height * 3)
            selected = index == self.selected
            draw_modal_row(page, rect, selected)
            pygame.draw.line(page.canvas, page.border,
                             (rect.x + 132, rect.y + 12),
                             (rect.x + 132, rect.bottom - 12), 3)
            page.text(str(index + 1), self.number_font, WHITE,
                      (rect.x + LIST_TEXT_PADDING + 36,
                       rect.centery - self.number_font.get_height() // 2),
                      centered=True)
            max_width = rect.width - 156 - LIST_TEXT_PADDING
            draw_modal_label(page, self.items[index].name, self.row_font, WHITE,
                             rect, rect.x + 156, max_width)
        draw_modal_scroll_indicators(page, len(self.items), self.scroll, rows)

        labels = ("UP", "DOWN", "MENU", "BACK")
        for index, label in enumerate(labels):
            logical_rect = self.control_rect(index)
            rect = pygame.Rect(logical_rect.x * 3, logical_rect.y * 3,
                               logical_rect.width * 3, logical_rect.height * 3)
            page.panel(rect, HOME_TILE, page.accent if label == "MENU" else page.border,
                       radius=18, width=6 if label == "MENU" else 3)
            page.draw_footer_content(label, rect, WHITE)
        self.action_menu.draw(
            self.items[self.selected].name if self.items else self.subtitle
        )
