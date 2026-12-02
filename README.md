# HeavenOS (PyeCloud)

60 FPS Ubuntu XFCE Webtop Cloud PC container with built-in **SQUARR Agent Bridge** (`port 8890`) for Verfy-9B autonomous desktop execution (`bash`, `xdotool`, `/screenshot`).

## Quick Start
```bash
bash start_heaven_os.sh
```
- **60 FPS Desktop Stream**: `http://localhost:8888` (container port `3000`)
- **Agent Bridge**: `http://localhost:8890` (`/health`, `/screenshot`, `/exec`, `/xdotool`)

## Multi-Tenant Client PCs
```bash
bash create_client_pc.sh <client_name> <port>
# Exposes desktop on <port> and agent bridge on <port + 100>
```
