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
    # Step 2: Click "Create" button to open project creation form
    {
        "action": "click",
        "target": "Create",
        "timeout": 25,
    },
    # Step 3: Type project name into the Integration Name field
    {
        "action": "type",
        "field_target": "Enter an integration name",
        "value": "project1",
        "timeout": 10,
    },
    # Step 4: Click "Create Integration" to submit
    {
        "action": "click",
        "target": "Create Integration",
        "timeout": 10,
    },
]
