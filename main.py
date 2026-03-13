#!/usr/bin/env python3
"""
main.py — Parse a workflow (natural language or structured markdown),
detect & execute all steps, then generate a standalone replay script
with screen recording.

Usage:
  uv run python main.py                                    # default workflow
  uv run python main.py workflows/custom.md                # structured markdown
  uv run python main.py workflows/my_task.txt              # natural language file
  uv run python main.py --prompt "open the app, click Create, ..."  # inline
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
from src.workflow_parser import parse
from src.nl_parser import parse_file as nl_parse_file, parse_text as nl_parse_text

DEFAULT_WORKFLOW = Path("workflows/wso2_workflow.md")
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


def _close_app(app_name: str) -> None:
    print(f"\n── Closing {app_name} ──")
    try:
        subprocess.run(
            ['osascript', '-e', f'quit app "{app_name}"'],
            timeout=10,
        )
        print(f"[main] {app_name} closed.")
    except Exception as e:
        print(f"[WARNING] Could not close {app_name}: {e}", file=sys.stderr)


def run_workflow(workflow: list[dict]) -> list[dict]:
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
            return []
        except Exception as e:
            print(f"[ERROR] Unexpected error on step {i + 1}: {e}", file=sys.stderr)
            return []

    with LOG_PATH.open() as f:
        run_log = json.load(f)

    print("\n  Workflow complete — all steps executed.")
    return run_log


def main() -> None:
    print("=" * 60)
    print("  Screenrecode-automate")
    print("=" * 60)

    # Determine input mode
    args = sys.argv[1:]

    if "--prompt" in args:
        # Inline natural language: --prompt "open the app and click Create"
        idx = args.index("--prompt")
        if idx + 1 >= len(args):
            print("[ERROR] --prompt requires a text argument.", file=sys.stderr)
            sys.exit(1)
        prompt_text = args[idx + 1]
        print(f"\n  Mode: inline prompt")
        print(f"  Prompt: {prompt_text[:80]}{'...' if len(prompt_text) > 80 else ''}")
        workflow = nl_parse_text(prompt_text)
    elif args:
        workflow_path = Path(args[0])
        if not workflow_path.exists():
            print(f"[ERROR] Workflow file not found: {workflow_path}", file=sys.stderr)
            sys.exit(1)

        print(f"\n  Workflow: {workflow_path}")

        # Use NL parser for .txt files, structured parser for .md files
        if workflow_path.suffix == ".txt":
            print("  Mode: natural language")
            workflow = nl_parse_file(workflow_path)
        else:
            print("  Mode: structured markdown")
            workflow = parse(workflow_path)
    else:
        # Default workflow
        if not DEFAULT_WORKFLOW.exists():
            print(f"[ERROR] Default workflow not found: {DEFAULT_WORKFLOW}", file=sys.stderr)
            sys.exit(1)
        print(f"\n  Workflow: {DEFAULT_WORKFLOW}")
        workflow = parse(DEFAULT_WORKFLOW)

    if not workflow:
        print("[ERROR] No actions parsed from workflow.", file=sys.stderr)
        sys.exit(1)

    # Execute all steps (detect + act, no recording)
    run_log = run_workflow(workflow)

    if not run_log:
        _close_app("WSO2 Integrator")
        sys.exit(1)

    # Generate standalone replay script with built-in recording
    try:
        script_path = generator.write(log=run_log)
        print(f"\n[main] Replay script: {script_path}")
        print(f"[main] Run it with:  uv run python {script_path}")
    except Exception as e:
        print(f"[WARNING] Could not generate script: {e}", file=sys.stderr)

    _close_app("WSO2 Integrator")

    print("\n" + "=" * 60)
    print("  Full run completed successfully.")
    print("=" * 60)


if __name__ == "__main__":
    main()
