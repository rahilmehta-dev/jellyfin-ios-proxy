# Jellyfin iOS 6 Proxy

A lightweight Flask app that acts as an iOS 6 Safari compatible frontend for Jellyfin.

## Features
- Browse movies and TV shows with season/episode navigation
- HLS streaming via Jellyfin's built-in NVENC transcoding (no extra FFmpeg needed)
- Quality selector: 320p / 480p / 720p / 1080p / Original
- Audio track switching
- Subtitle toggle (burned-in via Jellyfin)
- Resume playback from where you left off
- Continue Watching & Recently Added sections on the home page
- Search across movies and shows
- Episode thumbnails + plot descriptions
- Session keepalive so streams don't drop mid-video
- Error page with retry link
- Runs on port 6969, systemd service for auto-start on boot

## Requirements
- Python 3 + Flask + requests
- Gunicorn
- Jellyfin running on localhost:8096 with NVENC configured

## Setup

### 1. Install dependencies
```bash
sudo apt install python3-flask python3-requests gunicorn
```

### 2. Clone and configure
```bash
git clone https://github.com/rahilmehta18/jellyfin-ios-proxy
cd jellyfin-ios-proxy
```

Edit `app.py` and set your values at the top:
```python
JELLYFIN_URL = "http://localhost:8096"
JELLYFIN_API_KEY = "your_api_key"
JELLYFIN_USER_ID = "your_user_id"
```

Or set them as environment variables in the systemd service file.

### 3. Install systemd service
```bash
sudo cp jellyfin-ios-proxy.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable jellyfin-ios-proxy
sudo systemctl start jellyfin-ios-proxy
```

### 4. Open in iOS 6 Safari
```
http://<your-server-ip>:6969
```

## Environment Variables
| Variable | Description |
|---|---|
| `JELLYFIN_URL` | Jellyfin server URL (default: http://localhost:8096) |
| `JELLYFIN_API_KEY` | Your Jellyfin API key |
| `JELLYFIN_USER_ID` | Your Jellyfin user ID |
