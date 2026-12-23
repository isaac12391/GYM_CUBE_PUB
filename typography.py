from contextlib import contextmanager
from contextvars import ContextVar
from math import ceil

import pygame


FONT_SCALE = 1.2
TEXT_ROLES = ("title", "primary", "secondary", "caption", "result")
FONT_SIZES = {
    "Small": (65, 58, 50, 40, 86),
    "Medium": (72, 64, 56, 44, 96),
    "Large": (79, 70, 62, 48, 106),
}
FONT_MULTIPLIERS = {"Small": 0.9, "Medium": 1.0, "Large": 1.1}
LIST_TEXT_PADDING = 54
LIST_CHEVRON_SPACE = 42


class FontSettings:
    def __init__(self, size="Medium"):
        self.size = size

    @property
    def size(self):
        return self._size

    @size.setter
    def size(self, value):
        if value not in FONT_SIZES:
            raise ValueError(f"Unknown font size: {value}")
        self._size = value


_default_settings = FontSettings()
_current_settings = ContextVar("font_settings", default=_default_settings)


@contextmanager
def using_font_settings(settings):
    token = _current_settings.set(settings)
    try:
        yield
    finally:
        _current_settings.reset(token)


class UIFont:
    def __init__(self, settings, size=None, role=None, scale=3):
        self.settings = settings
        self.base_size = size
        self.role = role
        self.scale = scale
        self._preset = None
        self._font = None

    def _current_font(self):
        if self._preset != self.settings.size:
            if self.role is None:
                size = self.base_size * FONT_MULTIPLIERS[self.settings.size]
            else:
                role_size = FONT_SIZES[self.settings.size][TEXT_ROLES.index(self.role)]
                size = ceil(role_size * self.scale / 3)
            self._font = pygame.font.Font(None, max(1, round(size * FONT_SCALE)))
            self._preset = self.settings.size
        return self._font

    def render(self, *args, **kwargs):
        return self._current_font().render(*args, **kwargs)

    def size(self, value):
        return self._current_font().size(value)

    def get_height(self):
        return self._current_font().get_height()


def ui_font(size):
    return UIFont(_current_settings.get(), size=size)


def text_font(role, scale=3):
    if role not in TEXT_ROLES:
        raise KeyError(role)
    return UIFont(_current_settings.get(), role=role, scale=scale)


def list_fonts(scale=3):
    return text_font("primary", scale), text_font("secondary", scale)


def wrap_text(value, font, width):
    lines = []
    for paragraph in value.split("\n"):
        start = len(lines)
        line = ""
        for word in paragraph.split():
            candidate = f"{line} {word}" if line else word
            if font.size(candidate)[0] <= width:
                line = candidate
                continue
            if line:
                if line or len(lines) == start:
                    lines.append(line)
                line = ""
            while word and font.size(word)[0] > width:
                end = 1
                while end < len(word) and font.size(word[:end + 1])[0] <= width:
                    end += 1
                lines.append(word[:end])
                word = word[end:]
            line = word
        lines.append(line)
    return lines


def limited_lines(lines, font, width, max_lines):
    if len(lines) <= max_lines:
        return lines
    result = lines[:max_lines]
    last = result[-1]
    while last and font.size(last + "...")[0] > width:
        last = last[:-1]
    result[-1] = last + "..."
    return result


def fit_list_text(value, font, width):
    if font.size(value)[0] <= width:
        return value
    while value and font.size(value + "...")[0] > width:
        value = value[:-1]
    return value + "..."
