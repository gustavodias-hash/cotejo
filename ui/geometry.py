"""Window size and position in logical pixels, including the native frame."""

from dataclasses import dataclass

from PySide6.QtCore import QMargins, QRect

from ui.theme import WINDOW_MINIMUM, WINDOW_SIZE


@dataclass(frozen=True)
class WindowGeometry:
    width: int
    height: int
    x: int
    y: int
    minimum_width: int
    minimum_height: int


def calculate_window_geometry(available: QRect, frame: QMargins | None = None):
    """Return the client size and the frame position centered in the work area.

    Keep 8% of each dimension free and discount the frame margins given by Qt.
    This is a pure function: it reads no monitor, DPI or global state.
    """
    if available.width() <= 0 or available.height() <= 0:
        raise ValueError("The work area must have positive dimensions.")
    frame = frame if frame is not None else QMargins()
    horizontal = frame.left() + frame.right()
    vertical = frame.top() + frame.bottom()
    if available.width() <= horizontal or available.height() <= vertical:
        raise ValueError("The work area does not fit the native frame.")
    width = max(1, min(WINDOW_SIZE[0], int(available.width() * 0.92) - horizontal))
    height = max(1, min(WINDOW_SIZE[1], int(available.height() * 0.92) - vertical))
    return WindowGeometry(
        width,
        height,
        available.x() + (available.width() - width - horizontal) // 2,
        available.y() + (available.height() - height - vertical) // 2,
        min(WINDOW_MINIMUM[0], width),
        min(WINDOW_MINIMUM[1], height),
    )
