# SENG-74 Voice Demo - Quick Start for Shahbot

**When Shahin says "demo SENG-74" or "voice demo" — run these commands immediately:**

## 1. Start Tunnel (10 seconds)
```bash
pkill -f bore 2>/dev/null
bore local 8074 --to bore.pub &
sleep 3
```
**Grab the port from output** (e.g., `listening at bore.pub:33385`)

## 2. Update Webhooks (5 seconds)
```bash
PORT=33385  # ← CHANGE THIS to your actual port

curl -sX PATCH "https://api.telnyx.com/v2/call_control_applications/2913380337520215187" \
  -H "Authorization: Bearer $TELNYX_API_KEY" -H "Content-Type: application/json" \
  -d "{\"webhook_event_url\": \"http://bore.pub:$PORT/webhooks/voice\"}" | jq -r '.data.webhook_event_url'

curl -sX PATCH "https://api.telnyx.com/v2/call_control_applications/2896636986448151587" \
  -H "Authorization: Bearer $TELNYX_API_KEY" -H "Content-Type: application/json" \
  -d "{\"webhook_event_url\": \"http://bore.pub:$PORT/webhooks/voice\"}" | jq -r '.data.webhook_event_url'
```

## 3. Start Server (5 seconds)
```bash
cd ~/.openclaw/workspace/projects/voice-api-demo-local
pkill -f "uvicorn.*8074" 2>/dev/null

export PUBLIC_URL_BASE="http://bore.pub:$PORT"
export TELNYX_CONNECTION_ID="2913380337520215187"
export TELNYX_FROM_NUMBER="+18203860045"
export TRANSFER_NUMBER="+31685357586"  # Shahin's mobile

nohup uvicorn app:app --host 0.0.0.0 --port 8074 > /tmp/voice-demo.log 2>&1 &
sleep 2
curl -s http://localhost:8074/ | jq -r '.status'
```

## 4. Verify (5 seconds)
```bash
curl -s http://bore.pub:$PORT/ | jq -r '.status'
# Should return: running
```

## 5. Call & Demo
**Phone:** +1 820-386-0045
**SIP:** clawdbot@shahbot-41c0a1a1.sip.telnyx.com

| Press | Feature |
|-------|---------|
| 1 | Recording + Playback |
| 2 | Conference |
| 3 | Transfer (to Shahin's mobile) |
| 4 | Streaming |
| 5 | Bridge (dials Shahin's mobile) |
| 9 | Repeat menu |
| 0 | Hang up |

## One-Liner (Copy-Paste Ready)

```bash
# All-in-one startup
pkill -f bore 2>/dev/null; pkill -f "uvicorn.*8074" 2>/dev/null; sleep 1
bore local 8074 --to bore.pub 2>&1 | tee /tmp/bore.log &
sleep 4
PORT=$(grep -oP 'bore\.pub:\K\d+' /tmp/bore.log | head -1)
echo "Tunnel port: $PORT"
curl -sX PATCH "https://api.telnyx.com/v2/call_control_applications/2913380337520215187" -H "Authorization: Bearer $TELNYX_API_KEY" -H "Content-Type: application/json" -d "{\"webhook_event_url\": \"http://bore.pub:$PORT/webhooks/voice\"}" | jq -r '.data.webhook_event_url'
curl -sX PATCH "https://api.telnyx.com/v2/call_control_applications/2896636986448151587" -H "Authorization: Bearer $TELNYX_API_KEY" -H "Content-Type: application/json" -d "{\"webhook_event_url\": \"http://bore.pub:$PORT/webhooks/voice\"}" | jq -r '.data.webhook_event_url'
cd ~/.openclaw/workspace/projects/voice-api-demo-local
PUBLIC_URL_BASE="http://bore.pub:$PORT" TELNYX_CONNECTION_ID="2913380337520215187" TELNYX_FROM_NUMBER="+18203860045" TRANSFER_NUMBER="+31685357586" nohup uvicorn app:app --host 0.0.0.0 --port 8074 > /tmp/voice-demo.log 2>&1 &
sleep 2 && curl -s http://bore.pub:$PORT/ | jq '.status'
```

## Troubleshooting

| Problem | Fix |
|---------|-----|
| Call rings but no answer | Tunnel died → restart bore, update webhooks |
| "Bridge demo failed" | Missing env vars → check TELNYX_CONNECTION_ID |
| Recording doesn't play back | Server restarted without PUBLIC_URL_BASE |
| Transfer fails | Wrong TELNYX_FROM_NUMBER |

## Watch Logs
```bash
tail -f /tmp/voice-demo.log | grep -E "DTMF|recording|transfer|bridge|ERROR"
```

## GitHub
https://github.com/shahinhu/telnyx-voice-api-demo
