# Telnyx Voice API Demo - Local FastAPI Version

**Status:** ✅ WORKING (verified 2026-04-10)
**Ticket:** SENG-74

## What This Is

A comprehensive IVR demo showcasing ALL major Telnyx Voice API endpoints. Call a phone number, press buttons, and experience each feature.

## Features Tested & Working

| Option | Feature | Status | Notes |
|--------|---------|--------|-------|
| 1 | Recording + Playback | ✅ | Records your voice, plays it back |
| 2 | Conference | ✅ | Joins shared conference room |
| 3 | Transfer | ✅ | Cold transfer to another number |
| 4 | Streaming | ⚠️ | Needs WebSocket server |
| 5 | Bridge | ✅ | Dials second number and bridges both calls |
| 9 | Repeat Menu | ✅ | |
| 0 | Hang Up | ✅ | |

## Quick Start

### 1. Start the tunnel (REQUIRED - Telnyx needs public URL)
```bash
bore local 8074 --to bore.pub
# Note the port! e.g., "listening at bore.pub:21342"
```

### 2. Start the server
```bash
cd ~/.openclaw/workspace/projects/voice-api-demo-local
export PUBLIC_URL_BASE="http://bore.pub:PORT"
export TELNYX_CONNECTION_ID="2913380337520215187"
export TELNYX_FROM_NUMBER="+18203860045"
export TRANSFER_NUMBER="+31685357586"  # Optional: number for transfer/bridge demos
python3 -m uvicorn app:app --host 0.0.0.0 --port 8074 --reload
```

### 3. Update webhooks (if tunnel port changed)
```bash
# Update SENG-74 app
curl -s -X PATCH "https://api.telnyx.com/v2/call_control_applications/2913380337520215187" \
  -H "Authorization: Bearer $TELNYX_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"webhook_event_url": "http://bore.pub:PORT/webhooks/voice"}'

# Update shahbot-voice app  
curl -s -X PATCH "https://api.telnyx.com/v2/call_control_applications/2896636986448151587" \
  -H "Authorization: Bearer $TELNYX_API_KEY" \
  -H "Content-Type: application/json" \
  -d '{"webhook_event_url": "http://bore.pub:PORT/webhooks/voice"}'
```

### 4. Call and test
- **PSTN:** +1 820-386-0045
- **SIP:** clawdbot@shahbot-41c0a1a1.sip.telnyx.com

## Architecture

```
┌─────────────────┐     ┌──────────────┐     ┌─────────────────┐
│  Inbound Call   │────▶│  Bore Tunnel │────▶│  FastAPI Server │
│  +1 820-386-0045│     │  bore.pub:X  │     │  localhost:8074 │
└─────────────────┘     └──────────────┘     └─────────────────┘
         │                                           │
         │                                           ▼
         │                                   ┌─────────────────┐
         └──────────────────────────────────▶│  Telnyx API     │
              Webhooks sent here             │  api.telnyx.com │
                                             └─────────────────┘
```

## Connection IDs & Resources

| Resource | ID | Details |
|----------|-----|---------|
| SENG-74 Call Control App | `2913380337520215187` | Phone: +1 820-386-0045 |
| shahbot-voice App | `2896636986448151587` | SIP: clawdbot@shahbot-41c0a1a1.sip.telnyx.com |
| Phone Number | `+18203860045` | Connected to SENG-74 |

## Critical Learnings (DON'T FORGET!)

### 1. Recording Playback - The Big Gotcha 🔴

**Problem:** `call.recording.saved` webhook returns S3 signed URLs. When you try to play them via `playback_start`, Telnyx returns `file_not_found`.

**Why:** Telnyx media servers cannot access those S3 signed URLs (403 Forbidden).

**Solution:** Download the recording locally and serve via your own public URL:
```python
# In handle_recording_saved():
# 1. Download from S3 (works from our server)
async with httpx.AsyncClient() as client:
    resp = await client.get(recording_url, timeout=30)
    local_path.write_bytes(resp.content)

# 2. Serve via FastAPI static route
local_url = f"{PUBLIC_URL_BASE}/recordings/{id}.mp3"

# 3. Play back using OUR URL (Telnyx CAN access this)
await call_command(call_control_id, "playback_start", {
    "audio_url": local_url
})
```

### 2. Transfer Requires `from` Number 🔴

**Problem:** Transfer without `from` returns 403 "Caller Origination Number is Invalid".

**Solution:** Always include a valid PSTN number as `from`:
```python
await call_command(call_control_id, "transfer", {
    "to": "+31685357586",
    "from": "+18203860045",  # Must be YOUR Telnyx number
    "timeout_secs": 30
})
```

**Extra gotcha:** If the call came in via SIP, the `to` field will be a SIP URI (e.g., `clawdbot@shahbot-41c0a1a1.sip.telnyx.com`) which cannot be used as a caller ID. Hardcode your PSTN number.

### 3. record_stop Doesn't Work Reliably 🟡

**Problem:** Calling `record_stop` often doesn't actually stop the recording.

**Solution:** Use `max_length` parameter and let it auto-stop, or use DTMF gather to detect when user wants to stop:
```python
await call_command(call_control_id, "record_start", {
    "format": "mp3",
    "channels": "single",
    "play_beep": True,
    "max_length": 30  # Auto-stops after 30 seconds
})

# Also start a gather to catch any DTMF press as "stop"
await call_command(call_control_id, "gather", {
    "minimum_digits": 1,
    "maximum_digits": 1,
    "timeout_millis": 30000
})
```

### 4. duration_millis is Always 0 🟡

**Problem:** `call.recording.saved` payload has `duration_millis: 0`.

**Solution:** Calculate from timestamps:
```python
from datetime import datetime

start = datetime.fromisoformat(payload.get("recording_started_at").replace("Z", "+00:00"))
end = datetime.fromisoformat(payload.get("recording_ended_at").replace("Z", "+00:00"))
duration = int((end - start).total_seconds())
```

### 5. Bore Tunnel Ports Change 🟡

**Problem:** Every time you restart bore, you get a new random port.

**Solution:** Always update webhooks after restarting tunnel:
```bash
# Quick one-liner to update both apps
PORT=21342  # Your new port
curl -sX PATCH "https://api.telnyx.com/v2/call_control_applications/2913380337520215187" \
  -H "Authorization: Bearer $TELNYX_API_KEY" -H "Content-Type: application/json" \
  -d "{\"webhook_event_url\": \"http://bore.pub:$PORT/webhooks/voice\"}" | jq .data.webhook_event_url
curl -sX PATCH "https://api.telnyx.com/v2/call_control_applications/2896636986448151587" \
  -H "Authorization: Bearer $TELNYX_API_KEY" -H "Content-Type: application/json" \
  -d "{\"webhook_event_url\": \"http://bore.pub:$PORT/webhooks/voice\"}" | jq .data.webhook_event_url
```

### 6. Bridge Requires connection_id and from Number 🔴

**Problem:** Creating an outbound call for bridge fails with "Invalid value for connection_id".

**Solution:** Pass the Call Control App ID as `connection_id` and a valid PSTN as `from`:
```python
response = await client.post(
    f"{TELNYX_API_URL}/calls",
    headers=telnyx_headers(),
    json={
        "to": "+31685357586",
        "from": os.getenv("TELNYX_FROM_NUMBER"),  # +18203860045
        "connection_id": os.getenv("TELNYX_CONNECTION_ID"),  # 2913380337520215187
        "answering_machine_detection": "disabled"
    }
)
# Then bridge when outbound answers:
await call_command(outbound_call_control_id, "bridge", {
    "call_control_id": original_call_control_id
})
```

**Environment variables needed:**
```bash
export TELNYX_CONNECTION_ID="2913380337520215187"
export TELNYX_FROM_NUMBER="+18203860045"
```

### 7. State Management is Critical 🟡

Track call state to prevent race conditions:
```python
active_calls[call_control_id] = {
    "from": from_number,
    "to": to_number,
    "state": "initiated",
    "recording": False,           # Prevents menu during recording
    "playing_recording": False,   # Prevents menu during playback
    "pending_menu": False,        # Queue menu after current action
    "pending_hangup": False       # Queue hangup after speak
}
```

## File Structure

```
voice-api-demo-local/
├── app.py              # Main FastAPI application (719 lines)
├── recordings/         # Downloaded recordings served via /recordings/{id}.mp3
├── README.md           # This documentation
└── requirements.txt    # Dependencies
```

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `TELNYX_API_KEY` | (required) | Your Telnyx API key |
| `PUBLIC_URL_BASE` | `http://bore.pub:1456` | Your tunnel's public URL |
| `TRANSFER_NUMBER` | `+31685357586` | Number for transfer demo |
| `STREAM_URL` | `wss://...` | WebSocket URL for streaming demo |
| `TELNYX_CONNECTION_ID` | (required for bridge) | Call Control App ID: `2913380337520215187` |
| `TELNYX_FROM_NUMBER` | (required for bridge) | Your Telnyx number: `+18203860045` |

## Webhook Events Handled

| Event | Handler | Notes |
|-------|---------|-------|
| `call.initiated` | Answer call, store state | |
| `call.answered` | Play IVR menu | |
| `call.hangup` | Cleanup state | |
| `call.bridged` | Log bridge success | |
| `call.speak.ended` | Trigger queued actions | Complex state machine |
| `call.gather.ended` | Process DTMF input | |
| `call.recording.saved` | Download, serve, playback | The tricky one! |
| `call.playback.ended` | Return to menu | |
| `conference.participant.joined` | Log participant | |
| `conference.participant.left` | Log departure | |

## API Endpoints (Local Server)

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Health check / status |
| `/webhooks/voice` | POST | Telnyx webhook receiver |
| `/recordings/{filename}` | GET | Serve recording files |
| `/calls` | GET | List active calls |
| `/calls/outbound` | POST | Make outbound call |

## Logs

```bash
# Watch live logs
tail -f /tmp/voice-demo.log

# Filter for specific events
tail -f /tmp/voice-demo.log | grep -E "recording|playback|DTMF|transfer"

# Check for errors
tail -f /tmp/voice-demo.log | grep -E "ERROR|error|4[0-9]{2}|5[0-9]{2}"
```

## Dependencies

```bash
pip install fastapi httpx uvicorn
```

## Edge Compute Version

There's also an Edge Compute version at `~/.openclaw/workspace/projects/voice-api-demo/` but it had deployment issues (Telnyx infra returning 500s on redeploy). This local version is the reliable one.

## Common Issues & Fixes

| Issue | Cause | Fix |
|-------|-------|-----|
| Call rings but doesn't answer | Tunnel died | Restart bore, update webhooks |
| 403 on transfer | Missing `from` number | Use PSTN number as `from` |
| Recording playback silent | S3 URL inaccessible | Download & serve locally |
| 422 on speak | Already speaking | Check call state first |
| No DTMF events | Gather not started | Ensure gather after speak |

## Testing Checklist

- [x] Call answers and plays menu
- [x] Option 1: Records and plays back audio ✅ 2026-04-10
- [x] Option 2: Joins conference ✅ 2026-04-10
- [x] Option 3: Transfers to target number ✅ 2026-04-10
- [x] Option 4: Audio streaming (starts, needs WebSocket server)
- [x] Option 5: Bridge to another number ✅ 2026-04-10
- [x] Option 9: Repeats menu ✅ 2026-04-10
- [x] Option 0: Hangs up cleanly ✅ 2026-04-10

---

*Last verified working: 2026-04-10 17:17 CEST by Shahbot*
*All 5 main features working: Recording, Conference, Transfer, Streaming (partial), Bridge*
*App version: 1.0.0 | ~800 lines of Python*
