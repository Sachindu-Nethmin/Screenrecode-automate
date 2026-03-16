#!/usr/bin/env python3
"""
record_doc.py — Record GIF screencasts for each step in a documentation markdown file.

Usage:
  uv run python record_doc.py path/to/doc.md
  uv run python record_doc.py path/to/doc.md output/my_dir

For each <img src="...gif"> reference in the markdown, the tool:
  1. Parses the preceding text as UI instructions
  2. Phase 1: Executes those instructions via OCR detection and logs coordinates
  3. Phase 2: Replays the logged actions while recording → saves GIF with the
     exact filename referenced in the markdown

Output structure:
  output/
    test/
      <gif-stem>_log.json
      ...
    recordings/
      <doc-slug>/
        <gif-filename>.gif
        ...
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()

from src import runner, recorder
from src.doc_parser import parse_doc
from src.nl_parser import parse_text_with_meta


OUTPUT_BASE = Path("output")
TEST_LOG_DIR = OUTPUT_BASE / "test"
RECORDINGS_BASE = OUTPUT_BASE / "recordings"


def _clear_log(log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    log_path.write_text("[]")


def _run_step(
    step_index: int,
    instructions: str,
    gif_filename: str,
    gif_output_dir: Path,
    app_name: str,
) -> Path | None:
    """
    Execute one doc step (two-phase: detect → record).

    Returns the Path of the saved GIF, or None if the step was skipped.
    """
    gif_stem = Path(gif_filename).stem
    log_path = TEST_LOG_DIR / f"{gif_stem}_log.json"

    print(f"\n{'=' * 60}")
    print(f"  Step {step_index}: {gif_filename}")
    print(f"{'=' * 60}")

    # Prepend app context so nl_parser can pick up the target app
    prefixed = f"app: {app_name}\n\n{instructions}" if app_name else instructions

    print(f"\n[doc] Instructions:\n{instructions[:300]}{'...' if len(instructions) > 300 else ''}\n")

    actions, _ = parse_text_with_meta(prefixed)
    if not actions:
        print(f"[doc] No actions parsed for {gif_filename} — skipping")
        return None

    # ── Phase 1: Detect + Execute ──────────────────────────────────────────
    print(f"\n  Phase 1: Execute ({len(actions)} actions)")
    _clear_log(log_path)
    runner.set_log_path(log_path)

    for i, action in enumerate(actions):
        print(f"\n── Action {i + 1}/{len(actions)}: {action['action']} ──")
        try:
            runner.execute_single_action(action)
        except runner.ElementNotFoundError as e:
            print(f"[WARNING] Element not found — skipping step: {e}", file=sys.stderr)
            return None
        except Exception as e:
            print(f"[WARNING] Unexpected error on action {i + 1}: {e}", file=sys.stderr)
            return None

    # ── Phase 2: Record + Replay ───────────────────────────────────────────
    print(f"\n  Phase 2: Record → {gif_output_dir / gif_filename}")

    with log_path.open() as f:
        entries = json.load(f)

    if not entries:
        print(f"[WARNING] Log is empty for {gif_filename} — skipping recording")
        return None

    recorder.start(gif_stem, output_dir=gif_output_dir)
    time.sleep(1)  # let FFmpeg initialise

    for i, entry in enumerate(entries):
        print(f"\n── Replay {i + 1}/{len(entries)} ──")
        try:
            runner.replay_action(entry)
        except Exception as e:
            print(f"[WARNING] Replay failed on entry {i + 1}: {e}", file=sys.stderr)
            break

    time.sleep(0.5)  # capture last action
    gif_path = recorder.stop()

    # The recorder names the file <gif_stem>.gif — rename to match the doc exactly
    expected = gif_output_dir / gif_filename
    if gif_path != expected and gif_path.exists():
        gif_path.rename(expected)
        gif_path = expected

    print(f"[doc] GIF saved → {gif_path}")
    return gif_path


def main() -> None:
    args = sys.argv[1:]
    if not args:
        print("Usage: uv run python record_doc.py path/to/doc.md [output_dir]", file=sys.stderr)
        sys.exit(1)

    doc_path = Path(args[0])
    if not doc_path.exists():
        print(f"[ERROR] File not found: {doc_path}", file=sys.stderr)
        sys.exit(1)

    # Optional custom output base
    if len(args) >= 2:
        gif_output_dir = Path(args[1])
    else:
        title, folder_slug, steps, meta = parse_doc(doc_path)
        gif_output_dir = RECORDINGS_BASE / folder_slug

    title, folder_slug, steps, meta = parse_doc(doc_path)

    if len(args) < 2:
        gif_output_dir = RECORDINGS_BASE / folder_slug

    print("=" * 60)
    print(f"  Doc: {doc_path.name}")
    print(f"  Title: {title}")
    print(f"  Steps: {len(steps)}")
    print(f"  Output: {gif_output_dir}")
    print("=" * 60)

    if not steps:
        print("[ERROR] No GIF references found in the document.", file=sys.stderr)
        sys.exit(1)

    app_name = meta.get("app", "")
    if app_name:
        runner.set_target_app(app_name)

    gif_output_dir.mkdir(parents=True, exist_ok=True)

    saved = []
    for i, (instructions, gif_filename) in enumerate(steps, 1):
        result = _run_step(i, instructions, gif_filename, gif_output_dir, app_name)
        if result:
            saved.append(result)

    print("\n" + "=" * 60)
    print(f"  Done — {len(saved)}/{len(steps)} GIFs recorded")
    for p in saved:
        print(f"    {p}")
    print("=" * 60)


if __name__ == "__main__":
    main()
