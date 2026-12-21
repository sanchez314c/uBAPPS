#!/bin/bash
# uBSYS Uninstallation Script
# Removes uBSYS - Ubuntu GPU & RAM Monitor

set -e

APP_NAME="uBSYS"
APP_ID="ubsys"

echo "Uninstalling $APP_NAME..."

# Stop running instance
killall "$APP_ID" 2>/dev/null || true

# Remove installed files
rm -f "$HOME/.local/bin/$APP_ID"
rm -rf "$HOME/.local/share/$APP_ID"
rm -f "$HOME/.config/autostart/$APP_ID.desktop"
rm -f "$HOME/.local/share/applications/$APP_ID.desktop"

# Keep user config unless --purge
if [[ "$1" == "--purge" ]]; then
    rm -rf "$HOME/.config/$APP_ID"
    echo "Removed config directory."
fi

echo ""
echo "=========================================="
echo "$APP_NAME uninstalled successfully!"
echo "=========================================="
echo ""
