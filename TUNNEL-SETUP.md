# Tunnel Setup for SENG-74 Voice Demo

## Current Status
- **ngrok:** Installed (`/opt/homebrew/bin/ngrok`) but NOT authenticated
- **cloudflared:** Installed (`/opt/homebrew/bin/cloudflared`) but NOT authenticated
- **bore:** Works but unreliable (random ports, drops connections)

---

## Option 1: ngrok (Recommended - 2 minutes)

### One-time Setup
```bash
# 1. Get free auth token from https://dashboard.ngrok.com/get-started/your-authtoken
# 2. Add it:
ngrok config add-authtoken YOUR_TOKEN_HERE
```

### Start Tunnel (stable URL with paid plan, random with free)
```bash
ngrok http 8074
# Copy the https://xxxx.ngrok.io URL
```

### Free tier limitations:
- Random URL each restart (but stable while running)
- 1 tunnel at a time
- Works fine for demos

---

## Option 2: Cloudflare Tunnel (Best - permanent URL)

### One-time Setup
```bash
# 1. Login (opens browser)
cloudflared tunnel login

# 2. Create tunnel
cloudflared tunnel create voice-demo

# 3. Create DNS record (needs domain in Cloudflare)
cloudflared tunnel route dns voice-demo voice-demo.yourdomain.com

# 4. Create config
cat > ~/.cloudflared/config.yml << 'EOF'
tunnel: voice-demo
credentials-file: /Users/shahin/.cloudflared/<TUNNEL_ID>.json

ingress:
  - hostname: voice-demo.yourdomain.com
    service: http://localhost:8074
  - service: http_status:404
EOF
```

### Start Tunnel
```bash
cloudflared tunnel run voice-demo
# URL: https://voice-demo.yourdomain.com (permanent!)
```

---

## Option 3: Deploy to Fly.io (Always on - no tunnel needed)

### One-time Setup
```bash
# 1. Install
brew install flyctl

# 2. Login
flyctl auth login

# 3. Create Dockerfile
cat > ~/.openclaw/workspace/projects/voice-api-demo-local/Dockerfile << 'EOF'
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY app.py .
RUN mkdir -p recordings
EXPOSE 8080
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]
EOF

# 4. Create fly.toml
cat > ~/.openclaw/workspace/projects/voice-api-demo-local/fly.toml << 'EOF'
app = "telnyx-voice-demo"
primary_region = "ams"

[env]
  PUBLIC_URL_BASE = "https://telnyx-voice-demo.fly.dev"
  TELNYX_CONNECTION_ID = "2913380337520215187"
  TELNYX_FROM_NUMBER = "+18203860045"
  TRANSFER_NUMBER = "+31685357586"

[http_service]
  internal_port = 8080
  force_https = true
  auto_stop_machines = false
  auto_start_machines = true
  min_machines_running = 1
EOF

# 5. Set secrets
cd ~/.openclaw/workspace/projects/voice-api-demo-local
flyctl secrets set TELNYX_API_KEY=$TELNYX_API_KEY

# 6. Deploy
flyctl deploy
```

### URL
`https://telnyx-voice-demo.fly.dev` (permanent, always on)

---

## Quick Decision

| If you want... | Use |
|----------------|-----|
| Working in 2 min, demo today | ngrok |
| Permanent URL, own domain | Cloudflare Tunnel |
| Always running, no babysitting | Fly.io |
| Free + no signup | bore (current, unreliable) |

---

## After Tunnel is Up

Update webhooks ONCE (with permanent URL):
```bash
URL="https://YOUR-PERMANENT-URL"

curl -sX PATCH "https://api.telnyx.com/v2/call_control_applications/2913380337520215187" \
  -H "Authorization: Bearer $TELNYX_API_KEY" -H "Content-Type: application/json" \
  -d "{\"webhook_event_url\": \"$URL/webhooks/voice\"}"

curl -sX PATCH "https://api.telnyx.com/v2/call_control_applications/2896636986448151587" \
  -H "Authorization: Bearer $TELNYX_API_KEY" -H "Content-Type: application/json" \
  -d "{\"webhook_event_url\": \"$URL/webhooks/voice\"}"
```

Then you never touch webhooks again.

---

## Shahbot Instructions

When Shahin says "demo SENG-74":

1. **Check if ngrok is configured:**
   ```bash
   ngrok config check
   ```

2. **If yes:** Use ngrok flow
3. **If no:** Fall back to bore, warn Shahin it might drop

4. **Long term:** Push for Fly.io deployment = zero setup on demo day
