# CLIPVANTA — MVP starter

This is the first working foundation for CLIPVANTA: a web interface plus a Python API that accepts a video upload, transcribes it, proposes short moments, and renders vertical clips.

## Important
This is an MVP, not a production-ready public service yet. Video processing is resource-intensive. The API currently keeps job state in memory, so restarting the server loses job history. Before accepting public users/payments, add persistent storage, object storage, authentication, rate limits, and a durable job queue.

## Requirements
- Python 3.10+
- FFmpeg installed and available on PATH
- For transcription: `faster-whisper` (downloads a model the first time; CPU processing can be slow)
- Recommended: 8 GB+ RAM for local testing

## Run locally
1. Install FFmpeg.
2. In a terminal:
   ```bash
   cd backend
   python -m venv .venv
   # Windows: .venv\Scripts\activate
   # macOS/Linux: source .venv/bin/activate
   pip install -r requirements.txt
   uvicorn main:app --reload --host 0.0.0.0 --port 8000
   ```
3. Open `frontend/index.html` in a browser, or serve the frontend:
   ```bash
   cd frontend
   python -m http.server 5500
   ```
   Then visit http://localhost:5500.

The frontend API base defaults to `http://localhost:8000`. Change `API_BASE` in `frontend/app.js` when deploying.

## Current MVP capabilities
- Upload an MP4/MOV video to the API.
- Transcribe audio using faster-whisper.
- Rank transcript windows using simple language heuristics.
- Render up to 8 vertical 9:16 clips using FFmpeg.
- Preview and download generated clips.

## Current limitations
- YouTube URL import is not included in this first build. We'll add it after upload processing is stable, and only for videos the user owns or is authorized to download.
- Moment ranking is a starter heuristic, not a guarantee of virality.
- Reframing currently uses a centered crop. Automatic face/speaker tracking and advanced animated captions are later milestones.
- A long video can take a while to process, especially on a free/low-powered server.
