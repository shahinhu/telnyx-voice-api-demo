"""
Telnyx Voice API Demo Application
Demonstrates ALL major Voice API endpoints:
- Call Control (answer, hangup, transfer, bridge)
- Speak/Gather (TTS, DTMF collection)
- Recording
- Conference/Forking
- Streaming
"""

import os
import json
import logging
from datetime import datetime
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, FileResponse
from fastapi.staticfiles import StaticFiles
import httpx

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

app = FastAPI(title="Telnyx Voice API Demo", version="1.0.0")

# Create recordings directory
RECORDINGS_DIR = Path(__file__).parent / "recordings"
RECORDINGS_DIR.mkdir(exist_ok=True)

# Public URL base for serving recordings (set this to your tunnel URL)
PUBLIC_URL_BASE = os.getenv("PUBLIC_URL_BASE", "http://bore.pub:1456")

# Configuration
TELNYX_API_KEY = os.getenv("TELNYX_API_KEY")
TELNYX_API_URL = "https://api.telnyx.com/v2"

# Demo configuration
TRANSFER_NUMBER = os.getenv("TRANSFER_NUMBER", "+31685357586")  # Shahin's number for testing
# STREAM_URL will be set dynamically based on PUBLIC_URL_BASE (ws:// for http://, wss:// for https://)

# In-memory storage for demo (use Redis/DB in production)
active_calls = {}
conferences = {}


def telnyx_headers():
    """Get headers for Telnyx API requests."""
    return {
        "Authorization": f"Bearer {TELNYX_API_KEY}",
        "Content-Type": "application/json"
    }


async def call_command(call_control_id: str, command: str, payload: dict = None):
    """Execute a call control command."""
    url = f"{TELNYX_API_URL}/calls/{call_control_id}/actions/{command}"
    logger.info(f"📤 API REQUEST: {command} | payload: {json.dumps(payload or {})}")
    async with httpx.AsyncClient() as client:
        response = await client.post(url, headers=telnyx_headers(), json=payload or {})
        response_text = response.text
        logger.info(f"📥 API RESPONSE: {command} | status: {response.status_code} | body: {response_text[:500]}")
        if response.status_code != 200:
            logger.error(f"❌ API ERROR: {command} failed with {response.status_code}: {response_text}")
        return response.json() if response.status_code == 200 else None


# ============================================================================
# WEBHOOK HANDLERS
# ============================================================================

@app.post("/webhooks/voice")
async def voice_webhook(request: Request):
    """Main webhook handler for all voice events."""
    body = await request.json()
    
    event_type = body.get("data", {}).get("event_type", "unknown")
    payload = body.get("data", {}).get("payload", {})
    call_control_id = payload.get("call_control_id")
    
    # Log full payload for key events
    if event_type in ("call.recording.saved", "call.playback.ended", "call.playback.started"):
        logger.info(f"🔍 FULL WEBHOOK {event_type}: {json.dumps(body, indent=2)}")
    
    logger.info(f"📞 Event: {event_type} | Call: {call_control_id}")
    
    # Route to appropriate handler
    handlers = {
        "call.initiated": handle_call_initiated,
        "call.answered": handle_call_answered,
        "call.hangup": handle_call_hangup,
        "call.bridged": handle_call_bridged,
        "call.gather.ended": handle_gather_ended,
        "call.recording.saved": handle_recording_saved,
        "call.speak.ended": handle_speak_ended,
        "conference.participant.joined": handle_conference_joined,
        "conference.participant.left": handle_conference_left,
        "streaming.started": handle_streaming_started,
        "streaming.stopped": handle_streaming_stopped,
        "call.playback.ended": handle_playback_ended,
    }
    
    handler = handlers.get(event_type)
    if handler:
        await handler(payload, call_control_id)
    else:
        logger.info(f"Unhandled event type: {event_type}")
    
    return JSONResponse({"status": "ok"})


# ============================================================================
# CALL CONTROL: Answer, Hangup, Transfer, Bridge
# ============================================================================

async def handle_call_initiated(payload: dict, call_control_id: str):
    """Handle incoming call - ANSWER it."""
    direction = payload.get("direction")
    from_number = payload.get("from")
    to_number = payload.get("to")
    
    logger.info(f"📥 Incoming call from {from_number} to {to_number}")
    
    # Store call info
    active_calls[call_control_id] = {
        "from": from_number,
        "to": to_number,
        "direction": direction,
        "started_at": datetime.now().isoformat(),
        "state": "initiated"
    }
    
    # ANSWER the call
    await call_command(call_control_id, "answer")
    logger.info("✅ Call answered")


async def handle_call_answered(payload: dict, call_control_id: str):
    """Call answered - start the IVR demo flow."""
    if call_control_id in active_calls:
        active_calls[call_control_id]["state"] = "answered"
    
    # Start demo with TTS greeting and gather DTMF
    await speak_and_gather_menu(call_control_id)


async def handle_call_hangup(payload: dict, call_control_id: str):
    """Call ended - cleanup."""
    hangup_cause = payload.get("hangup_cause", "unknown")
    logger.info(f"📴 Call ended: {hangup_cause}")
    
    # Cleanup
    if call_control_id in active_calls:
        del active_calls[call_control_id]


async def handle_call_bridged(payload: dict, call_control_id: str):
    """Call successfully bridged to another party."""
    logger.info("🔗 Call bridged successfully")
    if call_control_id in active_calls:
        active_calls[call_control_id]["state"] = "bridged"


# ============================================================================
# SPEAK/GATHER: TTS and DTMF Collection
# ============================================================================

async def speak_and_gather_menu(call_control_id: str):
    """Play IVR menu with TTS and collect DTMF input."""
    
    menu_text = """
    Welcome to the Telnyx Voice API Demo.
    Press 1 to hear a recording demo.
    Press 2 to join a conference.
    Press 3 to test call transfer.
    Press 4 to start audio streaming.
    Press 5 to bridge this call.
    Press 9 to repeat this menu.
    Press 0 to hang up.
    """
    
    # SPEAK with GATHER (collect DTMF)
    await call_command(call_control_id, "gather_using_speak", {
        "payload": menu_text,
        "voice": "female",
        "language": "en-US",
        "minimum_digits": 1,
        "maximum_digits": 1,
        "timeout_millis": 10000,
        "inter_digit_timeout_millis": 5000,
        "valid_digits": "0123459"
    })
    
    logger.info("🎤 Playing IVR menu with DTMF gather")


async def handle_gather_ended(payload: dict, call_control_id: str):
    """Handle DTMF input from user."""
    digits = payload.get("digits", "")
    status = payload.get("status")
    
    logger.info(f"🔢 DTMF received: {digits} (status: {status})")
    
    # Check if we're currently recording - any DTMF stops it
    call_info = active_calls.get(call_control_id, {})
    if call_info.get("recording"):
        logger.info("⏹️ DTMF received while recording - stopping recording")
        # Note: record_stop API has a bug and doesn't actually stop, but we try anyway
        # The recording will actually stop when we hang up or it hits max_length
        await call_command(call_control_id, "record_stop", {})
        # Don't process as menu selection - wait for recording.saved webhook
        return
    
    # Check if we're streaming - any DTMF stops it
    if call_info.get("streaming"):
        logger.info("⏹️ DTMF received while streaming - stopping stream")
        await call_command(call_control_id, "streaming_stop", {})
        active_calls[call_control_id]["streaming"] = False
        # Return to menu
        await call_command(call_control_id, "speak", {
            "payload": "Streaming stopped. Returning to main menu.",
            "voice": "female",
            "language": "en-US"
        })
        if call_control_id in active_calls:
            active_calls[call_control_id]["pending_menu"] = True
        return
    
    if status == "valid" and digits:
        await process_menu_selection(call_control_id, digits)
    else:
        # No input or timeout - repeat menu
        await call_command(call_control_id, "speak", {
            "payload": "I didn't catch that. Let me repeat the menu.",
            "voice": "female",
            "language": "en-US"
        })
        await speak_and_gather_menu(call_control_id)


async def process_menu_selection(call_control_id: str, digit: str):
    """Process user's menu selection."""
    
    if digit == "1":
        # RECORDING demo
        await start_recording_demo(call_control_id)
    
    elif digit == "2":
        # CONFERENCE demo
        await start_conference_demo(call_control_id)
    
    elif digit == "3":
        # TRANSFER demo
        await start_transfer_demo(call_control_id)
    
    elif digit == "4":
        # STREAMING demo
        await start_streaming_demo(call_control_id)
    
    elif digit == "5":
        # BRIDGE demo
        await start_bridge_demo(call_control_id)
    
    elif digit == "9":
        # Repeat menu
        await speak_and_gather_menu(call_control_id)
    
    elif digit == "0":
        # HANGUP
        await call_command(call_control_id, "speak", {
            "payload": "Thank you for trying the Telnyx Voice API demo. Goodbye!",
            "voice": "female",
            "language": "en-US"
        })
        # Hangup after speak ends (handled in speak.ended)
        if call_control_id in active_calls:
            active_calls[call_control_id]["pending_hangup"] = True


async def handle_speak_ended(payload: dict, call_control_id: str):
    """Handle speak completion."""
    call_info = active_calls.get(call_control_id, {})
    
    # Don't do anything if we're recording — wait for recording.saved
    if call_info.get("recording"):
        logger.info("🔇 Speak ended, but recording in progress - ignoring")
        return
    
    # Check if we need to play back a recording
    pending_url = call_info.get("pending_playback_url")
    if pending_url:
        active_calls[call_control_id]["pending_playback_url"] = None
        active_calls[call_control_id]["playing_recording"] = True
        
        # Small delay to ensure S3 file is fully available
        import asyncio
        await asyncio.sleep(2)
        
        await call_command(call_control_id, "playback_start", {
            "audio_url": pending_url
        })
        logger.info(f"▶️ Playing back recording: {pending_url}")
        return
    
    # Don't do anything if we're playing back recording — wait for playback.ended
    if call_info.get("playing_recording"):
        logger.info("🔇 Speak ended, but playback in progress - ignoring")
        return
    
    if call_info.get("pending_hangup"):
        await call_command(call_control_id, "hangup")
    
    elif call_info.get("pending_menu"):
        active_calls[call_control_id]["pending_menu"] = False
        await speak_and_gather_menu(call_control_id)


# ============================================================================
# RECORDING
# ============================================================================

async def start_recording_demo(call_control_id: str):
    """Demonstrate call recording with DTMF to stop."""
    
    # Mark as recording BEFORE speak (so speak.ended doesn't trigger menu)
    if call_control_id in active_calls:
        active_calls[call_control_id]["recording"] = True
        active_calls[call_control_id]["pending_menu"] = False
    
    # Announce recording - user presses any key to stop
    await call_command(call_control_id, "speak", {
        "payload": "Starting recording demo. Please speak after the beep. Press any key when finished, or hang up.",
        "voice": "female",
        "language": "en-US"
    })
    
    # Start recording with max duration (will also stop on DTMF or hangup)
    await call_command(call_control_id, "record_start", {
        "format": "mp3",
        "channels": "single",
        "play_beep": True,
        "max_length": 30  # Max 30 seconds
    })
    
    logger.info("🎙️ Recording started - will stop on DTMF, hangup, or 30s max")
    
    # Start a gather to listen for any key press to stop recording
    await call_command(call_control_id, "gather", {
        "minimum_digits": 1,
        "maximum_digits": 1,
        "timeout_millis": 30000,  # 30 second timeout
        "valid_digits": "0123456789*#"
    })
    
    logger.info("👂 Gather started - any DTMF will trigger recording stop")


async def handle_recording_saved(payload: dict, call_control_id: str):
    """Handle recording completion - download and re-serve locally."""
    # Log FULL payload for debugging
    logger.info(f"🔍 RECORDING SAVED FULL PAYLOAD: {json.dumps(payload, indent=2)}")
    
    recording_url = payload.get("recording_urls", {}).get("mp3")
    recording_id = payload.get("recording_id", "unknown")
    
    # Calculate duration from ISO timestamps
    from datetime import datetime
    duration = 0
    try:
        start = payload.get("recording_started_at")
        end = payload.get("recording_ended_at")
        if start and end:
            start_dt = datetime.fromisoformat(start.replace("Z", "+00:00"))
            end_dt = datetime.fromisoformat(end.replace("Z", "+00:00"))
            duration = (end_dt - start_dt).total_seconds()
    except Exception as e:
        logger.warning(f"Could not parse duration: {e}")
    
    logger.info(f"💾 Recording saved: URL={recording_url[:80] if recording_url else 'NONE'}... duration={duration}s")
    
    # Download the recording locally so we can serve it via our tunnel
    local_playback_url = None
    if recording_url:
        try:
            local_filename = f"{recording_id}.mp3"
            local_path = RECORDINGS_DIR / local_filename
            
            async with httpx.AsyncClient() as client:
                resp = await client.get(recording_url, timeout=30)
                if resp.status_code == 200:
                    local_path.write_bytes(resp.content)
                    local_playback_url = f"{PUBLIC_URL_BASE}/recordings/{local_filename}"
                    logger.info(f"📥 Downloaded recording to {local_path}, serving at {local_playback_url}")
                else:
                    logger.error(f"❌ Failed to download recording: {resp.status_code}")
        except Exception as e:
            logger.error(f"❌ Failed to download recording: {e}")
    
    # Clear recording flag, store local URL for playback after speak ends
    if call_control_id in active_calls:
        active_calls[call_control_id]["recording"] = False
        active_calls[call_control_id]["pending_playback_url"] = local_playback_url
        active_calls[call_control_id]["pending_menu"] = False
    
    # Announce playback - actual playback happens in speak.ended handler
    if local_playback_url:
        await call_command(call_control_id, "speak", {
            "payload": f"Recording saved. {int(duration)} seconds. Playing it back now.",
            "voice": "female",
            "language": "en-US"
        })
    else:
        await call_command(call_control_id, "speak", {
            "payload": f"Recording saved but could not be retrieved for playback. Duration was {int(duration)} seconds.",
            "voice": "female",
            "language": "en-US"
        })
        if call_control_id in active_calls:
            active_calls[call_control_id]["pending_menu"] = True


async def handle_playback_ended(payload: dict, call_control_id: str):
    """Handle playback completion - return to menu."""
    status = payload.get("status")
    logger.info(f"⏹️ Playback ended - status: {status}, payload: {payload}")
    
    if call_control_id in active_calls:
        active_calls[call_control_id]["playing_recording"] = False
    
    # Now return to menu
    await call_command(call_control_id, "speak", {
        "payload": "Returning to main menu.",
        "voice": "female",
        "language": "en-US"
    })
    
    if call_control_id in active_calls:
        active_calls[call_control_id]["pending_menu"] = True


# ============================================================================
# CONFERENCE / FORKING
# ============================================================================

DEMO_CONFERENCE_ID = "demo-conference"

async def start_conference_demo(call_control_id: str):
    """Join caller to a demo conference."""
    
    await call_command(call_control_id, "speak", {
        "payload": "Joining you to the demo conference room. Other callers who press 2 will join you.",
        "voice": "female",
        "language": "en-US"
    })
    
    # Create conference and join via POST /v2/conferences
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{TELNYX_API_URL}/conferences",
            headers=telnyx_headers(),
            json={
                "name": DEMO_CONFERENCE_ID,
                "call_control_id": call_control_id,
                "beep_enabled": "always",
                "start_conference_on_create": True,
                "duration_minutes": 30
            }
        )
        
        if response.status_code == 200:
            conf_data = response.json().get("data", {})
            conference_id = conf_data.get("id")
            logger.info(f"📢 Created/joined conference: {conference_id}")
            
            if call_control_id in active_calls:
                active_calls[call_control_id]["conference_id"] = conference_id
        else:
            logger.error(f"Conference failed: {response.status_code} - {response.text}")
            await call_command(call_control_id, "speak", {
                "payload": "Sorry, conference demo failed. Returning to menu.",
                "voice": "female",
                "language": "en-US"
            })
            if call_control_id in active_calls:
                active_calls[call_control_id]["pending_menu"] = True


async def handle_conference_joined(payload: dict, call_control_id: str):
    """Participant joined conference."""
    conference_id = payload.get("conference_id")
    participant_count = payload.get("participant_count", 1)
    
    logger.info(f"👥 Conference {conference_id}: participant joined (total: {participant_count})")
    
    if call_control_id in active_calls:
        active_calls[call_control_id]["state"] = "in_conference"
        active_calls[call_control_id]["conference_id"] = conference_id


async def handle_conference_left(payload: dict, call_control_id: str):
    """Participant left conference."""
    conference_id = payload.get("conference_id")
    logger.info(f"👋 Left conference: {conference_id}")
    
    # Return to menu
    if call_control_id in active_calls:
        active_calls[call_control_id]["state"] = "answered"
        await speak_and_gather_menu(call_control_id)


# ============================================================================
# TRANSFER
# ============================================================================

async def start_transfer_demo(call_control_id: str):
    """Demonstrate call transfer."""
    
    await call_command(call_control_id, "speak", {
        "payload": f"Transferring your call. Please hold.",
        "voice": "female",
        "language": "en-US"
    })
    
    # Use the demo phone number as caller ID (SIP URIs won't work as from)
    from_number = "+18203860045"  # Our PSTN number for caller ID
    
    # Cold transfer (blind transfer)
    await call_command(call_control_id, "transfer", {
        "to": TRANSFER_NUMBER,
        "from": from_number,
        "timeout_secs": 30,
        "custom_headers": [
            {"name": "X-Demo-Transfer", "value": "true"}
        ]
    })
    
    logger.info(f"📲 Transferring to {TRANSFER_NUMBER} from {from_number}")


# ============================================================================
# BRIDGE
# ============================================================================

async def start_bridge_demo(call_control_id: str):
    """Demonstrate call bridging (connects two call legs)."""
    
    await call_command(call_control_id, "speak", {
        "payload": "Initiating bridge demo. I will dial another number and connect you.",
        "voice": "female",
        "language": "en-US"
    })
    
    # First, dial out to create second leg
    # The bridge happens when the outbound call answers
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{TELNYX_API_URL}/calls",
            headers=telnyx_headers(),
            json={
                "to": TRANSFER_NUMBER,
                "from": os.getenv("TELNYX_FROM_NUMBER"),
                "connection_id": os.getenv("TELNYX_CONNECTION_ID"),
                "answering_machine_detection": "disabled",
                "custom_headers": [
                    {"name": "X-Bridge-To", "value": call_control_id}
                ]
            }
        )
        
        if response.status_code == 200:
            outbound_call = response.json().get("data", {})
            outbound_call_control_id = outbound_call.get("call_control_id")
            
            # Store bridge relationship
            if call_control_id in active_calls:
                active_calls[call_control_id]["bridge_target"] = outbound_call_control_id
            
            logger.info(f"🔗 Outbound leg created: {outbound_call_control_id}")
        else:
            logger.error(f"Failed to create outbound call: {response.text}")
            await call_command(call_control_id, "speak", {
                "payload": "Sorry, bridge demo failed. Returning to menu.",
                "voice": "female",
                "language": "en-US"
            })
            if call_control_id in active_calls:
                active_calls[call_control_id]["pending_menu"] = True


# ============================================================================
# STREAMING (Real-time audio streaming)
# ============================================================================

async def start_streaming_demo(call_control_id: str):
    """Demonstrate real-time audio streaming."""
    
    # Build WebSocket URL from our public URL
    # http://bore.pub:1234 -> ws://bore.pub:1234/stream
    stream_url = PUBLIC_URL_BASE.replace("http://", "ws://").replace("https://", "wss://") + "/stream"
    
    await call_command(call_control_id, "speak", {
        "payload": "Starting audio streaming. Speak now and your voice will be streamed to our server. Press any key to stop.",
        "voice": "female",
        "language": "en-US"
    })
    
    # Start streaming to our WebSocket endpoint
    await call_command(call_control_id, "streaming_start", {
        "stream_url": stream_url,
        "stream_track": "inbound_track",  # Just the caller's voice
        "enable_dialogflow": False
    })
    
    logger.info(f"📡 Streaming started to {stream_url}")
    
    if call_control_id in active_calls:
        active_calls[call_control_id]["streaming"] = True
    
    # Start gather to let user stop streaming with any key
    await call_command(call_control_id, "gather", {
        "minimum_digits": 1,
        "maximum_digits": 1,
        "timeout_millis": 30000
    })


async def handle_streaming_started(payload: dict, call_control_id: str):
    """Streaming has started."""
    stream_url = payload.get("stream_url")
    logger.info(f"📡 Streaming active: {stream_url}")
    
    # Let it stream for 15 seconds then stop
    await call_command(call_control_id, "speak", {
        "payload": "Streaming is now active. It will automatically stop in 15 seconds.",
        "voice": "female",
        "language": "en-US"
    })


async def handle_streaming_stopped(payload: dict, call_control_id: str):
    """Streaming has stopped."""
    logger.info("📡 Streaming stopped")
    
    if call_control_id in active_calls:
        active_calls[call_control_id]["streaming"] = False
        active_calls[call_control_id]["pending_menu"] = True
    
    await call_command(call_control_id, "speak", {
        "payload": "Streaming ended. Returning to main menu.",
        "voice": "female",
        "language": "en-US"
    })


# ============================================================================
# UTILITY ENDPOINTS
# ============================================================================

@app.get("/recordings/{filename}")
async def serve_recording(filename: str):
    """Serve a recording file."""
    file_path = RECORDINGS_DIR / filename
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Recording not found")
    return FileResponse(file_path, media_type="audio/mpeg")


@app.get("/")
async def root():
    """Health check."""
    return {
        "app": "Telnyx Voice API Demo",
        "status": "running",
        "active_calls": len(active_calls),
        "features": [
            "Call Control (answer, hangup, transfer, bridge)",
            "Speak/Gather (TTS, DTMF)",
            "Recording",
            "Conference",
            "Streaming"
        ]
    }


@app.get("/calls")
async def list_calls():
    """List active calls."""
    return {"active_calls": active_calls}


@app.post("/calls/outbound")
async def make_outbound_call(request: Request):
    """Make an outbound call (for testing)."""
    body = await request.json()
    to_number = body.get("to")
    
    if not to_number:
        raise HTTPException(status_code=400, detail="'to' number required")
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{TELNYX_API_URL}/calls",
            headers=telnyx_headers(),
            json={
                "to": to_number,
                "from": os.getenv("TELNYX_FROM_NUMBER"),
                "connection_id": os.getenv("TELNYX_CONNECTION_ID"),
                "webhook_url": os.getenv("WEBHOOK_URL", "http://localhost:8000/webhooks/voice")
            }
        )
        return response.json()


@app.post("/conference/{conference_id}/speak")
async def speak_to_conference(conference_id: str, request: Request):
    """Speak a message to all conference participants."""
    body = await request.json()
    message = body.get("message", "This is a conference announcement.")
    
    async with httpx.AsyncClient() as client:
        response = await client.post(
            f"{TELNYX_API_URL}/conferences/{conference_id}/actions/speak",
            headers=telnyx_headers(),
            json={
                "payload": message,
                "voice": "female",
                "language": "en-US"
            }
        )
        return response.json()


# ============================================================================
# WEBSOCKET STREAMING ENDPOINT
# ============================================================================

@app.websocket("/stream")
async def websocket_stream(websocket: WebSocket):
    """
    WebSocket endpoint for receiving Telnyx media streams.
    Telnyx sends RTP audio packets as binary frames.
    """
    await websocket.accept()
    logger.info("🎧 WebSocket stream connected")
    
    frame_count = 0
    total_bytes = 0
    
    try:
        while True:
            # Receive data (can be text for control messages or bytes for audio)
            data = await websocket.receive()
            
            if "text" in data:
                # Control message (JSON)
                message = json.loads(data["text"])
                event = message.get("event")
                
                if event == "start":
                    stream_id = message.get("stream_id")
                    logger.info(f"📡 Stream started: {stream_id}")
                    logger.info(f"   Media format: {message.get('media', {})}")
                
                elif event == "media":
                    # Audio chunk (base64 encoded in text mode)
                    payload = message.get("media", {}).get("payload")
                    if payload:
                        import base64
                        audio_bytes = base64.b64decode(payload)
                        frame_count += 1
                        total_bytes += len(audio_bytes)
                        if frame_count % 100 == 0:
                            logger.info(f"🎵 Received {frame_count} frames ({total_bytes} bytes)")
                
                elif event == "stop":
                    logger.info(f"⏹️ Stream stopped. Total: {frame_count} frames, {total_bytes} bytes")
                    break
                
                else:
                    logger.info(f"📨 Stream event: {event}")
            
            elif "bytes" in data:
                # Binary audio data
                audio_bytes = data["bytes"]
                frame_count += 1
                total_bytes += len(audio_bytes)
                if frame_count % 100 == 0:
                    logger.info(f"🎵 Received {frame_count} binary frames ({total_bytes} bytes)")
    
    except WebSocketDisconnect:
        logger.info(f"🔌 WebSocket disconnected. Total: {frame_count} frames, {total_bytes} bytes")
    except Exception as e:
        logger.error(f"❌ WebSocket error: {e}")
    finally:
        logger.info("🎧 WebSocket stream ended")


# ============================================================================
# MAIN
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    
    if not TELNYX_API_KEY:
        logger.error("❌ TELNYX_API_KEY not set!")
        exit(1)
    
    logger.info("🚀 Starting Telnyx Voice API Demo...")
    uvicorn.run(app, host="0.0.0.0", port=8000)
