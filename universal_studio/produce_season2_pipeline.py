# -*- coding: utf-8 -*-
"""
universal_studio/produce_season2_pipeline.py
Automated Production & Rendering Pipeline for Season 2 of 'Bobo & Lulu' (Ep 10 - Ep 15) & Full Compilation.
"""

import os
import sys
import re
import json
import time
import shutil
import argparse
import subprocess
from pathlib import Path

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

import universal_studio.n_shot_video_generator as gen
from universal_studio.muse_client import MuseClient
from universal_studio.kids_pipeline import run_kids_production
from universal_studio.build_kids_s2_compilation import build_s2_compilation

KIDS_STYLE = (
    "3D Pixar Disney feature animation style, ultra vibrant candy colors, soft volumetric lighting, "
    "big expressive eyes, joyful whimsical atmosphere, no on-screen text, no subtitles, 8k --ar 16:9"
)

MANDATORY_MUSIC_CREDIT = """
Music Credit:
Barroom Ballet - Silent Film Light by Kevin MacLeod is licensed under a Creative Commons Attribution 4.0 license. https://creativecommons.org/licenses/by/4.0/
Source: http://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100310
Artist: http://incompetech.com/
""".strip()

def kids_variants(prompt: str):
    yield prompt
    yield prompt
    short = re.sub(r'"[^"]*"', "", prompt)
    short = re.sub(r"\s*(in a|with) [^,;.]*voice[^,;.]*", "", short)
    yield "Gentle cute children's cartoon 3D animation. " + short
    first = prompt.split(".")[0]
    yield f"Cute wholesome children's 3D animation scene: {first[:600]}. {KIDS_STYLE}"

def kids_retry(client: MuseClient, prompt: str, out_path: str, ref_image=None, max_retries: int = 4) -> bool:
    ref_desc = ""
    if ref_image:
        if isinstance(ref_image, (list, tuple)):
            ref_desc = f" (kèm First Frame từ {', '.join(os.path.basename(p) for p in ref_image)})"
        else:
            ref_desc = f" (kèm First Frame từ {os.path.basename(ref_image)})"

    for attempt, p in enumerate(kids_variants(prompt), 1):
        print(f"      [Lượt {attempt}/{max_retries}] MuseClient.generate_video -> {os.path.basename(out_path)}{ref_desc}")
        try:
            client.generate_video(
                prompt=p,
                duration=10,
                aspect_ratio="16:9",
                reference_image=ref_image,
                output_path=out_path,
                timeout=400
            )
            if os.path.exists(out_path) and os.path.getsize(out_path) > 30000:
                size_mb = os.path.getsize(out_path) / (1024 * 1024)
                print(f"      ✅ Thành công sinh MP4: {os.path.basename(out_path)} ({size_mb:.2f} MB)")
                return True
            print("      ⚠️ File sinh ra không hợp lệ hoặc quá nhỏ. Thử lại...")
        except Exception as e:
            print(f"      ⚠️ Lỗi Lượt {attempt}: {e}")
        time.sleep(3)

    return False

# Patch generator retry
gen.generate_video_shot_with_retry = kids_retry


def verify_episode_videos(ep_dir: Path) -> tuple[int, int]:
    """Kiểm tra toàn bộ shot trong script.json có video hợp lệ (> 30KB)."""
    script_p = ep_dir / "script.json"
    with open(script_p, "r", encoding="utf-8") as f:
        scenes = json.load(f)

    total_shots = 0
    valid_shots = 0
    videos_dir = ep_dir / "videos"

    for sc in scenes:
        for shot in sc.get("shots", []):
            total_shots += 1
            mp4_name = shot["img"]
            if not mp4_name.endswith(".mp4"):
                mp4_name = os.path.splitext(mp4_name)[0] + ".mp4"
            v_path = videos_dir / mp4_name
            if v_path.exists() and v_path.stat().st_size > 30000:
                valid_shots += 1

    return valid_shots, total_shots


def ensure_music_credit(seo_path: Path):
    """Đảm bảo seo_metadata.md có đầy đủ Music Credit bắt buộc."""
    if not seo_path.exists():
        return
    content = seo_path.read_text(encoding="utf-8")
    if "Barroom Ballet" not in content:
        content += f"\n\n## Music Credit\n{MANDATORY_MUSIC_CREDIT}\n"
        seo_path.write_text(content, encoding="utf-8")
        print(f"  ✓ Đã bổ sung Music Credit vào: {seo_path.name}")


def get_media_specs(path: Path) -> dict:
    """Đo đạc thông số kỹ thuật qua ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration,size,bit_rate:stream=width,height,codec_name,codec_type",
        "-of", "json",
        str(path)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    data = json.loads(res.stdout)
    v_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), {})
    fmt = data.get("format", {})
    return {
        "duration": float(fmt.get("duration", 0.0)),
        "size_bytes": int(fmt.get("size", 0)),
        "width": int(v_stream.get("width", 0)),
        "height": int(v_stream.get("height", 0)),
        "vcodec": v_stream.get("codec_name", ""),
        "acodec": a_stream.get("codec_name", "")
    }


def update_series_status():
    """Đồng bộ trạng thái Series Season 2 vào projects/series_status.json."""
    status_file = Path(BASE_DIR) / "projects" / "series_status.json"
    if not status_file.exists():
        return

    with open(status_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    # Thêm hoặc cập nhật mảng season_2
    s2_episodes = []
    meta_mapping = {
        10: ("The Whispering Crystal Tree", "Pip the Chameleon", "images/char_pip_chameleon.jpg", "Active listening, empathy, and joy of sharing"),
        11: ("The Floating Marshmallow Cloud", "Fluffy the Baby Lamb", "images/char_fluffy_lamb.jpg", "Gentle problem solving, courage in new heights"),
        12: ("The Ticklish Stone Bridge", "Barnaby the Baby Badger", "images/char_barnaby_badger.jpg", "Laughter, perseverance, and turning obstacles into fun"),
        13: ("The Glowing Aurora River", "Splash the Otter Pup", "images/char_splash_otter.jpg", "Flowing adaptability, coordination, and curiosity"),
        14: ("The Giant Sunflower Maze", "Buzz the Bumblebee King", "images/char_buzz_bee.jpg", "Patience, color pattern discovery, and floral navigation"),
        15: ("The Starlight Harmony Carnival", "Grand Reunion of All 14 Companions", "images/char_carnival_reunion.jpg", "Eternal friendship, unity, and celebrating together")
    }

    for ep_num in range(10, 16):
        ep_dir = Path(BASE_DIR) / "projects" / f"kids_ep{ep_num}"
        master_mp4 = ep_dir / "output" / f"kids_ep{ep_num}_kids_master_1080p.mp4"
        short_mp4 = ep_dir / "output" / f"kids_ep{ep_num}_kids_short_9x16.mp4"
        valid_shots, total_shots = verify_episode_videos(ep_dir)

        title, char_name, char_asset, lesson = meta_mapping[ep_num]
        dur = 0.0
        if master_mp4.exists():
            specs = get_media_specs(master_mp4)
            dur = specs["duration"]

        is_completed = (master_mp4.exists() and short_mp4.exists() and valid_shots == total_shots and total_shots > 0)

        s2_episodes.append({
            "episode_number": ep_num,
            "slug": f"kids_ep{ep_num}",
            "project_dir": f"projects/kids_ep{ep_num}",
            "title": title,
            "guest_character": {
                "name": char_name,
                "asset": char_asset
            },
            "lesson": lesson,
            "target_shots": total_shots,
            "status": "completed" if is_completed else "in_progress",
            "shots_completed": valid_shots,
            "duration_seconds": round(dur, 2),
            "master_video": f"output/kids_ep{ep_num}_kids_master_1080p.mp4",
            "short_video": f"output/kids_ep{ep_num}_kids_short_9x16.mp4",
            "completed_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()) if is_completed else None
        })

    data["season_2"] = {
        "title": "Season 2: The Magical Adventures of Bobo & Friends",
        "total_episodes": 6,
        "completed_episodes": sum(1 for e in s2_episodes if e["status"] == "completed"),
        "compilation_video": "projects/kids_season2_compilation/output/bobo_and_friends_season2_full_compilation_1080p.mp4",
        "episodes": s2_episodes
    }

    with open(status_file, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    print("  ✓ Đã cập nhật trạng thái Season 2 vào projects/series_status.json")


def process_episode(ep_num: int, skip_videos: bool = False):
    """Quy trình sản xuất tự động trọn gói cho 1 tập."""
    ep_slug = f"kids_ep{ep_num}"
    ep_dir = Path(BASE_DIR) / "projects" / ep_slug
    print("\n" + "=" * 80)
    print(f"🎬 BẮT ĐẦU SẢN XUẤT TẬP {ep_num} ({ep_slug.upper()})")
    print("=" * 80)

    # 1. Sinh Video Clips (nếu chưa đủ)
    if not skip_videos:
        client = MuseClient()
        active_accs = client.get_active_accounts_count()
        workers = min(4, max(1, active_accs))
        print(f"🚀 Chạy n_shot_video_generator cho {ep_slug} với {workers} workers...")
        gen.generate_project_videos(str(ep_dir), max_workers=workers)

    # Kiểm tra tính toàn vẹn của video clips
    valid_shots, total_shots = verify_episode_videos(ep_dir)
    print(f"📊 Kết quả kiểm tra Video Clips: {valid_shots}/{total_shots} MP4 hợp lệ (> 30KB)")
    if valid_shots < total_shots:
        raise RuntimeError(f"Tập {ep_num} chưa đủ video ({valid_shots}/{total_shots})! Hãy chạy lại sinh video.")

    # 2. Dựng Phim Master & Deliverables bằng kids_pipeline.py
    print(f"\n⚙️ Chạy kids_pipeline.py cho {ep_slug} (gắn Intro rút gọn 8.5s + 1s Hold + Push Blur)...")
    run_kids_production(str(ep_dir), with_intro=True)

    # 3. Đảm bảo Music Credit trong seo_metadata.md
    seo_path = ep_dir / "output" / "seo_metadata.md"
    ensure_music_credit(seo_path)

    # 4. Kiểm định Thumbnail
    for lbl in ["A", "B"]:
        for res_lbl in ["1080p", "720p"]:
            t_path = ep_dir / "output" / f"thumbnail_{lbl}_{res_lbl}.jpg"
            if t_path.exists():
                sz_kb = t_path.stat().st_size / 1024.0
                print(f"  ✓ Thumbnail {lbl} {res_lbl}: {sz_kb:.1f} KB (ngưỡng < 250KB)")
                if sz_kb >= 250.0:
                    print(f"  ⚠️ CẢNH BÁO: Thumbnail {t_path.name} vượt quá 250KB!")

    # 5. Kiểm định Master & Short
    master_mp4 = ep_dir / "output" / f"{ep_slug}_kids_master_1080p.mp4"
    short_mp4 = ep_dir / "output" / f"{ep_slug}_kids_short_9x16.mp4"
    if master_mp4.exists():
        m_specs = get_media_specs(master_mp4)
        print(f"  ✓ Master 1080p: {m_specs['width']}x{m_specs['height']} | {m_specs['duration']:.2f}s | {m_specs['size_bytes']/1024/1024:.2f} MB")
    if short_mp4.exists():
        s_specs = get_media_specs(short_mp4)
        print(f"  ✓ Short 9:16: {s_specs['width']}x{s_specs['height']} | {s_specs['duration']:.2f}s | {s_specs['size_bytes']/1024/1024:.2f} MB")

    print(f"🎉 TẬP {ep_num} ĐÃ HOÀN TẤT TRỌN VẸN VÀ BÀN GIAO ĐẦY ĐỦ!")


def run_pipeline(episodes: list[int], skip_videos: bool = False, compilation_only: bool = False):
    t_start = time.time()

    if not compilation_only:
        for ep_num in episodes:
            process_episode(ep_num, skip_videos=skip_videos)
            update_series_status()

    # Kiểm tra xem toàn bộ 6 tập đã hoàn thành chưa trước khi đóng gói compilation
    all_ready = True
    for ep in range(10, 16):
        m_path = Path(BASE_DIR) / "projects" / f"kids_ep{ep}" / "output" / f"kids_ep{ep}_kids_master_1080p.mp4"
        if not m_path.exists():
            all_ready = False
            break

    if not all_ready and not compilation_only:
        print("\nℹ️ Một số tập trong Mùa 2 chưa hoàn thành, bỏ qua bước đóng gói Compilation.")
        print(f"✨ Quá trình xử lý các tập chỉ định hoàn tất trong {(time.time() - t_start)/60:.1f} phút.")
        return

    # Xây dựng Full Season 2 Compilation
    print("\n" + "=" * 80)
    print("🧸 ĐÓNG GÓI SEASON 2 FULL COMPILATION (EP 10 - EP 15)")
    print("=" * 80)
    compilation_mp4 = build_s2_compilation()

    # Bổ sung Music Credit cho compilation seo_metadata.md nếu chưa có
    comp_seo = Path(BASE_DIR) / "projects" / "kids_season2_compilation" / "output" / "seo_metadata.md"
    ensure_music_credit(comp_seo)

    # Kiểm tra thông số kỹ thuật của compilation
    c_specs = get_media_specs(Path(compilation_mp4))
    c_dur = c_specs["duration"]
    c_mins = c_dur / 60.0
    print("\n" + "=" * 80)
    print("🏆 NGHIỆM THU KỸ THUẬT SEASON 2 FULL COMPILATION:")
    print(f"📁 Video: {compilation_mp4}")
    print(f"📐 Độ phân giải: {c_specs['width']}x{c_specs['height']} (Chuẩn 1080p Full HD)")
    print(f"⏱️ Tổng thời lượng: {c_dur:.2f}s ({c_mins:.2f} phút | Mục tiêu: 22 - 25 phút)")
    print(f"💾 Dung lượng file: {c_specs['size_bytes']/1024/1024:.2f} MB")
    print("=" * 80)

    if 1320.0 <= c_dur <= 1500.0:
        print("✅ THỜI LƯỢNG COMPILATION HOÀN TOÀN ĐẠT CHUẨN NGHIÊM NGẶT (22 - 25 PHÚT)!")
    else:
        print(f"⚠️ Chú ý: Thời lượng compilation {c_dur:.2f}s nằm ngoài dải 1320s - 1500s.")

    update_series_status()
    print(f"\n✨ Toàn bộ quy trình hoàn tất trong {(time.time() - t_start)/60:.1f} phút.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Master Season 2 Automated Production Pipeline")
    parser.add_argument("--episodes", type=str, default="10-15", help="Danh sách tập (ví dụ: 10, hoặc 10-15)")
    parser.add_argument("--skip-videos", action="store_true", help="Bỏ qua bước sinh video nếu đã có")
    parser.add_argument("--compilation-only", action="store_true", help="Chỉ chạy đóng gói Compilation")
    args = parser.parse_args()

    target_eps = []
    if "-" in args.episodes:
        s, e = args.episodes.split("-")
        target_eps = list(range(int(s), int(e) + 1))
    elif "," in args.episodes:
        target_eps = [int(x.strip()) for x in args.episodes.split(",")]
    else:
        target_eps = [int(args.episodes)]

    run_pipeline(target_eps, skip_videos=args.skip_videos, compilation_only=args.compilation_only)
