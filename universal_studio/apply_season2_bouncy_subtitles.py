# -*- coding: utf-8 -*-
import os
import sys
import json
import subprocess
from pathlib import Path

BASE_DIR = Path(r"c:\Users\Admin\Documents\New folder")
sys.path.insert(0, str(BASE_DIR))

os.environ["HF_HUB_OFFLINE"] = "1"
from universal_studio.kids_bouncy_subtitles import transcribe_video_words, generate_bouncy_ass_file

def get_duration(p: Path) -> float:
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(p)]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(json.loads(res.stdout)["format"]["duration"])

def process_episode_subtitles(ep_num: int):
    ep_slug = f"kids_ep{ep_num}"
    ep_dir = BASE_DIR / "projects" / ep_slug
    script_path = ep_dir / "script.json"
    videos_dir = ep_dir / "videos"
    output_dir = ep_dir / "output"
    master_video = output_dir / f"{ep_slug}_kids_master_1080p.mp4"
    
    if not master_video.exists():
        print(f"Không tìm thấy master: {master_video}")
        return
        
    with open(script_path, "r", encoding="utf-8") as f:
        scenes = json.load(f)
        
    # Intro offset trong kids_master_1080p:
    # Intro 8.5s + Hold 1.0s = 9.50s (bắt đầu xfade push blur vào phim chính)
    intro_offset = 9.50
    
    all_words = []
    current_time_offset = intro_offset
    
    print(f"\n🎬 Đang quét lời thoại và bắt mốc thời gian từng từ cho {ep_slug}...")
    for sc in scenes:
        sc_id = sc["id"]
        for s_idx, shot in enumerate(sc["shots"]):
            shot_file = videos_dir / shot["img"]
            if not shot_file.exists():
                continue
            dur = get_duration(shot_file)
            
            # Transcribe shot với Whisper GPU offline
            words = transcribe_video_words(str(shot_file))
            if words:
                print(f"  [{sc_id} - {shot['img']}] {len(words)} từ tại offset {current_time_offset:.2f}s: {[w['word'] for w in words]}")
                for w in words:
                    all_words.append({
                        "word": w["word"],
                        "start": round(current_time_offset + w["start"], 2),
                        "end": round(current_time_offset + w["end"], 2)
                    })
            current_time_offset += dur
            
    print(f"\n📊 Tổng cộng phát hiện {len(all_words)} từ có thoại trong {ep_slug}.")
    
    # Tạo file .ASS
    ass_path = output_dir / f"{ep_slug}_bouncy_subtitles.ass"
    generate_bouncy_ass_file(all_words, str(ass_path), font_name="Comic Sans MS")
    print(f"  ✓ Đã sinh file phụ đề ASS: {ass_path}")
    
    # Dập phụ đề vào video master
    subbed_master = output_dir / f"{ep_slug}_kids_master_with_bouncy_subtitles.mp4"
    clean_ass = str(ass_path).replace("\\", "/").replace(":", "\\:")
    cmd = [
        "ffmpeg", "-y",
        "-i", str(master_video),
        "-vf", f"ass='{clean_ass}'",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "copy",
        str(subbed_master)
    ]
    print(f"🎬 Đang dập phụ đề hoạt hình nảy chữ vào Video Master...")
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"🏆 Hoàn thành xuất video có phụ đề nảy chữ: {subbed_master}")

if __name__ == "__main__":
    process_episode_subtitles(10)
