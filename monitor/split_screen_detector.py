"""
Heuristic split-screen and multi-window layout detector for FocusTrack AI.

Uses Windows EnumWindows, IsWindowVisible, IsIconic, GetWindowRect, and
GetSystemMetrics to identify substantial, non-overlapping side-by-side or
tiled application windows.

Limitation: This is a geometric heuristic detector, not an official
Windows Snap Layout API. Overlapping or multi-monitor edge cases may
produce approximate classifications.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Optional

import pywintypes
import win32api
import win32con
import win32gui
import win32process

import config
from monitor.process_monitor import get_process_info
from monitor.window_monitor import SHELL_WINDOW_CLASSES

logger = logging.getLogger(__name__)

# System/utility window classes to ignore during enumeration
IGNORED_WINDOW_CLASSES: frozenset[str] = frozenset(
    {
        *SHELL_WINDOW_CLASSES.keys(),
        "Windows.UI.Core.CoreWindow",
        "ApplicationFrameWindow",
        "ForegroundStaging",
        "DummyDWMListenerWindow",
        "EdgeUiInputTopWndClass",
        "TaskListThumbnailWnd",
    }
)


@dataclass(frozen=True)
class WindowRectInfo:
    """Geometry and application metadata for a visible top-level window."""

    hwnd: int
    app_name: str
    executable_name: str
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return max(0, self.right - self.left)

    @property
    def height(self) -> int:
        return max(0, self.bottom - self.top)

    @property
    def area(self) -> int:
        return self.width * self.height


@dataclass(frozen=True)
class SplitScreenResult:
    """Result of heuristic split-screen layout analysis."""

    is_split_screen: bool
    layout_type: str  # e.g., "Single / Overlapping", "Half-Screen Split (Left/Right)", "Tiled (3+ Windows)"
    windows: list[WindowRectInfo] = field(default_factory=list)
    screen_width: int = 0
    screen_height: int = 0


def _intersection_area(a: WindowRectInfo, b: WindowRectInfo) -> int:
    """Calculate the overlapping pixel area between two window rectangles."""
    x_overlap = max(0, min(a.right, b.right) - max(a.left, b.left))
    y_overlap = max(0, min(a.bottom, b.bottom) - max(a.top, b.top))
    return x_overlap * y_overlap


def _overlap_ratio(a: WindowRectInfo, b: WindowRectInfo) -> float:
    """Return overlap area divided by the smaller window's area."""
    min_area = min(a.area, b.area)
    if min_area <= 0:
        return 1.0
    return _intersection_area(a, b) / min_area


def _is_substantial_window(
    win: WindowRectInfo, screen_width: int, screen_height: int
) -> bool:
    """Check whether a window is large enough to be part of a split layout."""
    if screen_width <= 0 or screen_height <= 0:
        return False
    screen_area = screen_width * screen_height
    width_ratio = win.width / screen_width
    height_ratio = win.height / screen_height
    area_ratio = win.area / screen_area
    return (
        width_ratio >= config.SPLIT_SCREEN_MIN_WIDTH_RATIO
        and height_ratio >= config.SPLIT_SCREEN_MIN_HEIGHT_RATIO
        and area_ratio >= config.SPLIT_SCREEN_MIN_AREA_RATIO
    )


def analyze_split_screen(
    windows: list[WindowRectInfo],
    screen_width: int,
    screen_height: int,
) -> SplitScreenResult:
    """
    Analyze a list of visible window rectangles for split-screen layouts.

    Pure geometric logic separated from Win32 APIs for deterministic testing.
    """
    substantial = [
        w for w in windows if _is_substantial_window(w, screen_width, screen_height)
    ]

    if len(substantial) < 2:
        return SplitScreenResult(
            is_split_screen=False,
            layout_type="Single / Standard",
            windows=substantial,
            screen_width=screen_width,
            screen_height=screen_height,
        )

    # Greedily select a set of mostly non-overlapping substantial windows
    # (ordered left-to-right so layout classification is consistent)
    ordered = sorted(substantial, key=lambda w: (w.left, w.top))
    non_overlapping: list[WindowRectInfo] = []
    for candidate in ordered:
        if all(
            _overlap_ratio(candidate, chosen) <= config.SPLIT_SCREEN_MAX_OVERLAP_RATIO
            for chosen in non_overlapping
        ):
            non_overlapping.append(candidate)

    if len(non_overlapping) < 2:
        return SplitScreenResult(
            is_split_screen=False,
            layout_type="Single / Overlapping",
            windows=substantial,
            screen_width=screen_width,
            screen_height=screen_height,
        )

    if len(non_overlapping) == 2:
        w1, w2 = non_overlapping[0], non_overlapping[1]
        r1 = w1.width / screen_width
        r2 = w2.width / screen_width
        is_half_split = (
            config.SPLIT_SCREEN_HALF_WIDTH_MIN_RATIO <= r1 <= config.SPLIT_SCREEN_HALF_WIDTH_MAX_RATIO
            and config.SPLIT_SCREEN_HALF_WIDTH_MIN_RATIO <= r2 <= config.SPLIT_SCREEN_HALF_WIDTH_MAX_RATIO
        )
        layout = (
            "Half-Screen Split (Left/Right)"
            if is_half_split
            else "Side-by-Side Split (2 Windows)"
        )
    else:
        layout = f"Tiled Split ({len(non_overlapping)} Windows)"

    return SplitScreenResult(
        is_split_screen=True,
        layout_type=layout,
        windows=non_overlapping,
        screen_width=screen_width,
        screen_height=screen_height,
    )


def get_primary_screen_size() -> tuple[int, int]:
    """Return (width, height) of the primary monitor using GetSystemMetrics."""
    try:
        width = int(win32api.GetSystemMetrics(win32con.SM_CXSCREEN))
        height = int(win32api.GetSystemMetrics(win32con.SM_CYSCREEN))
        return width, height
    except (pywintypes.error, OSError) as exc:
        logger.warning("GetSystemMetrics failed: %s", exc)
        return (0, 0)


def enumerate_visible_windows() -> list[WindowRectInfo]:
    """Enumerate visible, non-minimized top-level application windows."""
    collected: list[WindowRectInfo] = []

    def _enum_callback(hwnd: int, _: object) -> bool:
        try:
            if not win32gui.IsWindowVisible(hwnd):
                return True
            if win32gui.IsIconic(hwnd):
                return True

            class_name = win32gui.GetClassName(hwnd) or ""
            if class_name in IGNORED_WINDOW_CLASSES:
                return True

            # Skip windows with empty title (usually hidden helper/tool windows)
            title = (win32gui.GetWindowText(hwnd) or "").strip()
            if not title:
                return True

            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            if right <= left or bottom <= top:
                return True

            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            proc_info = get_process_info(pid)

            collected.append(
                WindowRectInfo(
                    hwnd=hwnd,
                    app_name=proc_info.display_name,
                    executable_name=proc_info.executable_name,
                    left=left,
                    top=top,
                    right=right,
                    bottom=bottom,
                )
            )
        except (pywintypes.error, OSError):
            pass
        return True

    try:
        win32gui.EnumWindows(_enum_callback, None)
    except (pywintypes.error, OSError) as exc:
        logger.warning("EnumWindows failed: %s", exc)
        return []

    return collected


def detect_split_screen() -> SplitScreenResult:
    """Detect whether the user's desktop currently shows a split-screen layout."""
    width, height = get_primary_screen_size()
    if width <= 0 or height <= 0:
        return SplitScreenResult(
            is_split_screen=False,
            layout_type="Unavailable",
            windows=[],
            screen_width=0,
            screen_height=0,
        )
    windows = enumerate_visible_windows()
    return analyze_split_screen(windows, width, height)
