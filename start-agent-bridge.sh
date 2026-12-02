#!/bin/bash
# Start HeavenOS Agent Bridge (Port 8890) in background for SQUARR Verfy-9B execution
if [ -f /agent-bridge.py ]; then
    nohup python3 /agent-bridge.py >/var/log/heaven-agent-bridge.log 2>&1 &
fi
