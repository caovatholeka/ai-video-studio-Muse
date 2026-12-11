# -*- coding: utf-8 -*-
"""
studio_app/studio_backend.py
Unified Backend API for Studio AI Video Creator Desktop Application.
Connects GUI directly with universal_studio, muse2api, VieNeu-TTS, and projects.
"""

import os
import sys

# Force UTF-8 environment and reconfigure standard streams
os.environ["PYTHONUTF8"] = "1"
os.environ["PYTHONIOENCODING"] = "utf-8"

if sys.stdout is not None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

if sys.stderr is not None:
    try:
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
import json
import time
import glob
import asyncio
import logging
import subprocess
import threading
from typing import Optional, List, Dict, Any
from queue import Queue

from fastapi import FastAPI, HTTPException, Request, BackgroundTasks
from fastapi.responses import JSONResponse, FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

def _find_base_dir():
    if "STUDIO_BASE_DIR" in os.environ and os.path.isdir(os.environ["STUDIO_BASE_DIR"]):
        return os.path.abspath(os.environ["STUDIO_BASE_DIR"])
    start = os.path.dirname(sys.executable) if getattr(sys, 'frozen', False) else os.path.dirname(__file__)
    cur = os.path.abspath(start)
    for _ in range(6):
        if os.path.exists(os.path.join(cur, "universal_studio")) and os.path.exists(os.path.join(cur, "projects")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            break
        cur = parent
    return os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

_BASE_DIR = _find_base_dir()
os.environ["STUDIO_BASE_DIR"] = _BASE_DIR

if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

_UNIVERSAL_DIR = os.path.join(_BASE_DIR, "universal_studio")
if _UNIVERSAL_DIR not in sys.path:
    sys.path.insert(0, _UNIVERSAL_DIR)

from universal_studio.muse_client import MuseClient

log = logging.getLogger("studio_app")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")

app = FastAPI(title="Studio AI Video Creator", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Global Log Queue for SSE
LOG_QUEUE = Queue(maxsize=1000)

class LogBroadcaster(logging.Handler):
    def emit(self, record):
        msg = self.format(record)
        try:
            LOG_QUEUE.put_nowait(msg)
        except Exception:
            pass

broadcast_handler = LogBroadcaster()
broadcast_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S"))
logging.getLogger().addHandler(broadcast_handler)

PROJECTS_DIR = os.path.join(_BASE_DIR, "projects")
os.makedirs(PROJECTS_DIR, exist_ok=True)

RUNNING_TASKS: Dict[str, Dict[str, Any]] = {}

# ----------------- Models -----------------
class ProjectCreateReq(BaseModel):
    slug: str
    title: str
    mode: str = "documentary"  # documentary, kids, novel
    voice: str = "Thiện Minh"
    target_duration_mins: float = 3.0

class ScriptUpdateReq(BaseModel):
    scenes: List[Dict[str, Any]]

class CharGenReq(BaseModel):
    name: str
    prompt: str
    aspect_ratio: str = "16:9"

class VideoGenReq(BaseModel):
    max_workers: Optional[int] = None

class AccountAddReq(BaseModel):
    cookie_header: str
    label: Optional[str] = "muse-account"

class QuickVideoReq(BaseModel):
    prompt: str
    aspect_ratio: str = "16:9"
    reference_image_b64: Optional[str] = None

# ----------------- Helper Functions -----------------
def get_project_dir(slug: str) -> str:
    path = os.path.join(PROJECTS_DIR, slug)
    if slug == "_quick_generations":
        os.makedirs(path, exist_ok=True)
        return path
    if not os.path.isdir(path):
        raise HTTPException(404, f"Project '{slug}' does not exist")
    return path

def scan_project_meta(slug: str) -> Dict[str, Any]:
    pdir = os.path.join(PROJECTS_DIR, slug)
    script_path = os.path.join(pdir, "script.json")
    scenes = []
    if os.path.exists(script_path):
        try:
            with open(script_path, "r", encoding="utf-8") as f:
                scenes = json.load(f)
        except Exception:
            pass

    videos_dir = os.path.join(pdir, "videos")
    vids = [f for f in os.listdir(videos_dir) if f.endswith(".mp4") and os.path.getsize(os.path.join(videos_dir, f)) > 30000] if os.path.exists(videos_dir) else []
    
    audio_dir = os.path.join(pdir, "audio")
    auds = [f for f in os.listdir(audio_dir) if f.endswith((".mp3", ".wav"))] if os.path.exists(audio_dir) else []
    
    images_dir = os.path.join(pdir, "images")
    imgs = [f for f in os.listdir(images_dir) if f.endswith((".jpg", ".png", ".webp"))] if os.path.exists(images_dir) else []
    
    output_dir = os.path.join(pdir, "output")
    outs = os.listdir(output_dir) if os.path.exists(output_dir) else []
    
    master_vids = [f for f in outs if f.endswith("_master_1080p.mp4") or f.endswith("_documentary_1080p.mp4")]
    short_vids = [f for f in outs if "_short_9x16.mp4" in f]
    thumbs = [f for f in outs if f.startswith("thumbnail_") and f.endswith(".jpg")]
    
    total_shots_needed = sum(len(sc.get("shots", [])) for sc in scenes) if scenes else 0
    
    return {
        "slug": slug,
        "scenes_count": len(scenes),
        "total_shots_needed": total_shots_needed,
        "videos_ready": len(vids),
        "audios_ready": len(auds),
        "images_ready": len(imgs),
        "master_ready": len(master_vids) > 0,
        "master_file": master_vids[0] if master_vids else None,
        "short_ready": len(short_vids) > 0,
        "short_file": short_vids[0] if short_vids else None,
        "thumbnails": thumbs,
        "has_seo": "seo_metadata.md" in outs
    }

# ----------------- System & Accounts Endpoints -----------------
@app.get("/api/system/status")
def system_status():
    client = MuseClient()
    active_accs = client.get_active_accounts_count(allow_zero=True)
    is_server_alive = client.is_alive()
    
    # Query accounts from muse2api
    accounts_info = []
    expired_cookies = []
    cooldown_accs = []
    
    try:
        import urllib.request
        req = urllib.request.Request("http://127.0.0.1:18610/readyz", headers={"Authorization": "Bearer m2a_change_me"})
        with urllib.request.urlopen(req, timeout=3) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            expired_cookies = data.get("expired_cookie_accounts", [])
            cooldown_accs = data.get("cooldown_accounts", [])
    except Exception:
        pass

    try:
        acc_file = os.path.join(_BASE_DIR, "tools", "muse2api", "data", "accounts.json")
        if os.path.exists(acc_file):
            with open(acc_file, "r", encoding="utf-8") as f:
                raw = json.load(f)
                accounts_info = [{k: v for k, v in a.items() if k != "cookies"} for a in raw]
    except Exception:
        pass

    return {
        "server_alive": is_server_alive,
        "active_accounts": active_accs,
        "total_accounts": len(accounts_info),
        "accounts": accounts_info,
        "expired_cookies": expired_cookies,
        "cooldown_accounts": cooldown_accs,
        "running_tasks": list(RUNNING_TASKS.values()),
    }

@app.get("/api/accounts")
def get_accounts():
    return system_status()

@app.post("/api/accounts/add")
def add_account(req: AccountAddReq):
    import urllib.request
    try:
        payload = {"cookie_header": req.cookie_header, "label": req.label}
        data = json.dumps(payload).encode("utf-8")
        req_post = urllib.request.Request(
            "http://127.0.0.1:18610/admin/accounts",
            data=data,
            headers={"Content-Type": "application/json", "Authorization": "Bearer m2a_change_me"},
            method="POST"
        )
        with urllib.request.urlopen(req_post, timeout=10) as resp:
            res = json.loads(resp.read().decode("utf-8"))
            return {"ok": True, "result": res}
    except Exception as e:
        raise HTTPException(500, f"Lỗi nạp Cookie: {e}")

# ----------------- Projects Endpoints -----------------
@app.get("/api/projects")
def list_projects():
    projects = []
    if os.path.exists(PROJECTS_DIR):
        for entry in os.listdir(PROJECTS_DIR):
            full_path = os.path.join(PROJECTS_DIR, entry)
            if os.path.isdir(full_path) and not entry.startswith("_"):
                try:
                    projects.append(scan_project_meta(entry))
                except Exception:
                    pass
    return {"projects": sorted(projects, key=lambda x: x["slug"])}

@app.post("/api/projects/create")
def create_project(req: ProjectCreateReq):
    pdir = os.path.join(PROJECTS_DIR, req.slug)
    if os.path.exists(pdir):
        raise HTTPException(400, f"Dự án '{req.slug}' đã tồn tại!")
    
    for sub in ["audio", "videos", "images", "output"]:
        os.makedirs(os.path.join(pdir, sub), exist_ok=True)
    
    initial_script = [
        {
            "id": "scene_01",
            "title": "Mở đầu câu chuyện",
            "narration": f"Chào mừng bạn đến với tác phẩm {req.title}.",
            "shots": [
                {
                    "img": "scene_01_shot_0.mp4",
                    "prompt": f"Cinematic establishing shot of {req.title}, dramatic lighting, 8k --ar 16:9"
                }
            ],
            "visual_Queue": ["scene_01_shot_0.mp4"]
        }
    ]
    
    with open(os.path.join(pdir, "script.json"), "w", encoding="utf-8") as f:
        json.dump(initial_script, f, ensure_ascii=False, indent=2)
        
    meta = {
        "slug": req.slug,
        "title": req.title,
        "mode": req.mode,
        "voice": req.voice,
        "target_duration_mins": req.target_duration_mins,
        "created_at": int(time.time())
    }
    with open(os.path.join(pdir, "project_meta.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)
        
    return {"ok": True, "project": scan_project_meta(req.slug)}

@app.get("/api/projects/{slug}")
def get_project(slug: str):
    pdir = get_project_dir(slug)
    meta = scan_project_meta(slug)
    
    script = []
    script_path = os.path.join(pdir, "script.json")
    if os.path.exists(script_path):
        with open(script_path, "r", encoding="utf-8") as f:
            script = json.load(f)
            
    extra_meta = {}
    extra_path = os.path.join(pdir, "project_meta.json")
    if os.path.exists(extra_path):
        with open(extra_path, "r", encoding="utf-8") as f:
            extra_meta = json.load(f)
            
    # List media assets
    assets = {
        "videos": sorted(os.listdir(os.path.join(pdir, "videos"))) if os.path.exists(os.path.join(pdir, "videos")) else [],
        "images": sorted(os.listdir(os.path.join(pdir, "images"))) if os.path.exists(os.path.join(pdir, "images")) else [],
        "audio": sorted(os.listdir(os.path.join(pdir, "audio"))) if os.path.exists(os.path.join(pdir, "audio")) else [],
        "output": sorted(os.listdir(os.path.join(pdir, "output"))) if os.path.exists(os.path.join(pdir, "output")) else [],
    }
    
    return {
        "meta": {**meta, **extra_meta},
        "script": script,
        "assets": assets
    }

@app.post("/api/projects/{slug}/script")
def update_script(slug: str, req: ScriptUpdateReq):
    pdir = get_project_dir(slug)
    script_path = os.path.join(pdir, "script.json")
    with open(script_path, "w", encoding="utf-8") as f:
        json.dump(req.scenes, f, ensure_ascii=False, indent=2)
    return {"ok": True, "scenes_count": len(req.scenes)}

# ----------------- Execution Endpoints (Background Tasks) -----------------
def run_in_thread(task_id: str, target, args=()):
    def worker():
        try:
            RUNNING_TASKS[task_id]["status"] = "running"
            RUNNING_TASKS[task_id]["start_time"] = time.time()
            log.info("▶️ [TASK %s] Bắt đầu thực thi: %s", task_id, RUNNING_TASKS[task_id].get("name"))
            target(*args)
            RUNNING_TASKS[task_id]["status"] = "completed"
            RUNNING_TASKS[task_id]["end_time"] = time.time()
            log.info("✅ [TASK %s] Đã hoàn thành thành công!", task_id)
        except Exception as e:
            RUNNING_TASKS[task_id]["status"] = "failed"
            RUNNING_TASKS[task_id]["error"] = str(e)
            log.error("❌ [TASK %s] Thất bại: %s", task_id, e)
            
    RUNNING_TASKS[task_id] = {
        "id": task_id,
        "status": "queued",
        "created_at": time.time()
    }
    t = threading.Thread(target=worker, daemon=True)
    t.start()

@app.post("/api/projects/{slug}/generate_character")
def generate_character(slug: str, req: CharGenReq):
    pdir = get_project_dir(slug)
    images_dir = os.path.join(pdir, "images")
    os.makedirs(images_dir, exist_ok=True)
    out_img = os.path.join(images_dir, req.name if req.name.endswith(".jpg") else f"{req.name}.jpg")
    
    client = MuseClient()
    try:
        client.generate_image(prompt=req.prompt, aspect_ratio=req.aspect_ratio, output_path=out_img)
        return {"ok": True, "path": out_img, "filename": os.path.basename(out_img)}
    except Exception as e:
        raise HTTPException(500, f"Lỗi sinh ảnh nhân vật: {e}")

@app.post("/api/projects/{slug}/generate_voice")
def generate_voice(slug: str, voice_name: str = "Thiện Minh"):
    pdir = get_project_dir(slug)
    task_id = f"voice_{slug}_{int(time.time())}"
    
    def task_exec():
        script_path = os.path.join(pdir, "script.json")
        with open(script_path, "r", encoding="utf-8") as f:
            scenes = json.load(f)
            
        py_tts = os.path.join(_BASE_DIR, "tts", "VieNeu-TTS", ".venv", "Scripts", "python.exe")
        audio_dir = os.path.join(pdir, "audio")
        os.makedirs(audio_dir, exist_ok=True)
        
        # Tạo script python gọi VieNeu-TTS
        tts_script = os.path.join(pdir, "_temp_tts_runner.py")
        code = f"""# -*- coding: utf-8 -*-
import sys, os, json, subprocess
sys.path.insert(0, r"{os.path.join(_BASE_DIR, 'tts', 'VieNeu-TTS')}")
from vieneu import Vieneu

tts = Vieneu()
with open(r"{script_path}", "r", encoding="utf-8") as f:
    scenes = json.load(f)

for idx, sc in enumerate(scenes):
    sid = sc["id"]
    text = sc.get("narration", "")
    if not text.strip():
        continue
    wav_path = os.path.join(r"{audio_dir}", f"{{sid}}.wav")
    mp3_path = os.path.join(r"{audio_dir}", f"{{sid}}.mp3")
    print(f"[TTS {{idx+1}}/{{len(scenes)}}] Đang đọc: {{sid}}...")
    audio = tts.infer(text, voice="{voice_name}")
    tts.save(audio, wav_path)
    
    # Broadcast voice chain mastering
    filter_chain = "highpass=f=65,lowpass=f=12500,equalizer=f=220:t=q:w=1.2:g=2.5,equalizer=f=3400:t=q:w=1.5:g=-1.5,acompressor=threshold=-18dB:ratio=2.8"
    cmd = ["ffmpeg", "-y", "-i", wav_path, "-af", filter_chain, "-c:a", "libmp3lame", "-b:a", "192k", mp3_path]
    subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if os.path.exists(wav_path):
        os.remove(wav_path)
print("✅ Hoàn thành thu âm toàn bộ phân cảnh!")
"""
        with open(tts_script, "w", encoding="utf-8") as f:
            f.write(code)
            
        proc = subprocess.run([py_tts, "-X", "utf8", tts_script], capture_output=True, text=True)
        if os.path.exists(tts_script):
            os.remove(tts_script)
            
        if proc.returncode != 0:
            raise RuntimeError(f"Lỗi VieNeu-TTS: {proc.stderr}")
            
    RUNNING_TASKS[task_id] = {"name": f"Thu âm TTS ({slug})", "slug": slug}
    run_in_thread(task_id, task_exec)
    return {"ok": True, "task_id": task_id}

@app.post("/api/projects/{slug}/generate_videos")
def generate_videos(slug: str, req: VideoGenReq):
    pdir = get_project_dir(slug)
    task_id = f"videos_{slug}_{int(time.time())}"
    
    def task_exec():
        from universal_studio.n_shot_video_generator import generate_project_videos
        generate_project_videos(slug, max_workers=req.max_workers)
        
    RUNNING_TASKS[task_id] = {"name": f"Sinh 100% Video AI ({slug})", "slug": slug}
    run_in_thread(task_id, task_exec)
    return {"ok": True, "task_id": task_id}

@app.post("/api/projects/{slug}/render_master")
def render_master(slug: str, mode: str = "documentary"):
    pdir = get_project_dir(slug)
    task_id = f"render_{slug}_{int(time.time())}"
    
    def task_exec():
        if mode == "kids":
            from universal_studio.kids_pipeline import run_kids_production
            run_kids_production(pdir)
        else:
            from universal_studio.pipeline import run_production
            run_production(pdir)
            
    RUNNING_TASKS[task_id] = {"name": f"Dựng Master 1080p ({slug})", "slug": slug}
    run_in_thread(task_id, task_exec)
    return {"ok": True, "task_id": task_id}

@app.post("/api/projects/{slug}/generate_thumbnails")
def generate_thumbnails(slug: str, title_line1: str = "", title_line2: str = ""):
    pdir = get_project_dir(slug)
    from universal_studio.thumbnail_engine import generate_project_thumbnails
    try:
        t_A, t_B = generate_project_thumbnails(pdir, custom_text_top=title_line1 or None, custom_text_bottom=title_line2 or None)
        return {"ok": True, "thumbnail_A": t_A, "thumbnail_B": t_B}
    except Exception as e:
        raise HTTPException(500, f"Lỗi tạo thumbnail: {e}")

# ----------------- Quick Single Video Generation -----------------
@app.post("/api/quick_video/generate")
def generate_quick_video(req: QuickVideoReq):
    if not req.prompt.strip():
        raise HTTPException(400, "Vui lòng nhập Prompt mô tả video")
        
    quick_dir = os.path.join(PROJECTS_DIR, "_quick_generations")
    videos_dir = os.path.join(quick_dir, "videos")
    images_dir = os.path.join(quick_dir, "images")
    os.makedirs(videos_dir, exist_ok=True)
    os.makedirs(images_dir, exist_ok=True)
    
    ref_path = None
    if req.reference_image_b64 and "," in req.reference_image_b64:
        try:
            import base64
            header, data = req.reference_image_b64.split(",", 1)
            img_bytes = base64.b64decode(data)
            ref_path = os.path.join(images_dir, f"ref_{int(time.time()*1000)}.jpg")
            with open(ref_path, "wb") as f:
                f.write(img_bytes)
        except Exception as e:
            log.warning(f"Không thể giải mã ảnh tham chiếu base64: {e}")
            ref_path = None

    filename = f"video_{int(time.time())}.mp4"
    out_path = os.path.join(videos_dir, filename)
    
    client = MuseClient()
    try:
        log.info(f"[*] Đang sinh Quick Video qua Muse: {req.prompt[:60]}...")
        client.generate_video_reliable(
            prompt=req.prompt,
            duration=10,
            aspect_ratio=req.aspect_ratio,
            reference_image=ref_path,
            output_path=out_path
        )
        return {
            "ok": True,
            "filename": filename,
            "video_url": f"/media/_quick_generations/videos/{filename}",
            "path": out_path
        }
    except Exception as e:
        log.error(f"[!] Lỗi sinh Quick Video: {e}")
        raise HTTPException(500, f"Lỗi sinh video từ Muse: {e}")

@app.get("/api/quick_video/history")
def get_quick_video_history():
    videos_dir = os.path.join(PROJECTS_DIR, "_quick_generations", "videos")
    if not os.path.exists(videos_dir):
        return {"videos": []}
    files = [f for f in os.listdir(videos_dir) if f.endswith(".mp4") and os.path.getsize(os.path.join(videos_dir, f)) > 30000]
    files.sort(key=lambda x: os.path.getmtime(os.path.join(videos_dir, x)), reverse=True)
    return {
        "videos": [
            {
                "filename": f,
                "url": f"/media/_quick_generations/videos/{f}",
                "size_kb": round(os.path.getsize(os.path.join(videos_dir, f)) / 1024),
                "created_at": os.path.getmtime(os.path.join(videos_dir, f))
            }
            for f in files
        ]
    }

# ----------------- Media Serving -----------------
@app.get("/media/{slug}/{subfolder}/{filename}")
def serve_media(slug: str, subfolder: str, filename: str):
    pdir = get_project_dir(slug)
    target = os.path.join(pdir, subfolder, filename)
    if not os.path.isfile(target):
        raise HTTPException(404, "File not found")
    return FileResponse(target)

# ----------------- SSE Real-time Logs -----------------
@app.get("/api/logs/stream")
async def stream_logs():
    async def log_generator():
        while True:
            try:
                line = LOG_QUEUE.get_nowait()
                yield f"data: {json.dumps({'log': line})}\n\n"
            except Exception:
                await asyncio.sleep(0.4)
    return StreamingResponse(log_generator(), media_type="text/event-stream")

# Serve UI
def _find_static_dir():
    candidates = [
        os.path.join(_BASE_DIR, "studio_app", "static"),
        os.path.join(os.path.dirname(__file__), "static"),
        os.path.join(getattr(sys, "_MEIPASS", ""), "studio_app", "static") if getattr(sys, "_MEIPASS", "") else "",
        os.path.join(getattr(sys, "_MEIPASS", ""), "static") if getattr(sys, "_MEIPASS", "") else "",
    ]
    for c in candidates:
        if c and os.path.isdir(c) and os.path.exists(os.path.join(c, "index.html")):
            return os.path.abspath(c)
    return os.path.join(_BASE_DIR, "studio_app", "static")

STATIC_DIR = _find_static_dir()
if os.path.exists(STATIC_DIR):
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

@app.get("/")
def index():
    html_file = os.path.join(STATIC_DIR, "index.html")
    if os.path.exists(html_file):
        return FileResponse(html_file)
    return JSONResponse({"status": "Studio Backend Online", "docs": "/docs"})

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("studio_backend:app", host="127.0.0.1", port=18620, reload=False)
