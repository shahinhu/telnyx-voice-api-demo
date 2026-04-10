# Critical Fixes Applied - DO NOT LOSE THIS

These fixes took hours to figure out. Apply them if rebuilding from scratch.

---

## Fix 1: Recording Playback (THE BIG ONE)

**Problem:** `call.recording.saved` returns S3 signed URLs. When you call `playback_start` with that URL, Telnyx returns `file_not_found` or plays nothing.

**Root cause:** Telnyx media servers get 403 Forbidden when accessing S3 signed URLs.

**Solution:** Download recording locally, serve via your own public URL.

```python
# In handle_recording_saved():

async def handle_recording_saved(payload: dict, call_control_id: str):
    recording_url = payload.get("recording_urls", {}).get("mp3")
    
    # 1. Generate local filename
    recording_id = payload.get("recording_id", "unknown")
    local_filename = f"{recording_id}.mp3"
    local_path = RECORDINGS_DIR / local_filename
    
    # 2. DOWNLOAD from S3 (this works from our server)
    async with httpx.AsyncClient() as client:
        resp = await client.get(recording_url, timeout=30)
        if resp.status_code == 200:
            local_path.write_bytes(resp.content)
    
    # 3. BUILD OUR OWN URL (Telnyx CAN access this)
    local_url = f"{PUBLIC_URL_BASE}/recordings/{local_filename}"
    
    # 4. Playback using OUR URL
    await call_command(call_control_id, "playback_start", {
        "audio_url": local_url
    })
```

**Also need:** Static file serving route:
```python
from fastapi.staticfiles import StaticFiles
app.mount("/recordings", StaticFiles(directory=str(RECORDINGS_DIR)), name="recordings")
```

**Environment variable:**
```bash
export PUBLIC_URL_BASE="http://your-tunnel-url"
```

---

## Fix 2: Transfer Requires `from` Number

**Problem:** Transfer returns 403 "Caller Origination Number is Invalid"

**Root cause:** If call came via SIP, the `to` field is a SIP URI which can't be used as caller ID.

**Solution:** Always hardcode your PSTN number as `from`:

```python
async def start_transfer_demo(call_control_id: str):
    await call_command(call_control_id, "transfer", {
        "to": TRANSFER_NUMBER,           # Where to transfer
        "from": "+18203860045",          # MUST be your Telnyx PSTN number
        "timeout_secs": 30
    })
```

**NOT this:**
```python
# WRONG - SIP URI fails as caller ID
"from": active_calls[call_control_id].get("to")  # Could be SIP URI!
```

---

## Fix 3: Bridge Requires connection_id

**Problem:** Creating outbound call for bridge returns "Invalid value for connection_id"

**Root cause:** `os.getenv("TELNYX_CONNECTION_ID")` returns `None` if not set.

**Solution:** Set environment variables before starting server:

```bash
export TELNYX_CONNECTION_ID="2913380337520215187"
export TELNYX_FROM_NUMBER="+18203860045"
```

**Code:**
```python
async def start_bridge_demo(call_control_id: str):
    # Create outbound call
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{TELNYX_API_URL}/calls",
            headers=telnyx_headers(),
            json={
                "to": TRANSFER_NUMBER,
                "from": os.getenv("TELNYX_FROM_NUMBER"),      # Required!
                "connection_id": os.getenv("TELNYX_CONNECTION_ID"),  # Required!
                "answering_machine_detection": "disabled"
            }
        )
    
    # When outbound answers, bridge it
    # (handled in call.answered event for outbound calls)
```

---

## Fix 4: State Management for Recording

**Problem:** After recording saves, `speak.ended` triggers menu which interrupts playback.

**Solution:** Track state flags:

```python
active_calls[call_control_id] = {
    "recording": False,          # True while recording
    "playing_recording": False,  # True while playing back
    "pending_menu": False,       # Queue menu for after current action
}

# In speak.ended handler:
async def handle_speak_ended(payload: dict, call_control_id: str):
    call_info = active_calls.get(call_control_id, {})
    
    # DON'T play menu if recording or playing back
    if call_info.get("recording") or call_info.get("playing_recording"):
        return
    
    # Play menu otherwise
    await speak_and_gather_menu(call_control_id)
```

---

## Fix 5: record_stop Unreliable

**Problem:** Calling `record_stop` API often doesn't actually stop recording.

**Solution:** Use DTMF gather to detect user input, then stop:

```python
# Start recording AND gather simultaneously
await call_command(call_control_id, "record_start", {
    "format": "mp3",
    "channels": "single",
    "play_beep": True
})

await call_command(call_control_id, "gather", {
    "minimum_digits": 1,
    "maximum_digits": 1, 
    "timeout_millis": 30000,
    "valid_digits": "0123456789*#"
})

# In gather.ended handler - stop recording
async def handle_gather_ended(payload: dict, call_control_id: str):
    call_info = active_calls.get(call_control_id, {})
    if call_info.get("recording"):
        await call_command(call_control_id, "record_stop", {})
        call_info["recording"] = False
```

---

## Fix 6: duration_millis is Always 0

**Problem:** Webhook returns `duration_millis: 0`

**Solution:** Calculate from timestamps:

```python
from datetime import datetime

start_str = payload.get("recording_started_at", "")
end_str = payload.get("recording_ended_at", "")

if start_str and end_str:
    start = datetime.fromisoformat(start_str.replace("Z", "+00:00"))
    end = datetime.fromisoformat(end_str.replace("Z", "+00:00"))
    duration = int((end - start).total_seconds())
else:
    duration = 0
```

---

## Environment Variables Checklist

```bash
# Required for all features
export TELNYX_API_KEY="your-api-key"

# Required for recording playback
export PUBLIC_URL_BASE="http://your-tunnel:port"

# Required for bridge
export TELNYX_CONNECTION_ID="2913380337520215187"
export TELNYX_FROM_NUMBER="+18203860045"

# Optional (has defaults)
export TRANSFER_NUMBER="+31685357586"
```

---

## Quick Verification

After starting, test each feature:

1. **Recording:** Press 1, speak, should hear playback
2. **Conference:** Press 2, should join room
3. **Transfer:** Press 3, should ring Shahin's mobile
4. **Streaming:** Press 4, announces streaming (needs WebSocket server)
5. **Bridge:** Press 5, should dial Shahin's mobile and connect both calls

If any fail, check:
1. Environment variables set?
2. Tunnel alive? (`curl -s $PUBLIC_URL_BASE/`)
3. Webhooks updated to current tunnel URL?

---

## Connection IDs (Don't Forget)

| Resource | ID |
|----------|-----|
| SENG-74 App | `2913380337520215187` |
| shahbot-voice App | `2896636986448151587` |
| Phone | `+18203860045` |
| SIP | `clawdbot@shahbot-41c0a1a1.sip.telnyx.com` |

---

*Documented 2026-04-10 after 4+ hours of debugging. DO NOT LOSE.*
