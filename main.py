import os
import re
import uuid
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Dict, Any, List

from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from faster_whisper import WhisperModel

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
UPLOADS = DATA / "uploads"
OUTPUTS = DATA / "outputs"
for folder in (UPLOADS, OUTPUTS):
    folder.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="CLIPVANTA API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Lock this to your deployed frontend domain before public launch.
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

jobs: Dict[str, Dict[str, Any]] = {}
model = None
model_lock = threading.Lock()

def get_model():
    global model
    with model_lock:
        if model is None:
            # "tiny" is selected for a lower-resource first run. Upgrade to "base"/"small"
            # after measuring hosting capacity and transcription quality.
            model = WhisperModel("tiny", device="cpu", compute_type="int8")
    return model

def run_cmd(args: List[str]):
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError((result.stderr or result.stdout or "Command failed")[-3000:])

def clean_name(name: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", name)[:100] or "video"

def rank_text(text: str) -> float:
    lower = text.lower()
    score = min(len(text) / 180.0, 2.0)
    hooks = ["why", "how", "secret", "mistake", "never", "important", "truth",
             "believe", "remember", "because", "problem", "lesson", "number one"]
    score += sum(0.35 for word in hooks if word in lower)
    score += min(text.count("?") * 0.25, 0.75)
    score += min(text.count("!") * 0.15, 0.45)
    return score

def choose_moments(segments, duration: float, max_clips: int = 8):
    # Group transcript segments into candidate windows of approximately 25–60 seconds.
    candidates = []
    i = 0
    while i < len(segments):
        start = float(segments[i].start)
        end_idx = i
        while end_idx + 1 < len(segments) and float(segments[end_idx].end) - start < 48:
            end_idx += 1
            if float(segments[end_idx].end) - start >= 28:
                break
        end = min(float(segments[end_idx].end), duration)
        text = " ".join(s.text.strip() for s in segments[i:end_idx + 1]).strip()
        if end - start >= 12 and len(text) >= 45:
            candidates.append({
                "start": max(0, start),
                "end": end,
                "text": text,
                "score": rank_text(text)
            })
        i = max(i + 1, end_idx + 1)

    candidates.sort(key=lambda x: x["score"], reverse=True)
    selected = []
    for c in candidates:
        if all(c["end"] <= s["start"] or c["start"] >= s["end"] for s in selected):
            selected.append(c)
        if len(selected) >= max_clips:
            break
    selected.sort(key=lambda x: x["start"])
    return selected

def process_job(job_id: str, source: Path):
    try:
        jobs[job_id]["status"] = "transcribing"
        audio = DATA / f"{job_id}.wav"
        run_cmd([
            "ffmpeg", "-y", "-i", str(source), "-vn", "-ac", "1",
            "-ar", "16000", str(audio)
        ])
        transcriber = get_model()
        segments_iter, info = transcriber.transcribe(str(audio), vad_filter=True)
        segments = list(segments_iter)
        duration = float(info.duration or 0)
        moments = choose_moments(segments, duration)

        if not moments:
            raise RuntimeError("We couldn't find enough clear speech to create clips. Try a video with audible speech.")

        jobs[job_id]["status"] = "rendering"
        rendered = []
        for idx, moment in enumerate(moments, start=1):
            out = OUTPUTS / f"{job_id}_clip_{idx}.mp4"
            clip_duration = max(1, moment["end"] - moment["start"])
            # Center crop to vertical. Face-aware reframing will be a later upgrade.
            run_cmd([
                "ffmpeg", "-y", "-ss", str(moment["start"]), "-i", str(source),
                "-t", str(clip_duration), "-vf",
                "scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out)
            ])
            rendered.append({
                "id": f"{job_id}_clip_{idx}",
                "title": f"Clip {idx}",
                "start": round(moment["start"], 1),
                "end": round(moment["end"], 1),
                "duration": round(clip_duration, 1),
                "transcript": moment["text"][:500],
                "download_url": f"/api/clips/{job_id}_clip_{idx}"
            })

        jobs[job_id].update(status="completed", clips=rendered, progress=100)
    except Exception as exc:
        jobs[job_id].update(status="failed", error=str(exc))
    finally:
        try:
            audio.unlink(missing_ok=True)
        except Exception:
            pass

@app.get("/api/health")
def health():
    return {"ok": True, "service": "CLIPVANTA API"}

@app.post("/api/jobs")
async def create_job(background_tasks: BackgroundTasks, video: UploadFile = File(...)):
    filename = clean_name(video.filename or "upload.mp4")
    suffix = Path(filename).suffix.lower()
    if suffix not in {".mp4", ".mov", ".m4v", ".webm", ".mkv"}:
        raise HTTPException(400, "Please upload an MP4, MOV, M4V, WEBM or MKV video.")
    job_id = uuid.uuid4().hex[:12]
    destination = UPLOADS / f"{job_id}_{filename}"
    size = 0
    try:
        with destination.open("wb") as out:
            while True:
                chunk = await video.read(1024 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > 2 * 1024 * 1024 * 1024:
                    raise HTTPException(413, "Video is larger than the current 2 GB MVP upload limit.")
                out.write(chunk)
    except Exception:
        destination.unlink(missing_ok=True)
        raise
    finally:
        await video.close()

    jobs[job_id] = {
        "id": job_id, "status": "queued", "progress": 0,
        "filename": filename, "clips": []
    }
    background_tasks.add_task(process_job, job_id, destination)
    return {"job_id": job_id, "status": "queued"}

@app.get("/api/jobs/{job_id}")
def get_job(job_id: str):
    job = jobs.get(job_id)
    if not job:
        raise HTTPException(404, "Job not found. The server may have restarted.")
    return job

@app.get("/api/clips/{clip_id}")
def get_clip(clip_id: str):
    path = OUTPUTS / f"{clip_id}.mp4"
    if not path.exists():
        raise HTTPException(404, "Clip not found.")
    return FileResponse(path, media_type="video/mp4", filename=f"{clip_id}.mp4")
