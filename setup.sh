#!/bin/bash
# Setup script for the Telegram Report Agent
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PLIST_NAME="com.lgg.telegram-agent"
PLIST_PATH="$HOME/Library/LaunchAgents/$PLIST_NAME.plist"

echo "=== Telegram Report Agent Setup ==="
echo ""

# 1. Install Ollama
if ! command -v ollama &>/dev/null; then
    echo "[1/5] Installing Ollama..."
    curl -fsSL https://ollama.com/install.sh | sh
else
    echo "[1/5] Ollama already installed: $(ollama --version)"
fi

# 2. Pull Gemma model
echo "[2/5] Pulling gemma3:4b model (this may take a few minutes)..."
ollama pull gemma3:4b

# 3. Python virtual environment
echo "[3/5] Setting up Python environment..."
cd "$SCRIPT_DIR"
python3 -m venv .venv
source .venv/bin/activate
pip install -q --upgrade pip
pip install -q -r requirements.txt
echo "Python deps installed."

# 4. Copy .env
if [ ! -f "$SCRIPT_DIR/.env" ]; then
    cp "$SCRIPT_DIR/.env.example" "$SCRIPT_DIR/.env"
    echo ""
    echo "============================================================"
    echo "  ACTION REQUIRED: Fill in your Telegram API credentials"
    echo "  Edit: $SCRIPT_DIR/.env"
    echo ""
    echo "  Get API ID + Hash from: https://my.telegram.org/auth"
    echo "    -> Log in -> API development tools -> Create application"
    echo "============================================================"
    echo ""
fi

# 5. Configure config.yaml
if grep -q "YOUR_CHANNEL_OR_GROUP_HERE" "$SCRIPT_DIR/config.yaml"; then
    echo ""
    echo "============================================================"
    echo "  ACTION REQUIRED: Set your Telegram channel in config.yaml"
    echo "  Edit: $SCRIPT_DIR/config.yaml"
    echo "  Change 'channel' to your group/channel username"
    echo "============================================================"
    echo ""
fi

# 6. Install launchd plist for 11pm daily schedule
echo "[4/5] Installing daily schedule (11pm)..."
PYTHON_BIN="$SCRIPT_DIR/.venv/bin/python3"

cat > "$PLIST_PATH" << EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN"
  "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>Label</key>
    <string>$PLIST_NAME</string>
    <key>ProgramArguments</key>
    <array>
        <string>$PYTHON_BIN</string>
        <string>$SCRIPT_DIR/agent.py</string>
    </array>
    <key>WorkingDirectory</key>
    <string>$SCRIPT_DIR</string>
    <key>StartCalendarInterval</key>
    <dict>
        <key>Hour</key>
        <integer>23</integer>
        <key>Minute</key>
        <integer>0</integer>
    </dict>
    <key>StandardOutPath</key>
    <string>$SCRIPT_DIR/agent.log</string>
    <key>StandardErrorPath</key>
    <string>$SCRIPT_DIR/agent.log</string>
    <key>RunAtLoad</key>
    <false/>
</dict>
</plist>
EOF

launchctl unload "$PLIST_PATH" 2>/dev/null || true
launchctl load "$PLIST_PATH"
echo "Schedule installed. Agent will run every day at 11:00 PM."

echo ""
echo "[5/5] First-time Telegram login (run this once to authenticate):"
echo "  cd $SCRIPT_DIR && source .venv/bin/activate && python3 agent.py"
echo ""
echo "=== Setup complete! ==="
