#!/usr/bin/env python3
"""
sync_workflow.py — Synchronize natural language .txt workflows into .py action lists.
Use this script whenever you update your .txt instruction files.
"""
from __future__ import annotations

import sys
from pathlib import Path

# Add project root to sys.path
sys.path.append(str(Path(__file__).parent))

from src import nl_parser

INPUT_TXT = Path("workflows/wso2_workflow.txt")
OUTPUT_PY = Path("workflows/wso2_workflow.py")

TEMPLATE = '''"""
{filename} — Auto-generated action sequence.
Generated from {input_file} by sync_workflow.py.
"""

WSO2_WORKFLOW = {actions_json}
'''

def main():
    if not INPUT_TXT.exists():
        print(f"[sync] Error: {INPUT_TXT} not found.")
        sys.exit(1)

    print(f"[sync] Parsing {INPUT_TXT}...")
    
    try:
        # Parse text using the configured LLM (Gemini or Ollama)
        actions, meta = nl_parser.parse_file_with_meta(INPUT_TXT)
        
        if not actions:
            print("[sync] Warning: No actions were parsed from the instructions.")
            sys.exit(1)

        # Write the updated .py file
        import json
        actions_json = json.dumps(actions, indent=4)
        
        content = TEMPLATE.format(
            filename=OUTPUT_PY.name,
            input_file=INPUT_TXT.name,
            actions_json=actions_json
        )
        
        OUTPUT_PY.write_text(content)
        print(f"[sync] Success! Updated {OUTPUT_PY}")
        print(f"[sync] Total actions: {len(actions)}")
        
        # Display the parsed actions for verification
        print("\nParsed Steps:")
        for i, a in enumerate(actions, 1):
            if a["action"] == "click":
                print(f"  {i}. Click \"{a.get('target')}\"")
            elif a["action"] == "type":
                print(f"  {i}. Type \"{a.get('value')}\" in \"{a.get('field_target')}\"")
            elif a["action"] == "shell":
                print(f"  {i}. Shell: {a.get('command', '')[:50]}...")
            else:
                print(f"  {i}. {a['action']}")

    except Exception as e:
        print(f"[sync] Error during synchronization: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()
