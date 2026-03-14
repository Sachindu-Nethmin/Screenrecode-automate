"""
runner.py — Single-pass executor: screenshot → Gemini detect → PyAutoGUI action.
"""
from __future__ import annotations

import json
import subprocess
import time
from datetime import datetime
from pathlib import Path
from typing import Any

import pyautogui
from PIL import Image

from src import detector

pyautogui.FAILSAFE = True  # Move mouse to top-left corner to abort
pyautogui.PAUSE = 0.3        # 0.3s pause after every pyautogui call
pyautogui.MINIMUM_DURATION = 0.3   # minimum time for mouse moves

DEFAULT_TIMEOUT = 10.0   # seconds to wait for an element before raising
MAX_RETRIES = 3
RETRY_DELAY = 2.0

_log_path = Path(__file__).parent.parent / "logs" / "run_log.json"
_target_app: str = "WSO2 Integrator"


class ElementNotFoundError(Exception):
    pass


def set_log_path(path: str | Path) -> None:
    """Redirect action logs to a custom path."""
    global _log_path
    _log_path = Path(path)


def set_target_app(name: str) -> None:
    """Set the app name used by _activate_target_app()."""
    global _target_app
    _target_app = name


def _activate_target_app() -> None:
    """Bring the target app to front before taking screenshots."""
    try:
        subprocess.run(
            ['osascript', '-e', f'activate application "{_target_app}"'],
            timeout=5, capture_output=True,
        )
        time.sleep(0.3)
    except Exception:
        pass


def _screenshot() -> Image.Image:
    _activate_target_app()
    shot = pyautogui.screenshot()
    if shot is None or shot.width < 100:
        raise PermissionError(
            "pyautogui.screenshot() returned a blank image.\n"
            "Grant Screen Recording permission to Terminal in:\n"
            "  System Settings → Privacy & Security → Screen Recording"
        )
    return shot


def _find_element(target: str, timeout: float) -> tuple[int, int]:
    """
    Retry up to MAX_RETRIES times to find the target on screen.
    Returns logical-pixel (x, y) center.
    """
    retries = max(1, int(timeout / (RETRY_DELAY + 1)))
    retries = min(retries, MAX_RETRIES)

    for attempt in range(retries):
        shot = _screenshot()
        result = detector.find(shot, target)
        if result is not None:
            return result.center
        if attempt < retries - 1:
            print(f"[runner] Retry {attempt + 1}/{retries} for '{target}'...")
            time.sleep(RETRY_DELAY)

    raise ElementNotFoundError(f"Element not found after {retries} attempts: '{target}'")



def _log_action(entry: dict[str, Any]) -> None:
    _log_path.parent.mkdir(parents=True, exist_ok=True)
    if _log_path.exists():
        with _log_path.open() as f:
            log = json.load(f)
    else:
        log = []
    log.append(entry)
    with _log_path.open("w") as f:
        json.dump(log, f, indent=2)


def execute_single_action(action: dict[str, Any]) -> None:
    """
    Execute one action dict from the workflow.
    Supported action types: click, type, scroll, hotkey, shell
    """
    action_type = action["action"]
    target = action.get("target", "")
    timeout = action.get("timeout", DEFAULT_TIMEOUT)

    if action_type == "click":
        x, y = _find_element(target, timeout)
        pyautogui.click(x, y, duration=0.4)
        time.sleep(1.0)
        entry = {
            "action": "click",
            "target": target,
            "x": x,
            "y": y,
            "timestamp": datetime.now().isoformat(),
        }
        _log_action(entry)
        print(f"[runner] Clicked '{target}' at ({x}, {y})")

    elif action_type == "type":
        field_target = action.get("field_target", target)
        value = action.get("value", "")
        try:
            x, y = _find_element(field_target, timeout)
            pyautogui.click(x, y, duration=0.4)
            time.sleep(0.3)
        except ElementNotFoundError:
            print(f"[runner] '{field_target}' not found on screen — typing into focused field")
            x, y = pyautogui.position()
        pyautogui.hotkey("command", "a")
        # Use clipboard paste for full character support (spaces, /, etc.)
        import subprocess as _sp
        _sp.run(["pbcopy"], input=value.encode(), check=True)
        pyautogui.hotkey("command", "v")
        time.sleep(1.0)
        entry = {
            "action": "type",
            "target": field_target,
            "value": value,
            "x": x,
            "y": y,
            "timestamp": datetime.now().isoformat(),
        }
        _log_action(entry)
        print(f"[runner] Typed '{value}' into '{field_target}'")

    elif action_type == "scroll":
        x, y = _find_element(target, timeout)
        clicks = action.get("clicks", -3)
        pyautogui.scroll(clicks, x=x, y=y)
        time.sleep(1.0)
        entry = {
            "action": "scroll",
            "target": target,
            "clicks": clicks,
            "x": x,
            "y": y,
            "timestamp": datetime.now().isoformat(),
        }
        _log_action(entry)
        print(f"[runner] Scrolled at '{target}' ({x}, {y}) by {clicks}")

    elif action_type == "shell":
        command = action.get("command", "")
        wait = action.get("wait", 0)
        subprocess.run(command, shell=True, check=True)
        if wait:
            time.sleep(wait)
        else:
            time.sleep(1.0)
        entry = {
            "action": "shell",
            "command": command,
            "wait": wait,
            "timestamp": datetime.now().isoformat(),
        }
        _log_action(entry)
        print(f"[runner] Shell: {command}")

    elif action_type == "hotkey":
        keys = action.get("keys", [])
        wait = action.get("wait", 1.0)
        pyautogui.hotkey(*keys)
        time.sleep(wait)
        entry = {
            "action": "hotkey",
            "keys": keys,
            "wait": wait,
            "timestamp": datetime.now().isoformat(),
        }
        _log_action(entry)
        print(f"[runner] Hotkey {'+'.join(keys)}")

    else:
        raise ValueError(f"Unknown action type: '{action_type}'")


def replay_action(entry: dict[str, Any]) -> None:
    """
    Replay a single logged action using stored coordinates (no detection).
    Used to replay actions from the run log during recording.
    """
    action_type = entry.get("action", "")
    x = entry.get("x")
    y = entry.get("y")

    if action_type == "click":
        target = entry.get("target", "")
        pyautogui.click(x, y, duration=0.4)
        time.sleep(1.0)
        print(f"[replay] Clicked '{target}' at ({x}, {y})")

    elif action_type == "type":
        target = entry.get("target", "")
        value = entry.get("value", "")
        pyautogui.click(x, y, duration=0.4)
        time.sleep(0.3)
        pyautogui.hotkey("command", "a")
        # Use clipboard paste for full character support (matches execute_single_action)
        subprocess.run(["pbcopy"], input=value.encode(), check=True)
        pyautogui.hotkey("command", "v")
        time.sleep(1.0)
        print(f"[replay] Typed '{value}' into '{target}' at ({x}, {y})")

    elif action_type == "scroll":
        target = entry.get("target", "")
        clicks = entry.get("clicks", -3)
        pyautogui.scroll(clicks, x=x, y=y)
        time.sleep(1.0)
        print(f"[replay] Scrolled at '{target}' ({x}, {y}) by {clicks}")

    elif action_type == "shell":
        command = entry.get("command", "")
        wait = entry.get("wait", 0)
        subprocess.run(command, shell=True, check=True)
        if wait:
            time.sleep(wait)
        else:
            time.sleep(1.0)
        print(f"[replay] Shell: {command}")

    elif action_type == "hotkey":
        keys = entry.get("keys", [])
        pyautogui.hotkey(*keys)
        time.sleep(1.0)
        print(f"[replay] Hotkey {'+'.join(keys)}")

    else:
        raise ValueError(f"Unknown action type for replay: '{action_type}'")
