"""
Unit tests for foreground application and process detection (Phase 2).

Uses unittest.mock to mock PyWin32 and psutil calls so tests run
deterministically without depending on a live desktop state.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import psutil
import pywintypes

from monitor.process_monitor import format_app_display_name, get_process_info
from monitor.split_screen_detector import WindowRectInfo, analyze_split_screen
from monitor.window_monitor import get_foreground_window_info


def test_format_app_display_name_known_and_unknown() -> None:
    assert format_app_display_name("Code.exe") == "Visual Studio Code"
    assert format_app_display_name("chrome.exe") == "Google Chrome"
    assert format_app_display_name("my_custom-app.exe") == "My Custom App"
    assert format_app_display_name("") == "Unknown Application"


def test_get_process_info_success() -> None:
    mock_proc = MagicMock()
    mock_proc.name.return_value = "Code.exe"
    with patch("monitor.process_monitor.psutil.Process", return_value=mock_proc):
        info = get_process_info(1234)
    assert info.pid == 1234
    assert info.executable_name == "Code.exe"
    assert info.display_name == "Visual Studio Code"


def test_get_process_info_handles_exited_and_denied() -> None:
    with patch(
        "monitor.process_monitor.psutil.Process",
        side_effect=psutil.NoSuchProcess(pid=9999),
    ):
        exited = get_process_info(9999)
    assert exited.executable_name == "exited_process"
    assert exited.display_name == "Exited Application"

    with patch(
        "monitor.process_monitor.psutil.Process",
        side_effect=psutil.AccessDenied(pid=4),
    ):
        denied = get_process_info(4)
    assert denied.executable_name == "protected_process"
    assert denied.display_name == "System / Protected App"

    invalid = get_process_info(0)
    assert invalid.executable_name == "unknown"


def test_get_foreground_window_info_success_privacy_default() -> None:
    mock_proc = MagicMock()
    mock_proc.name.return_value = "chrome.exe"

    with (
        patch("monitor.window_monitor.win32gui.GetForegroundWindow", return_value=101),
        patch("monitor.window_monitor.win32gui.IsWindow", return_value=True),
        patch("monitor.window_monitor.win32gui.GetClassName", return_value="Chrome_WidgetWin_1"),
        patch(
            "monitor.window_monitor.win32process.GetWindowThreadProcessId",
            return_value=(1, 4321),
        ),
        patch("monitor.window_monitor.win32gui.GetWindowText", return_value="Secret Tab"),
        patch("monitor.process_monitor.psutil.Process", return_value=mock_proc),
    ):
        info = get_foreground_window_info(include_title=False)

    assert info is not None
    assert info.hwnd == 101
    assert info.pid == 4321
    assert info.app_name == "Google Chrome"
    assert info.executable_name == "chrome.exe"
    assert info.window_title is None
    assert info.is_shell_window is False


def test_get_foreground_window_info_with_empty_title() -> None:
    mock_proc = MagicMock()
    mock_proc.name.return_value = "notepad.exe"

    with (
        patch("monitor.window_monitor.win32gui.GetForegroundWindow", return_value=202),
        patch("monitor.window_monitor.win32gui.IsWindow", return_value=True),
        patch("monitor.window_monitor.win32gui.GetClassName", return_value="Notepad"),
        patch(
            "monitor.window_monitor.win32process.GetWindowThreadProcessId",
            return_value=(2, 5555),
        ),
        patch("monitor.window_monitor.win32gui.GetWindowText", return_value="   "),
        patch("monitor.process_monitor.psutil.Process", return_value=mock_proc),
    ):
        info = get_foreground_window_info(include_title=True)

    assert info is not None
    assert info.app_name == "Notepad"
    assert info.window_title is None


def test_get_foreground_window_info_shell_window() -> None:
    mock_proc = MagicMock()
    mock_proc.name.return_value = "explorer.exe"

    with (
        patch("monitor.window_monitor.win32gui.GetForegroundWindow", return_value=303),
        patch("monitor.window_monitor.win32gui.IsWindow", return_value=True),
        patch("monitor.window_monitor.win32gui.GetClassName", return_value="Shell_TrayWnd"),
        patch(
            "monitor.window_monitor.win32process.GetWindowThreadProcessId",
            return_value=(3, 888),
        ),
        patch("monitor.process_monitor.psutil.Process", return_value=mock_proc),
    ):
        info = get_foreground_window_info(include_title=False)

    assert info is not None
    assert info.app_name == "Windows Taskbar"
    assert info.executable_name == "explorer.exe"
    assert info.is_shell_window is True


def test_get_foreground_window_info_invalid_and_api_errors() -> None:
    with patch("monitor.window_monitor.win32gui.GetForegroundWindow", return_value=0):
        assert get_foreground_window_info() is None

    with (
        patch("monitor.window_monitor.win32gui.GetForegroundWindow", return_value=999),
        patch("monitor.window_monitor.win32gui.IsWindow", return_value=False),
    ):
        assert get_foreground_window_info() is None

    with patch(
        "monitor.window_monitor.win32gui.GetForegroundWindow",
        side_effect=pywintypes.error(1400, "GetForegroundWindow", "Invalid window handle"),
    ):
        assert get_foreground_window_info() is None


def test_split_screen_half_screen_left_right() -> None:
    windows = [
        WindowRectInfo(1, "Visual Studio Code", "code.exe", 0, 0, 960, 1040),
        WindowRectInfo(2, "Google Chrome", "chrome.exe", 960, 0, 1920, 1040),
    ]
    result = analyze_split_screen(windows, screen_width=1920, screen_height=1080)
    assert result.is_split_screen is True
    assert result.layout_type == "Half-Screen Split (Left/Right)"
    assert len(result.windows) == 2


def test_split_screen_ignores_overlapping_maximized_windows() -> None:
    windows = [
        WindowRectInfo(1, "Visual Studio Code", "code.exe", 0, 0, 1920, 1040),
        WindowRectInfo(2, "Google Chrome", "chrome.exe", 0, 0, 1920, 1040),
    ]
    result = analyze_split_screen(windows, screen_width=1920, screen_height=1080)
    assert result.is_split_screen is False
    assert result.layout_type == "Single / Overlapping"


def test_split_screen_ignores_tiny_windows_and_detects_tiled() -> None:
    windows = [
        WindowRectInfo(1, "Visual Studio Code", "code.exe", 0, 0, 960, 1040),
        WindowRectInfo(2, "Google Chrome", "chrome.exe", 960, 0, 1920, 520),
        WindowRectInfo(3, "Windows Terminal", "windowsterminal.exe", 960, 520, 1920, 1040),
        WindowRectInfo(4, "Tiny Popup", "helper.exe", 10, 10, 110, 110),
    ]
    result = analyze_split_screen(windows, screen_width=1920, screen_height=1080)
    assert result.is_split_screen is True
    assert result.layout_type == "Tiled Split (3 Windows)"
    assert len(result.windows) == 3

