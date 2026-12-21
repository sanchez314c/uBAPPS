#!/bin/bash
# uBSYS Installation Script
# Installs uBSYS - Ubuntu GPU & RAM Monitor

set -e

APP_NAME="uBSYS"
APP_ID="ubsys"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

# Directories
BIN_DIR="$HOME/.local/bin"
ICONS_DIR="$HOME/.local/share/$APP_ID/icons"
CONFIG_DIR="$HOME/.config/$APP_ID"
AUTOSTART_DIR="$HOME/.config/autostart"

echo "Installing $APP_NAME..."

# Create directories
mkdir -p "$BIN_DIR"
mkdir -p "$ICONS_DIR"
mkdir -p "$CONFIG_DIR"
mkdir -p "$AUTOSTART_DIR"

# Copy main script
cp "$SCRIPT_DIR/ubsys.py" "$BIN_DIR/ubsys"
chmod +x "$BIN_DIR/ubsys"

# Copy icons
if [ -d "$SCRIPT_DIR/icons" ]; then
    cp -r "$SCRIPT_DIR/icons/"* "$ICONS_DIR/" 2>/dev/null || true
fi

# Create default config if not exists
if [ ! -f "$CONFIG_DIR/config.json" ]; then
    cat > "$CONFIG_DIR/config.json" << 'EOF'
{
  "warning_threshold": 75.0,
  "critical_threshold": 90.0,
  "show_notifications": true,
  "update_interval_ms": 2000
}
EOF
fi

# Create autostart entry
cat > "$AUTOSTART_DIR/$APP_ID.desktop" << EOF
[Desktop Entry]
Type=Application
Name=$APP_NAME
Comment=Ubuntu GPU & RAM Monitor
Exec=$BIN_DIR/ubsys
Icon=memory
Terminal=false
Categories=System;Monitor;
StartupNotify=false
X-GNOME-Autostart-enabled=true
EOF

# Create .desktop file for application menu
APPS_DIR="$HOME/.local/share/applications"
mkdir -p "$APPS_DIR"
cat > "$APPS_DIR/$APP_ID.desktop" << EOF
[Desktop Entry]
Type=Application
Name=$APP_NAME
Comment=$APP_NAME - System tray GPU and RAM usage monitor
Exec=$BIN_DIR/ubsys
Icon=memory
Terminal=false
Categories=System;Monitor;Utility;
Keywords=gpu;ram;memory;vram;usage;monitor;nvidia;system;
EOF

# Add to PATH if needed
if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
    echo ""
    echo "NOTE: Add $BIN_DIR to your PATH by adding this to ~/.bashrc:"
    echo "  export PATH=\"\$HOME/.local/bin:\$PATH\""
fi

echo ""
echo "=========================================="
echo "$APP_NAME installed successfully!"
echo "=========================================="
echo ""
echo "To start now:  ubsys &"
echo "To stop:       killall ubsys"
echo ""
echo "The app will auto-start on next login."
echo "Config file: $CONFIG_DIR/config.json"
echo ""
