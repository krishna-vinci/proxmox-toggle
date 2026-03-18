# Proxmox QR Toggle Webhook

This webhook toggles a Proxmox VM:
- first scan starts the VM
- second scan stops the VM

## 1) Configure env vars

```bash
cp .env.example .env
```

Edit `.env` with your real token secret and webhook key.

## 2) Run with Docker (recommended)

```bash
docker compose up -d --build
```

Check logs:

```bash
docker compose logs -f
```

Stop:

```bash
docker compose down
```

## 3) Run without Docker (optional)

```bash
set -a
source .env
set +a
python3 proxmox_toggle.py
```

## 4) Test endpoint

```bash
curl "http://127.0.0.1:8787/toggle?key=YOUR_WEBHOOK_KEY"
```

## 5) QR code URL

Use this URL in your QR code:

```text
http://YOUR_WEBHOOK_HOST:8787/toggle?key=YOUR_WEBHOOK_KEY
```

If your phone and webhook host are on the same Wi-Fi/LAN, use its LAN IP.
