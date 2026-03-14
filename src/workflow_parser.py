"""
workflow_parser.py — Parse a natural-language markdown workflow into action dicts.

Supported step patterns:
  - Open the app ...             → shell (open app) + shell (activate & maximize)
  - Click on "Target"            → click
  - Type "value" in "field"      → type
  - Press Command+Shift+G        → hotkey
  - Scroll down on "Target"      → scroll
  - Run `command here`           → shell
"""
from __future__ import annotations

import re
from pathlib import Path


def _parse_metadata(lines: list[str]) -> dict[str, str]:
    """Extract key: value metadata from the header."""
    meta = {}
    for line in lines:
        line = line.strip()
        if ":" in line and not line.startswith("#") and not line.startswith("-"):
            key, _, val = line.partition(":")
            key = key.strip().lower()
            val = val.strip()
            if key and val:
                meta[key] = val
    return meta


def _make_open_and_maximize(app_name: str, app_path: str) -> list[dict]:
    """Generate the open + activate + maximize actions for a macOS app."""
    return [
        {
            "action": "shell",
            "command": f'open "{app_path}"',
            "wait": 8,
        },
        {
            "action": "shell",
            "command": (
                f"osascript"
                f" -e 'tell application \"{app_name}\" to activate'"
                f" -e 'delay 1'"
                f" -e 'tell application \"Finder\" to set _b to bounds of window of desktop'"
                f" -e 'tell application \"System Events\" to tell process \"{app_name}\"'"
                f" -e '  set position of window 1 to {{0, 25}}'"
                f" -e '  set size of window 1 to {{item 3 of _b, (item 4 of _b) - 25}}'"
                f" -e 'end tell'"
            ),
            "wait": 2,
        },
    ]


def _parse_step(step_text: str, meta: dict[str, str]) -> list[dict]:
    """Parse a single step line into one or more action dicts."""
    text = step_text.strip()

    # --- Open the app ---
    if re.match(r"(?i)open\s+the\s+app", text):
        app_name = meta.get("app", "")
        app_path = meta.get("app_path", "")
        return _make_open_and_maximize(app_name, app_path)

    # --- Click on "Target" ---
    m = re.match(r'(?i)click\s+(?:on\s+)?["\u201c](.+?)["\u201d]\s*(?:button)?', text)
    if m:
        target = m.group(1).strip()
        return [{"action": "click", "target": target, "timeout": 10}]

    # --- Type "value" in "field" ---
    m = re.match(r'(?i)type\s+["\u201c](.+?)["\u201d]\s+in\s+(?:the\s+)?["\u201c](.+?)["\u201d]', text)
    if m:
        value = m.group(1)
        field = m.group(2)
        return [{"action": "type", "field_target": field, "value": value, "timeout": 10}]

    # --- Press Key+Key ---
    m = re.match(r'(?i)press\s+(.+)', text)
    if m:
        raw_keys = m.group(1).strip()
        keys = [k.strip().lower() for k in re.split(r'[+\s]+', raw_keys)]
        return [{"action": "hotkey", "keys": keys, "wait": 1}]

    # --- Scroll down/up on "Target" ---
    m = re.match(r'(?i)scroll\s+(up|down)\s+(?:on|at)\s+["\u201c](.+?)["\u201d]', text)
    if m:
        direction = m.group(1).lower()
        target = m.group(2)
        clicks = -3 if direction == "down" else 3
        return [{"action": "scroll", "target": target, "clicks": clicks}]

    # --- Run `command` ---
    m = re.match(r'(?i)run\s+`(.+?)`', text)
    if m:
        command = m.group(1)
        return [{"action": "shell", "command": command, "wait": 2}]

    # --- Wait N seconds ---
    m = re.match(r'(?i)wait\s+(\d+)\s*(?:s|seconds?)?', text)
    if m:
        secs = int(m.group(1))
        return [{"action": "shell", "command": f"sleep {secs}", "wait": secs}]

    print(f"[parser] WARNING: Could not parse step: '{text}'")
    return []


def _parse_actions(filepath: str | Path) -> tuple[list[dict], dict[str, str]]:
    """Parse a markdown workflow file into (actions, metadata)."""
    filepath = Path(filepath)
    content = filepath.read_text()
    lines = content.splitlines()

    # Extract metadata from lines before ## Steps
    meta_lines = []
    step_lines = []
    in_steps = False

    for line in lines:
        if re.match(r'^##\s+Steps', line, re.IGNORECASE):
            in_steps = True
            continue
        if in_steps:
            step_lines.append(line)
        else:
            meta_lines.append(line)

    meta = _parse_metadata(meta_lines)

    # Parse numbered steps
    actions = []
    for line in step_lines:
        # Match lines like "1. Do something" or "- Do something"
        m = re.match(r'^\s*(?:\d+[.)]\s*|-\s*)(.*)', line)
        if m:
            step_text = m.group(1).strip()
            if step_text:
                parsed = _parse_step(step_text, meta)
                actions.extend(parsed)

    print(f"[parser] Loaded {len(actions)} actions from {filepath.name}")
    return actions, meta


def parse(filepath: str | Path) -> list[dict]:
    """
    Parse a markdown workflow file into a list of action dicts.

    Returns the same format as WSO2_WORKFLOW in wso2_workflow.py.
    """
    actions, _ = _parse_actions(filepath)
    return actions


def parse_with_meta(filepath: str | Path) -> tuple[list[dict], dict[str, str]]:
    """
    Parse a markdown workflow file into a list of action dicts and metadata.

    Returns (actions, metadata_dict) where metadata has 'app' and 'app_path' keys.
    """
    return _parse_actions(filepath)
