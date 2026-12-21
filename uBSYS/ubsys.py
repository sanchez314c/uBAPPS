#!/usr/bin/python3
"""
uBSYS - Ubuntu GPU & RAM Monitor
A system tray application for monitoring GPU and RAM usage on Ubuntu/Linux.
GPU data via nvidia-smi (NVIDIA) with best-effort fallbacks; RAM via /proc/meminfo.
"""

import gi

gi.require_version("Gtk", "3.0")

# Try Ayatana AppIndicator first (Ubuntu), fall back to regular AppIndicator
try:
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator3
except (ValueError, ImportError):
    try:
        gi.require_version("AppIndicator3", "0.1")
        from gi.repository import AppIndicator3
    except (ValueError, ImportError):
        print("Error: Neither AyatanaAppIndicator3 nor AppIndicator3 found.")
        print("Install with: sudo apt install gir1.2-ayatanaappindicator3-0.1")
        import sys

        sys.exit(1)

from gi.repository import Gtk, GLib
import json
import sys
import subprocess
import shutil
from pathlib import Path
from typing import Optional
from dataclasses import dataclass
import time


@dataclass
class GPUStats:
    """GPU usage statistics."""

    utilization_percent: float = 0.0
    memory_used_mb: float = 0.0
    memory_total_mb: float = 0.0
    name: str = ""
    available: bool = False

    @property
    def memory_percent(self) -> float:
        if self.memory_total_mb > 0:
            return (self.memory_used_mb / self.memory_total_mb) * 100.0
        return 0.0


@dataclass
class RAMStats:
    """RAM usage statistics."""

    used_mb: float = 0.0
    total_mb: float = 0.0
    available_mb: float = 0.0
    cached_mb: float = 0.0
    swap_used_mb: float = 0.0
    swap_total_mb: float = 0.0

    @property
    def percent(self) -> float:
        if self.total_mb > 0:
            return (self.used_mb / self.total_mb) * 100.0
        return 0.0

    @property
    def swap_percent(self) -> float:
        if self.swap_total_mb > 0:
            return (self.swap_used_mb / self.swap_total_mb) * 100.0
        return 0.0


@dataclass
class Config:
    """Application configuration."""

    warning_threshold: float = 75.0
    critical_threshold: float = 90.0
    show_notifications: bool = True
    update_interval_ms: int = 2000

    @classmethod
    def load(cls, path: Path) -> "Config":
        if path.exists():
            try:
                with open(path, "r") as f:
                    data = json.load(f)
                return cls(
                    warning_threshold=data.get("warning_threshold", 75.0),
                    critical_threshold=data.get("critical_threshold", 90.0),
                    show_notifications=data.get("show_notifications", True),
                    update_interval_ms=data.get("update_interval_ms", 2000),
                )
            except (json.JSONDecodeError, KeyError):
                pass
        return cls()

    def save(self, path: Path):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(path, "w") as f:
                json.dump(
                    {
                        "warning_threshold": self.warning_threshold,
                        "critical_threshold": self.critical_threshold,
                        "show_notifications": self.show_notifications,
                        "update_interval_ms": self.update_interval_ms,
                    },
                    f,
                    indent=2,
                )
        except (OSError, IOError):
            pass


class GPUMonitor:
    """Handles GPU usage monitoring via nvidia-smi."""

    def __init__(self):
        self.nvidia_smi = shutil.which("nvidia-smi")

    def get_stats(self) -> GPUStats:
        """Query GPU utilization and memory usage."""
        if not self.nvidia_smi:
            return GPUStats(available=False)

        try:
            result = subprocess.run(
                [
                    self.nvidia_smi,
                    "--query-gpu=name,utilization.gpu,memory.used,memory.total",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if result.returncode != 0:
                return GPUStats(available=False)

            # First GPU only
            line = result.stdout.strip().splitlines()[0]
            name, util, mem_used, mem_total = [p.strip() for p in line.split(",")]

            return GPUStats(
                utilization_percent=float(util),
                memory_used_mb=float(mem_used),
                memory_total_mb=float(mem_total),
                name=name,
                available=True,
            )
        except (
            subprocess.SubprocessError,
            IndexError,
            ValueError,
            OSError,
        ):
            return GPUStats(available=False)


class RAMMonitor:
    """Handles RAM usage monitoring from /proc/meminfo."""

    def get_stats(self) -> RAMStats:
        """Read RAM usage from /proc/meminfo (values in kB)."""
        info = {}
        try:
            with open("/proc/meminfo", "r") as f:
                for line in f:
                    parts = line.split()
                    if len(parts) >= 2:
                        try:
                            info[parts[0].rstrip(":")] = float(parts[1]) / 1024.0
                        except ValueError:
                            continue
        except (PermissionError, FileNotFoundError, OSError):
            return RAMStats()

        total = info.get("MemTotal", 0.0)
        available = info.get("MemAvailable", info.get("MemFree", 0.0))
        cached = info.get("Cached", 0.0) + info.get("Buffers", 0.0)
        swap_total = info.get("SwapTotal", 0.0)
        swap_used = swap_total - info.get("SwapFree", 0.0)

        return RAMStats(
            used_mb=total - available,
            total_mb=total,
            available_mb=available,
            cached_mb=cached,
            swap_used_mb=max(0.0, swap_used),
            swap_total_mb=swap_total,
        )


def fmt_gb(mb: float) -> str:
    """Format megabytes as a compact GB string."""
    return f"{mb / 1024.0:.1f}G"


class uBSYS:
    """Main application class for GPU and RAM monitoring."""

    APP_ID = "ubsys"
    APP_NAME = "uBSYS"
    CONFIG_DIR = Path.home() / ".config" / "ubsys"
    CONFIG_FILE = CONFIG_DIR / "config.json"
    ICONS_DIR = Path.home() / ".local" / "share" / "ubsys" / "icons"

    def __init__(self):
        self.config = Config.load(self.CONFIG_FILE)
        self.gpu_monitor = GPUMonitor()
        self.ram_monitor = RAMMonitor()
        self.gpu = GPUStats()
        self.ram = RAMStats()
        self.labels = {}
        self.menu = None
        self.current_icon = None
        self.last_critical_notification = 0
        self.notification_cooldown = 30  # seconds

        # Create indicator
        self.indicator = AppIndicator3.Indicator.new(
            self.APP_ID,
            str(self.ICONS_DIR / "sys-normal.svg"),
            AppIndicator3.IndicatorCategory.HARDWARE,
        )
        self.indicator.set_status(AppIndicator3.IndicatorStatus.ACTIVE)
        self.indicator.set_title(self.APP_NAME)

        # Initial reading
        self.update_stats()
        self.build_menu()
        self.update_icon()

        # Update at configured interval
        GLib.timeout_add(self.config.update_interval_ms, self.auto_refresh)

    def get_usage_color(self, percent: float) -> str:
        """Get color based on usage percentage."""
        if percent >= self.config.critical_threshold:
            return "#FF4444"  # Red
        elif percent >= self.config.warning_threshold:
            return "#FFA500"  # Orange
        else:
            return "#44FF44"  # Green

    def get_icon_name(self) -> str:
        """Get icon name based on the higher of GPU/RAM usage."""
        peak = max(self.gpu.utilization_percent, self.ram.percent)
        if peak >= self.config.critical_threshold:
            return "sys-critical"
        elif peak >= self.config.warning_threshold:
            return "sys-warning"
        return "sys-normal"

    def update_icon(self):
        """Update tray icon based on peak usage."""
        new_icon = self.get_icon_name()
        if new_icon != self.current_icon:
            icon_path = str(self.ICONS_DIR / f"{new_icon}.svg")
            if Path(icon_path).exists():
                self.indicator.set_icon_full(icon_path, "GPU/RAM Usage")
            self.current_icon = new_icon

    def update_stats(self):
        """Update GPU and RAM readings."""
        self.gpu = self.gpu_monitor.get_stats()
        self.ram = self.ram_monitor.get_stats()
        self.check_critical_usage()

    def check_critical_usage(self):
        """Check for critical GPU/RAM usage and show notification."""
        if not self.config.show_notifications:
            return

        current_time = time.time()
        if current_time - self.last_critical_notification <= self.notification_cooldown:
            return

        messages = []
        if self.gpu.available and self.gpu.utilization_percent >= self.config.critical_threshold:
            messages.append(f"GPU at {self.gpu.utilization_percent:.0f}%")
        if self.ram.percent >= self.config.critical_threshold:
            messages.append(f"RAM at {self.ram.percent:.0f}%")

        if messages:
            self.show_notification(
                "High Usage Warning", ", ".join(messages), is_critical=True
            )
            self.last_critical_notification = current_time

    def show_notification(self, title: str, message: str, is_critical: bool = False):
        """Show a desktop notification."""
        try:
            urgency = "critical" if is_critical else "normal"
            subprocess.call(
                ["notify-send", "-u", urgency, "-i", "memory", title, message]
            )
        except FileNotFoundError:
            pass

    def tray_label(self) -> str:
        """Compact label for the top bar, e.g. 'GPU 17% · RAM 62%'."""
        if self.gpu.available:
            return (
                f"GPU {self.gpu.utilization_percent:.0f}% "
                f"· RAM {self.ram.percent:.0f}%"
            )
        return f"RAM {self.ram.percent:.0f}%"

    def markup_line(self, name: str, percent: float, detail: str) -> str:
        """Build a colored menu line."""
        color = self.get_usage_color(percent)
        return (
            f"<span font_family='monospace'>{name:<10}</span>  "
            f"<span foreground='{color}' weight='bold'>{percent:>5.1f}%</span>"
            f"  <span font_family='monospace' foreground='#AAAAAA'>{detail}</span>"
        )

    def gpu_detail(self) -> str:
        if not self.gpu.available:
            return "nvidia-smi not found"
        return f"{fmt_gb(self.gpu.memory_used_mb)}/{fmt_gb(self.gpu.memory_total_mb)}"

    def ram_detail(self) -> str:
        return f"{fmt_gb(self.ram.used_mb)}/{fmt_gb(self.ram.total_mb)}"

    def build_menu(self):
        """Build the indicator menu."""
        self.menu = Gtk.Menu()
        self.labels = {}

        # GPU section
        gpu_header = Gtk.MenuItem(label="━━ GPU ━━")
        gpu_header.set_sensitive(False)
        self.menu.append(gpu_header)

        gpu_item = Gtk.MenuItem()
        gpu_label = Gtk.Label()
        gpu_label.set_markup(
            self.markup_line("Utilization", self.gpu.utilization_percent, self.gpu_detail())
        )
        gpu_label.set_xalign(0)
        gpu_label.set_margin_start(5)
        gpu_label.set_margin_end(5)
        gpu_item.add(gpu_label)
        gpu_item.set_sensitive(False)
        self.menu.append(gpu_item)
        self.labels["gpu"] = gpu_label

        gpu_mem_item = Gtk.MenuItem()
        gpu_mem_label = Gtk.Label()
        gpu_mem_label.set_markup(
            self.markup_line(
                "VRAM", self.gpu.memory_percent, self.gpu_detail()
            )
        )
        gpu_mem_label.set_xalign(0)
        gpu_mem_label.set_margin_start(5)
        gpu_mem_label.set_margin_end(5)
        gpu_mem_item.add(gpu_mem_label)
        gpu_mem_item.set_sensitive(False)
        self.menu.append(gpu_mem_item)
        self.labels["gpu_mem"] = gpu_mem_label

        gpu_name_item = Gtk.MenuItem()
        gpu_name_label = Gtk.Label()
        name_text = self.gpu.name if self.gpu.available else "No GPU detected"
        gpu_name_label.set_markup(
            f"<span foreground='#888888' font_family='monospace'>{name_text}</span>"
        )
        gpu_name_label.set_xalign(0)
        gpu_name_label.set_margin_start(5)
        gpu_name_item.add(gpu_name_label)
        gpu_name_item.set_sensitive(False)
        self.menu.append(gpu_name_item)
        self.labels["gpu_name"] = gpu_name_label

        self.menu.append(Gtk.SeparatorMenuItem())

        # RAM section
        ram_header = Gtk.MenuItem(label="━━ RAM ━━")
        ram_header.set_sensitive(False)
        self.menu.append(ram_header)

        ram_item = Gtk.MenuItem()
        ram_label = Gtk.Label()
        ram_label.set_markup(
            self.markup_line("Used", self.ram.percent, self.ram_detail())
        )
        ram_label.set_xalign(0)
        ram_label.set_margin_start(5)
        ram_label.set_margin_end(5)
        ram_item.add(ram_label)
        ram_item.set_sensitive(False)
        self.menu.append(ram_item)
        self.labels["ram"] = ram_label

        ram_avail_item = Gtk.MenuItem()
        ram_avail_label = Gtk.Label()
        ram_avail_label.set_markup(
            f"<span font_family='monospace'>{'Available':<10}</span>"
            f"  <span font_family='monospace'>{fmt_gb(self.ram.available_mb):>7}</span>"
        )
        ram_avail_label.set_xalign(0)
        ram_avail_label.set_margin_start(5)
        ram_avail_item.add(ram_avail_label)
        ram_avail_item.set_sensitive(False)
        self.menu.append(ram_avail_item)
        self.labels["ram_avail"] = ram_avail_label

        swap_item = Gtk.MenuItem()
        swap_label = Gtk.Label()
        if self.ram.swap_total_mb > 0:
            swap_text = (
                f"{'Swap':<10}  {self.ram.swap_percent:>5.1f}%"
                f"  {fmt_gb(self.ram.swap_used_mb)}/{fmt_gb(self.ram.swap_total_mb)}"
            )
        else:
            swap_text = f"{'Swap':<10}  none"
        swap_label.set_markup(f"<span font_family='monospace'>{swap_text}</span>")
        swap_label.set_xalign(0)
        swap_label.set_margin_start(5)
        swap_item.add(swap_label)
        swap_item.set_sensitive(False)
        self.menu.append(swap_item)
        self.labels["swap"] = swap_label

        self.menu.append(Gtk.SeparatorMenuItem())

        # Refresh option
        refresh_item = Gtk.MenuItem(label="↻ Refresh Now")
        refresh_item.connect("activate", self.on_refresh)
        self.menu.append(refresh_item)

        # About
        about_item = Gtk.MenuItem(label="About uBSYS")
        about_item.connect("activate", self.on_about)
        self.menu.append(about_item)

        # Quit
        quit_item = Gtk.MenuItem(label="Quit")
        quit_item.connect("activate", self.on_quit)
        self.menu.append(quit_item)

        self.menu.show_all()
        self.indicator.set_menu(self.menu)

        # Update tray label
        self.indicator.set_label(self.tray_label(), "")

    def update_labels(self):
        """Update only the label text without rebuilding menu."""
        gpu_label = self.labels.get("gpu")
        if gpu_label:
            gpu_label.set_markup(
                self.markup_line(
                    "Utilization", self.gpu.utilization_percent, self.gpu_detail()
                )
            )

        gpu_mem_label = self.labels.get("gpu_mem")
        if gpu_mem_label:
            gpu_mem_label.set_markup(
                self.markup_line("VRAM", self.gpu.memory_percent, self.gpu_detail())
            )

        ram_label = self.labels.get("ram")
        if ram_label:
            ram_label.set_markup(
                self.markup_line("Used", self.ram.percent, self.ram_detail())
            )

        ram_avail_label = self.labels.get("ram_avail")
        if ram_avail_label:
            ram_avail_label.set_markup(
                f"<span font_family='monospace'>{'Available':<10}</span>"
                f"  <span font_family='monospace'>{fmt_gb(self.ram.available_mb):>7}</span>"
            )

        swap_label = self.labels.get("swap")
        if swap_label:
            if self.ram.swap_total_mb > 0:
                swap_text = (
                    f"{'Swap':<10}  {self.ram.swap_percent:>5.1f}%"
                    f"  {fmt_gb(self.ram.swap_used_mb)}/{fmt_gb(self.ram.swap_total_mb)}"
                )
            else:
                swap_text = f"{'Swap':<10}  none"
            swap_label.set_markup(
                f"<span font_family='monospace'>{swap_text}</span>"
            )

        # Update tray label and icon
        self.indicator.set_label(self.tray_label(), "")
        self.update_icon()

    def auto_refresh(self) -> bool:
        """Auto-refresh callback."""
        self.update_stats()
        self.update_labels()
        return True

    def on_refresh(self, widget):
        """Manual refresh."""
        self.update_stats()
        self.update_labels()

    def on_about(self, widget):
        """Show about dialog."""
        dialog = Gtk.AboutDialog()
        dialog.set_program_name("uBSYS")
        dialog.set_version("1.0.0")
        dialog.set_comments(
            "Ubuntu GPU & RAM Monitor\n\n"
            "GPU: nvidia-smi  |  RAM: /proc/meminfo\n"
            "Part of the uB Suite."
        )
        dialog.set_license_type(Gtk.License.MIT_X11)
        dialog.run()
        dialog.destroy()

    def on_quit(self, widget):
        """Quit the application."""
        Gtk.main_quit()

    def run(self):
        """Start the GTK main loop."""
        Gtk.main()


def main():
    """Entry point."""
    app = uBSYS()
    app.run()


if __name__ == "__main__":
    main()
