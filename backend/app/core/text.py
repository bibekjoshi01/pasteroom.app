"""Cleaning user-supplied strings before they reach the database or headers.

PostgreSQL can't store the NUL character at all (inserting one raises an
error), and other control characters in names make no sense and can confuse
logs and terminals. Shared text keeps newlines and tabs, since code needs them.
"""

import re
import unicodedata
from pathlib import PurePosixPath, PureWindowsPath

_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f]")
_CONTROL_EXCEPT_WHITESPACE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

FILE_NAME_MAX = 255


def clean_line(value: str) -> str:
    """One-line labels (room names, device names): no control characters at all."""
    return _CONTROL.sub("", value)


def clean_text(value: str) -> str:
    """Shared text: keep tabs and line breaks, drop NUL and other control characters."""
    return _CONTROL_EXCEPT_WHITESPACE.sub("", value)


def clean_file_name(raw: str | None) -> str:
    """A safe display/download name from whatever the client sent.

    Only ever used as a label and in Content-Disposition, never as a path on
    disk (files are stored under UUIDs), but still: strip directories some
    clients include ("C:\\Users\\me\\a.txt"), control characters, and keep the
    extension when shortening.
    """
    name = PureWindowsPath(PurePosixPath(raw or "").name).name
    name = unicodedata.normalize("NFC", clean_line(name)).strip().strip(".")
    if not name:
        return "file"
    if len(name) > FILE_NAME_MAX:
        stem, dot, ext = name.rpartition(".")
        if dot and 0 < len(ext) <= 16:
            name = f"{stem[: FILE_NAME_MAX - len(ext) - 1]}.{ext}"
        else:
            name = name[:FILE_NAME_MAX]
    return name
