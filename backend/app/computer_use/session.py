from __future__ import annotations

import base64
import io
import platform
import threading
import time
from typing import Any


class ComputerUseError(RuntimeError):
    pass


class ComputerUseSession:
    """Single-owner Windows desktop session with UIA-first inspection and bounded input."""

    ALLOWED_KEYS = {
        "ENTER": "enter", "TAB": "tab", "ESC": "esc", "BACKSPACE": "backspace",
        "DELETE": "delete", "SPACE": "space", "UP": "up", "DOWN": "down",
        "LEFT": "left", "RIGHT": "right", "HOME": "home", "END": "end",
        "PAGEUP": "pageup", "PAGEDOWN": "pagedown", "CTRL+A": ("ctrl", "a"),
        "CTRL+C": ("ctrl", "c"), "CTRL+V": ("ctrl", "v"), "CTRL+S": ("ctrl", "s"),
        "CTRL+Z": ("ctrl", "z"), "ALT+TAB": ("alt", "tab"),
    }

    def __init__(self):
        self._lock = threading.RLock()
        self._state = "stopped"
        self._reason = "Computer use has not been started."
        self._last_pointer = {"x": 0, "y": 0}
        self._last_action = None
        self._listeners = []

    def _require_windows(self):
        if platform.system() != "Windows":
            raise ComputerUseError("Windows computer use is available only in the Windows desktop app.")

    def start(self):
        self._require_windows()
        with self._lock:
            if self._state == "running":
                return self.get_state()
            self._state = "running"
            self._reason = "AI desktop control is active."
        try:
            self._start_manual_input_detection()
        except ComputerUseError:
            with self._lock:
                self._state = "stopped"
                self._reason = "Manual input detection is unavailable; desktop control was not started."
            raise
        return self.get_state()

    def _start_manual_input_detection(self):
        try:
            from pynput import keyboard, mouse
            self._dispatching = False
            self._suppress_input_until = 0.0
            def manual_input(*_args):
                if not getattr(self, "_dispatching", False) and time.monotonic() >= getattr(self, "_suppress_input_until", 0.0):
                    try:
                        active_title = (self._active_window().window_text() or "").casefold()
                        if "ggd nexus" in active_title:
                            return
                    except Exception:
                        pass
                    with self._lock:
                        if self._state == "running":
                            self._state = "takeover"
                            self._reason = "Manual keyboard or mouse input detected. AI control is paused."
            self._listeners = [
                mouse.Listener(on_move=manual_input, on_click=manual_input, on_scroll=manual_input),
                keyboard.Listener(on_press=manual_input),
            ]
            for listener in self._listeners:
                listener.daemon = True
                listener.start()
        except Exception as exc:
            self._listeners = []
            raise ComputerUseError("Manual input detection could not be started. Desktop control remains disabled.") from exc

    def _stop_listeners(self):
        for listener in self._listeners:
            try:
                listener.stop()
            except Exception:
                pass
        self._listeners = []

    def pause(self):
        with self._lock:
            if self._state == "stopped":
                return self.get_state()
            self._state = "paused"
            self._reason = "AI desktop control is paused."
        return self.get_state()

    def resume(self):
        self._require_windows()
        with self._lock:
            if self._state not in {"paused", "takeover"}:
                raise ComputerUseError("Only a paused or user-takeover session can be resumed.")
            self._state = "running"
            self._reason = "AI desktop control resumed by the user."
        return self.get_state()

    def take_over(self):
        with self._lock:
            self._state = "takeover"
            self._reason = "The user has taken control of the desktop."
        return self.get_state()

    def stop(self):
        with self._lock:
            self._state = "stopped"
            self._reason = "Computer use session stopped."
        self._stop_listeners()
        return self.get_state()

    def get_state(self):
        with self._lock:
            return {"status": self._state, "reason": self._reason,
                    "pointer": dict(self._last_pointer), "last_action": self._last_action}

    def _active_window(self):
        import win32gui
        from pywinauto import Desktop
        handle = win32gui.GetForegroundWindow()
        if not handle:
            raise ComputerUseError("No active Windows application is available.")
        window = Desktop(backend="uia").window(handle=handle)
        if not window.exists(timeout=0.5) or not window.is_visible():
            raise ComputerUseError("No visible active desktop window is available.")
        return window

    def inspect(self):
        self._require_windows()
        from mss import mss
        import pyautogui
        window = self._active_window()
        rect = window.rectangle()
        elements = []
        try:
            for item in window.descendants()[:60]:
                try:
                    item_rect = item.rectangle()
                    elements.append({
                        "name": (item.window_text() or "")[:160],
                        "control_type": (item.element_info.control_type or "")[:60],
                        "enabled": bool(item.is_enabled()),
                        "bounds": {"left": item_rect.left, "top": item_rect.top,
                                   "right": item_rect.right, "bottom": item_rect.bottom},
                    })
                except Exception:
                    continue
        except Exception:
            elements = []
        with mss() as capture:
            monitor = capture.monitors[1]
            frame = capture.grab(monitor)
            from PIL import Image
            image = Image.frombytes("RGB", frame.size, frame.rgb)
            image.thumbnail((1440, 900))
            buffer = io.BytesIO()
            image.save(buffer, format="JPEG", quality=68, optimize=True)
            screen = {"width": monitor["width"], "height": monitor["height"],
                      "mime_type": "image/jpeg", "image_base64": base64.b64encode(buffer.getvalue()).decode("ascii")}
        pointer = pyautogui.position()
        self._last_pointer = {"x": int(pointer.x), "y": int(pointer.y)}
        return {
            "active_window": {"title": (window.window_text() or "")[:200],
                              "bounds": {"left": rect.left, "top": rect.top,
                                         "right": rect.right, "bottom": rect.bottom}},
            "elements": elements, "screen": screen, "pointer": self._last_pointer,
            "perception": "Windows UI Automation + local screen capture",
        }

    def execute(self, action: dict[str, Any]):
        self._require_windows()
        if not isinstance(action, dict) or not isinstance(action.get("type"), str):
            raise ComputerUseError("A typed desktop action is required.")
        action_type = action["type"]
        allowed_keys = {
            "click_element": {"type", "name"},
            "click_coordinate": {"type", "x", "y"},
            "type_text": {"type", "text"},
            "key_press": {"type", "key"},
            "scroll": {"type", "amount"},
            "focus_window": {"type", "title"},
            "wait": {"type", "seconds"},
        }
        if action_type not in allowed_keys or set(action) != allowed_keys[action_type]:
            raise ComputerUseError("This desktop action or its arguments are not allowed.")
        with self._lock:
            if self._state != "running":
                raise ComputerUseError("AI desktop input is suspended. Resume the session before continuing.")
        import pyautogui
        window = self._active_window()
        rect = window.rectangle()
        result = {"type": action_type, "verified": False}
        try:
            self._dispatching = True
            if action_type == "click_element":
                name = action["name"]
                if not isinstance(name, str) or not name.strip() or len(name) > 160:
                    raise ComputerUseError("Enter an exact accessible control name.")
                matches = [item for item in window.descendants(title=name) if item.is_visible() and item.is_enabled()]
                if len(matches) != 1:
                    raise ComputerUseError("The accessible control was not found uniquely in the active window.")
                matches[0].click_input()
                result["verified"] = True
                result["target"] = name
            elif action_type == "click_coordinate":
                x, y = action["x"], action["y"]
                if isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, int) or not isinstance(y, int):
                    raise ComputerUseError("Screen coordinates must be integers.")
                if not (rect.left <= x < rect.right and rect.top <= y < rect.bottom):
                    raise ComputerUseError("The click must remain inside the active window.")
                pyautogui.click(x, y)
                result["verified"] = True
                self._last_pointer = {"x": x, "y": y}
            elif action_type == "type_text":
                value = action["text"]
                if not isinstance(value, str) or len(value) > 2000 or any(ord(ch) < 32 and ch not in "\n\t\r" for ch in value):
                    raise ComputerUseError("Text must be plain text under 2,000 characters.")
                from pywinauto.keyboard import send_keys
                send_keys(value, with_spaces=True, pause=0.005)
                result["verified"] = True
            elif action_type == "key_press":
                key = action["key"]
                if key not in self.ALLOWED_KEYS:
                    raise ComputerUseError("That key or key combination is not allowed.")
                mapped = self.ALLOWED_KEYS[key]
                if isinstance(mapped, tuple):
                    pyautogui.hotkey(*mapped)
                else:
                    pyautogui.press(mapped)
                result["verified"] = True
            elif action_type == "scroll":
                amount = action["amount"]
                if isinstance(amount, bool) or not isinstance(amount, int) or not -5 <= amount <= 5:
                    raise ComputerUseError("Scroll amount must be between -5 and 5.")
                pyautogui.scroll(amount)
                result["verified"] = True
            elif action_type == "focus_window":
                title = action["title"]
                if not isinstance(title, str) or not title.strip() or len(title) > 160:
                    raise ComputerUseError("Enter a window title to focus.")
                from pywinauto import Desktop
                matches = [item for item in Desktop(backend="uia").windows()
                           if item.is_visible() and title.casefold() in (item.window_text() or "").casefold()]
                if len(matches) != 1:
                    raise ComputerUseError("The requested window was not found uniquely.")
                matches[0].set_focus()
                result["verified"] = True
                result["target"] = matches[0].window_text()[:200]
            elif action_type == "wait":
                seconds = action["seconds"]
                if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not 0 <= seconds <= 5:
                    raise ComputerUseError("Wait duration must be between 0 and 5 seconds.")
                time.sleep(seconds)
                result["verified"] = True
        finally:
            self._dispatching = False
            self._suppress_input_until = time.monotonic() + 0.3
        self._last_action = result
        return {**result, "state": self.get_state()}
