# Screenrecode-automate: WSO2 UI Automation

Automated UI interaction and screen recording for WSO2 Integrator. This tool allows you to define workflows in Python, execute them with OCR-based element detection, and generate standalone replay scripts that record the screen during execution.

## 🚀 How it Works

1.  **Workflow Definition**: Actions are defined in `workflows/wso2_workflow.py` using human-readable labels.
2.  **Execution & Detection**: `main.py` runs the workflow. It uses OCR (via Gemini/Vision) to find coordinates for text labels and executes PyAutoGUI actions.
3.  **Code Generation**: After execution, a standalone replay script is generated in `output/generated_scripts/`.
4.  **Replay & Recording**: Running the generated script replays the exact clicks/types and uses `ffmpeg` to record the session as a GIF.

## 📁 Key Files

- `main.py`: The entry point for running a workflow and generating a replay script.
- `workflows/wso2_workflow.py`: Contains the sequence of actions for the WSO2 Integrator.
- `output/generated_scripts/`: Contains the auto-generated standalone automation scripts.
- `output/recordings/`: Stores the GIF recordings of the replayed workflows.

## 🎬 Demo

The following GIF demonstrates the execution of a replayed workflow:

![WSO2 Workflow Replay](output/recordings/replay_20260313_142515.gif)

## 📄 Featured Script

You can find the generated replay script for the above demo here:
[wso2_run_20260313_142515.py](output/generated_scripts/wso2_run_20260313_142515.py)

## 🛠 Usage

To run the main automation and generate a script:
```bash
uv run python main.py
```

To run a generated replay script:
```bash
uv run python output/generated_scripts/wso2_run_20260313_142515.py
```

> [!WARNING]
> When running replay scripts, keep your mouse away from the top-left corner of the screen to avoid triggering the PyAutoGUI failsafe.
