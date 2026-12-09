# Floating Task Panel

[中文 README](README.zh-CN.md)

A floating, always-on-top task list widget for Windows, built with Python + PySide6.

## Features

- Borderless top-most window: drag to move, drag edges/corners to resize
- Real-time clock synced with local system time
- Tasks with title, note, and deadline (DDL) countdown
- Recurring tasks (daily / weekly) that reset automatically each period
- Checkbox to complete tasks; completed tasks sink to the bottom
- Urgency sorting: overdue (red) > 24 h (orange) > 72 h (yellow) > later (blue) > no DDL (gray)
- Events with start/end times (e.g. exams): purple marker, no checkbox, ongoing events pinned to top
- Event notifications: 30 minutes before start and at start time
- Toast notifications when a deadline is within 1 hour or has passed
- System tray support + Windows autostart
- Dark / light theme and adjustable window opacity (30%–100%)

## Quick Start

```powershell
pip install PySide6
python task_panel.py
```

Or double-click `run.bat` for a silent launch.

## Data

All data is stored locally in `tasks.json` next to the script. No account, no network, no data leaves your machine.
