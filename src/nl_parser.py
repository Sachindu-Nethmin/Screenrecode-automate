"""
nl_parser.py — Convert a plain text instruction file into structured
action dicts using Gemini LLM.

Example input file (workflows/my_task.txt):
    app: WSO2 Integrator
    app_path: $HOME/Applications/WSO2 Integrator.app

    Open the app and maximize it.
    Then click Create, type Project1 as the integration name,
    browse for a folder and hit Open to confirm.
    Finally click Create Integration.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

_client = None


def _get_client():
    global _client
    if _client is None:
        from google import genai
        from dotenv import load_dotenv
        load_dotenv()
        api_key = os.getenv("GEMINI_API_KEY")
        if not api_key:
            raise EnvironmentError("GEMINI_API_KEY not set in .env")
        _client = genai.Client(api_key=api_key)
    return _client


_SYSTEM_PROMPT = """\
You are a macOS UI automation planner. Given natural language instructions, convert them into a JSON array of action steps.

Each action must be one of these types:

1. **open_app** — Open and maximize a macOS application
   {"action": "open_app", "app_name": "App Name", "app_path": "/path/to/App.app"}

2. **click** — Click on a UI element identified by its visible text label
   {"action": "click", "target": "Button Label", "timeout": 10}

3. **type** — Type text into a field identified by its visible label/placeholder
   {"action": "type", "field_target": "Field Label", "value": "text to type", "timeout": 10}

4. **hotkey** — Press a keyboard shortcut
   {"action": "hotkey", "keys": ["command", "shift", "g"], "wait": 1}

5. **scroll** — Scroll at a UI element
   {"action": "scroll", "target": "Element Label", "clicks": -3}
   Use negative clicks for down, positive for up.

6. **shell** — Run a shell command
   {"action": "shell", "command": "the command", "wait": 2}

7. **wait** — Pause for a duration
   {"action": "shell", "command": "sleep N", "wait": N}

Rules:
- Return ONLY a valid JSON array. No markdown fences, no explanation, no extra text.
- For "click" and "type" actions, the "target" / "field_target" must be the exact visible text label the user would see on screen (button text, placeholder text, menu label).
- Interpret casual language: "hit", "tap", "press" (on a button) → click. "enter", "put", "fill in", "name it" → type. "launch", "start", "fire up", "open" → open_app.
- If the user mentions an app name but no path, use the app_name and set app_path to "$HOME/Applications/{app_name}.app".
- Break compound sentences into individual steps. "Click Create then type hello" → two actions.
- Preserve the order of operations as the user described them.
- If the user says "wait" or "pause", convert to a sleep shell command.
"""


def _extract_metadata(text: str) -> tuple[dict[str, str], str]:
    """
    Pull key: value metadata lines from the top of the text.
    Returns (metadata_dict, remaining_text).
    """
    meta = {}
    remaining_lines = []
    past_meta = False

    for line in text.splitlines():
        stripped = line.strip()
        if not past_meta and not stripped:
            continue  # skip leading blank lines
        if not past_meta and re.match(r'^[a-z_]+\s*:', stripped, re.IGNORECASE):
            key, _, val = stripped.partition(":")
            key = key.strip().lower()
            val = val.strip()
            if key and val:
                meta[key] = val
                continue
        past_meta = True
        remaining_lines.append(line)

    return meta, "\n".join(remaining_lines).strip()


def _make_open_and_maximize(app_name: str, app_path: str) -> list[dict]:
    """Generate open + activate + maximize actions for a macOS app."""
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


def parse_file(filepath: str | Path) -> list[dict[str, Any]]:
    """
    Parse a plain text instruction file into action dicts.

    The file can optionally start with metadata lines (app:, app_path:),
    followed by free-form natural language instructions.
    """
    filepath = Path(filepath)
    content = filepath.read_text()
    return parse_text(content)


def parse_text(content: str) -> list[dict[str, Any]]:
    """
    Parse a plain text string of instructions into action dicts.
    """
    meta, instructions = _extract_metadata(content)

    if not instructions.strip():
        print("[nl_parser] No instructions found in input.")
        return []

    client = _get_client()

    # Build context from metadata
    context_parts = []
    if meta.get("app"):
        context_parts.append(f"The target application is: {meta['app']}")
    if meta.get("app_path"):
        context_parts.append(f"The app path is: {meta['app_path']}")

    context = "\n".join(context_parts)
    user_prompt = f"{context}\n\nInstructions:\n{instructions}" if context else instructions

    print(f"[nl_parser] Sending instructions to Gemini...")

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=[
            {"role": "user", "parts": [{"text": _SYSTEM_PROMPT + "\n\n" + user_prompt}]},
        ],
    )

    raw = response.text.strip()

    # Strip markdown code fences if present
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1] if "\n" in raw else raw[3:]
        if raw.endswith("```"):
            raw = raw[:-3]
        raw = raw.strip()

    try:
        actions = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"[nl_parser] Failed to parse LLM response as JSON: {e}")
        print(f"[nl_parser] Raw response:\n{raw[:500]}")
        return []

    if not isinstance(actions, list):
        print(f"[nl_parser] Expected a JSON array, got {type(actions).__name__}")
        return []

    # Post-process: expand open_app into shell commands
    expanded = []
    for action in actions:
        if action.get("action") == "open_app":
            app_name = action.get("app_name", meta.get("app", ""))
            app_path = action.get("app_path", meta.get("app_path", ""))
            expanded.extend(_make_open_and_maximize(app_name, app_path))
        else:
            expanded.append(action)

    print(f"[nl_parser] Parsed {len(expanded)} actions from natural language")

    # Show parsed steps for user confirmation
    for i, a in enumerate(expanded, 1):
        if a["action"] == "click":
            print(f"  {i}. Click on \"{a.get('target')}\"")
        elif a["action"] == "type":
            print(f"  {i}. Type \"{a.get('value')}\" in \"{a.get('field_target')}\"")
        elif a["action"] == "hotkey":
            print(f"  {i}. Press {'+'.join(a.get('keys', []))}")
        elif a["action"] == "scroll":
            print(f"  {i}. Scroll at \"{a.get('target')}\"")
        elif a["action"] == "shell":
            print(f"  {i}. Run: {a.get('command', '')[:60]}")

    return expanded
