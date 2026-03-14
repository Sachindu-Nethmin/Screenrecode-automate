#!/usr/bin/env python3
"""
main.py — Two-phase workflow: test first (detect + execute, log coordinates),
then record (replay stored coordinates while recording GIF).

Usage:
  uv run python main.py                                    # default workflow (both phases)
  uv run python main.py workflows/custom.md                # structured markdown
  uv run python main.py workflows/my_task.txt              # natural language file
  uv run python main.py --prompt "open the app, click Create, ..."  # inline

  uv run python main.py workflows/wso2_workflow.txt --test-only    # phase 1 only
  uv run python main.py workflows/wso2_workflow.txt --record-only  # phase 2 only (reuse log)
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from src import runner, recorder
from src.workflow_parser import parse, parse_with_meta
from src.nl_parser import (
    parse_file_with_meta as nl_parse_file_with_meta,
    parse_text_with_meta as nl_parse_text_with_meta,
)

DEFAULT_WORKFLOW = Path("workflows/wso2_workflow.md")
TEST_LOG_PATH = Path("output/test/run_log.json")

WORKSPACE_PATH = Path.home() / "wso2mi" / "workspace"
TEST_BRANCH = "test"
RECORD_BRANCH = "guide"


def _clear_log(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text("[]")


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
    subprocess.run(['osascript', '-e', f'quit app "{app_name}"'],
                   timeout=5, capture_output=True)
    time.sleep(2)
    subprocess.run(['killall', app_name], capture_output=True)
    for _ in range(10):
        r = subprocess.run(['pgrep', '-x', app_name], capture_output=True)
        if r.returncode != 0:
            print(f"[main] {app_name} closed.")
            return
        time.sleep(1)
    print(f"[WARNING] {app_name} may still be running", file=sys.stderr)


def _checkout_branch(branch: str) -> None:
    print(f"\n── Switching workspace to branch: {branch} ──")
    subprocess.run(['git', 'checkout', branch], cwd=WORKSPACE_PATH, check=True)
    subprocess.run(['git', 'clean', '-fd'], cwd=WORKSPACE_PATH, check=True)
    print(f"[main] Workspace now on branch '{branch}'")


def run_test(workflow: list[dict]) -> bool:
    """Phase 1: Execute all workflow steps with OCR detection, log coordinates. No recording."""
    print("\n" + "=" * 60)
    print("  Phase 1: TEST (detect + execute, no recording)")
    print("=" * 60)

    _clear_log(TEST_LOG_PATH)

    success = True
    for i, action in enumerate(workflow):
        step = _step_name(i, action)
        print(f"\n── Step {i + 1}/{len(workflow)}: {step} ──")

        try:
            runner.execute_single_action(action)
        except runner.ElementNotFoundError as e:
            print(f"[ERROR] {e}", file=sys.stderr)
            success = False
            break
        except Exception as e:
            print(f"[ERROR] Unexpected error on step {i + 1}: {e}", file=sys.stderr)
            success = False
            break

    if success:
        print(f"\n  Phase 1 complete — log saved to {TEST_LOG_PATH}")
    else:
        print(f"\n  Phase 1 failed — partial log at {TEST_LOG_PATH}")

    return success


def run_recording(log_path: Path) -> Path:
    """Phase 2: Start recording, replay all entries from log, stop recording → GIF."""
    print("\n" + "=" * 60)
    print("  Phase 2: RECORD (replay stored coordinates)")
    print("=" * 60)

    if not log_path.exists():
        print(f"[ERROR] Log file not found: {log_path}", file=sys.stderr)
        sys.exit(1)

    with log_path.open() as f:
        entries = json.load(f)

    if not entries:
        print("[ERROR] Log file is empty — nothing to replay.", file=sys.stderr)
        sys.exit(1)

    # Start screen recording
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    gif_name = f"workflow_{ts}"
    recorder.start(gif_name)
    time.sleep(1)  # let FFmpeg fully start

    for i, entry in enumerate(entries):
        print(f"\n── Replay {i + 1}/{len(entries)} ──")
        try:
            runner.replay_action(entry)
        except Exception as e:
            print(f"[ERROR] Replay failed on entry {i + 1}: {e}", file=sys.stderr)
            break

    # Stop recording
    time.sleep(0.5)  # brief pause so the last action is captured
    gif_path = recorder.stop()

    print(f"\n  Phase 2 complete — GIF saved to {gif_path}")
    return gif_path


def main() -> None:
    print("=" * 60)
    print("  Screenrecode-automate")
    print("=" * 60)

    # Determine input mode and flags
    args = sys.argv[1:]
    test_only = "--test-only" in args
    record_only = "--record-only" in args
    args = [a for a in args if a not in ("--test-only", "--record-only")]

    # Parse workflow and metadata
    if "--prompt" in args:
        idx = args.index("--prompt")
        if idx + 1 >= len(args):
            print("[ERROR] --prompt requires a text argument.", file=sys.stderr)
            sys.exit(1)
        prompt_text = args[idx + 1]
        print(f"\n  Mode: inline prompt")
        print(f"  Prompt: {prompt_text[:80]}{'...' if len(prompt_text) > 80 else ''}")
        workflow, meta = nl_parse_text_with_meta(prompt_text)
    elif args:
        workflow_path = Path(args[0])
        if not workflow_path.exists():
            print(f"[ERROR] Workflow file not found: {workflow_path}", file=sys.stderr)
            sys.exit(1)

        print(f"\n  Workflow: {workflow_path}")

        if workflow_path.suffix == ".txt":
            print("  Mode: natural language")
            workflow, meta = nl_parse_file_with_meta(workflow_path)
        else:
            print("  Mode: structured markdown")
            workflow, meta = parse_with_meta(workflow_path)
    else:
        if not DEFAULT_WORKFLOW.exists():
            print(f"[ERROR] Default workflow not found: {DEFAULT_WORKFLOW}", file=sys.stderr)
            sys.exit(1)
        print(f"\n  Workflow: {DEFAULT_WORKFLOW}")
        workflow, meta = parse_with_meta(DEFAULT_WORKFLOW)

    # Configure runner
    app_name = meta.get("app", "")
    if app_name:
        runner.set_target_app(app_name)
    runner.set_log_path(TEST_LOG_PATH)

    if record_only:
        # Phase 2 only — skip parsing validation, just replay existing log
        if not TEST_LOG_PATH.exists():
            print(f"[ERROR] No test log found at {TEST_LOG_PATH}. Run without --record-only first.", file=sys.stderr)
            sys.exit(1)
        _checkout_branch(RECORD_BRANCH)
        time.sleep(3)
        gif_path = run_recording(TEST_LOG_PATH)
        _close_app(app_name or "WSO2 Integrator")
    else:
        if not workflow:
            print("[ERROR] No actions parsed from workflow.", file=sys.stderr)
            sys.exit(1)

        # Phase 1: Test
        _checkout_branch(TEST_BRANCH)
        success = run_test(workflow)
        _close_app(app_name or "WSO2 Integrator")

        if not success:
            sys.exit(1)

        if not test_only:
            # Phase 2: Record
            _checkout_branch(RECORD_BRANCH)
            time.sleep(3)
            gif_path = run_recording(TEST_LOG_PATH)
            _close_app(app_name or "WSO2 Integrator")

    print("\n" + "=" * 60)
    print("  Done!")
    print("=" * 60)


if __name__ == "__main__":
    main()
