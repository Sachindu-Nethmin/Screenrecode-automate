"""
wso2_workflow.py — WSO2 Integrator action sequence.

Each action uses human-readable text labels that Gemini will search for.

Action dict schema:
  action  : "click" | "type" | "scroll" | "hotkey" | "shell"
  target  : text label visible on screen (for click/scroll) or field label (for type)
  value   : text to type (type actions only)
  timeout : override default 10s wait (optional)
  keys    : list of key names for hotkey actions
  command : shell command string (shell actions only)
  wait    : seconds to wait after shell command (shell actions only)
"""

WSO2_WORKFLOW = [
    # Step 1: Launch WSO2 Integrator
    {
        "action": "shell",
        "command": 'open "$HOME/Applications/WSO2 Integrator.app"',
        "wait": 8,
    },
    # Step 2: Bring WSO2 to foreground and maximize window
    {
        "action": "shell",
        "command": (
            "osascript"
            " -e 'tell application \"WSO2 Integrator\" to activate'"
            " -e 'delay 1'"
            " -e 'tell application \"Finder\" to set _b to bounds of window of desktop'"
            " -e 'tell application \"System Events\" to tell process \"WSO2 Integrator\"'"
            " -e '  set position of window 1 to {0, 25}'"
            " -e '  set size of window 1 to {item 3 of _b, (item 4 of _b) - 25}'"
            " -e 'end tell'"
        ),
        "wait": 2,
    },
    # Step 3: Click "Create" button
    {
        "action": "click",
        "target": "Create",
        "timeout": 25,
    },
    # Step 4: Type "Project1" into Integration Name field
    {
        "action": "type",
        "field_target": "Enter an integration name",
        "value": "Project1",
        "timeout": 15,
    },
    # Step 5: Click "Browse" to open folder picker
    {
        "action": "click",
        "target": "Browse",
        "timeout": 10,
    },
    # Step 6: Click "Open" in the file dialog
    {
        "action": "click",
        "target": "Open",
        "timeout": 10,
    },
    # Step 7: Click "Create Integration" to submit
    {
        "action": "click",
        "target": "Create Integration",
        "timeout": 10,
    },
]
