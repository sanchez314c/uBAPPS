# uBSYS - Ubuntu GPU & RAM Monitor

A lightweight system tray application that shows **GPU utilization and RAM usage right in the Ubuntu top bar** — a compact, always-visible version of what you'd see in nvtop.

![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)
![Platform: Ubuntu | Linux](https://img.shields.io/badge/Platform-Ubuntu%20%7C%20Linux-orange.svg)
![Python 3.6+](https://img.shields.io/badge/Python-3.6%2B-green.svg)
![GTK 3.0](https://img.shields.io/badge/GTK-3.0-red.svg)

## Features

- **Top bar label**: `GPU 17% · RAM 62%` updated every 2 seconds
- **Dropdown menu** (nvtop-style summary):
  - GPU utilization % and VRAM used/total (via `nvidia-smi`)
  - GPU name
  - RAM used/total, available, and swap
- **Color-coded**: green → orange (75%) → red (90%) for both the menu text and tray icon
- **Desktop notifications** on critical usage (30s cooldown)
- Graceful degradation — if `nvidia-smi` is missing, shows RAM only

## Data Sources

| Metric | Source |
|--------|--------|
| GPU utilization / VRAM | `nvidia-smi --query-gpu` |
| RAM / swap | `/proc/meminfo` |

## Install

```bash
./install.sh
```

Requires GTK AppIndicator support:

```bash
sudo apt install gir1.2-ayatanaappindicator3-0.1 python3-gi
```

For GPU monitoring, `nvidia-smi` must be in PATH (NVIDIA driver installed).

## Run

```bash
ubsys &
```

Auto-starts on next login (autostart entry created by installer).

## Configuration

`~/.config/ubsys/config.json`:

```json
{
  "warning_threshold": 75.0,
  "critical_threshold": 90.0,
  "show_notifications": true,
  "update_interval_ms": 2000
}
```

## Uninstall

```bash
./uninstall.sh          # keeps config
./uninstall.sh --purge  # removes config too
```

Part of the [uB Suite](../README.md).
