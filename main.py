#!/usr/bin/env python3
"""
main.py — Detect & execute all workflow steps, then generate a standalone
replay script that records the screen when run.

Usage:
  uv run python main.py
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from src import runner, generator
from workflows.wso2_workflow import WSO2_WORKFLOW

LOG_PATH = Path("logs/run_log.json")


def _clear_log() -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    LOG_PATH.write_text("[]")


def _step_name(i: int, action: dict) -> str:
    if action["action"] == "hotkey":
        target = action.get("keys", ["?"])[0]
    elif action["action"] == "shell":
        target = action.get("command", "shell_cmd").split("/")[-1].replace('"', '').strip()[:30]
    else:
        target = action.get("target", "?")
    return f"step_{i + 1:02d}_{action['action']}_{target.lower().replace(' ', '_')}"


def _close_wso2() -> None:
    """Close WSO2 Integrator gracefully."""
    print("\n── Closing WSO2 Integrator ──")
    try:
        subprocess.run(
            ['osascript', '-e', 'quit app "WSO2 Integrator"'],
            timeout=10,
        )
        print("[main] WSO2 Integrator closed.")
    except Exception as e:
        print(f"[WARNING] Could not close WSO2 Integrator: {e}", file=sys.stderr)


def run_workflow(workflow: list[dict]) -> list[dict]:
    """
    Execute all workflow steps via OCR detection + PyAutoGUI.
    No recording — recording happens in the generated replay script.
    """
    print("\n" + "=" * 60)
    print("  Executing workflow (detecting & acting)")
    print("=" * 60)

    _clear_log()

    for i, action in enumerate(workflow):
        step = _step_name(i, action)
        print(f"\n── Step {i + 1}/{len(workflow)}: {step} ──")

        try:
            runner.execute_single_action(action)
        except runner.ElementNotFoundError as e:
            print(f"[ERROR] {e}", file=sys.stderr)
            _close_wso2()
            sys.exit(1)
        except Exception as e:
            print(f"[ERROR] Unexpected error on step {i + 1}: {e}", file=sys.stderr)
            _close_wso2()
            sys.exit(1)

    with LOG_PATH.open() as f:
        run_log = json.load(f)

    print("\n  Workflow complete — all steps executed.")
    return run_log


def main() -> None:
    print("=" * 60)
    print("  Screenrecode-automate — WSO2 UI Automation")
    print("=" * 60)

    workflow = WSO2_WORKFLOW

    # Execute all steps (detect + act, no recording)
    run_log = run_workflow(workflow)

    # Generate standalone replay script with built-in recording
    try:
        script_path = generator.write(log=run_log)
        print(f"\n[main] Replay script: {script_path}")
        print(f"[main] Run it with:  uv run python {script_path}")
    except Exception as e:
        print(f"[WARNING] Could not generate script: {e}", file=sys.stderr)

    _close_wso2()

    print("\n" + "=" * 60)
    print("  Full run completed successfully.")
    print("=" * 60)


if __name__ == "__main__":
    main()
