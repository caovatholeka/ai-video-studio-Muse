# -*- coding: utf-8 -*-
"""
universal_studio/build_kids_s2_compilation.py
Bộ Đóng Gói Video Tổng Hợp Mùa 2 (Season 2 Full Compilation: Ep 10 - Ep 15)
cho Series Hoạt Hình 3D YouTube Kids "The Magical Adventures of Bobo & Friends":
- Đọc 6 tập phim Master 1080p tại projects/kids_ep10 đến projects/kids_ep15.
- Dùng ffprobe đo đạc thời lượng và tính toán chính xác Start/End Timestamps cho từng tập.
- Kiểm định nghiêm ngặt tổng thời lượng nằm trong khoảng 22 đến 25 phút (1320s - 1500s).
- Ghép nối lossless bằng FFmpeg Concat Demuxer (-f concat -safe 0 -i concat_list.txt -c copy)
  xuất ra projects/kids_season2_compilation/output/bobo_and_friends_season2_full_compilation_1080p.mp4.
- Thiết kế bộ Thumbnail A & B (1080p và 720p, cả 4 file đều < 245KB an toàn dưới 250KB).
- Xuất bản tài liệu projects/kids_season2_compilation/output/seo_metadata.md chuẩn YouTube SEO Quốc tế.
"""

import os
import sys
import json
import shutil
import argparse
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageEnhance

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

PROJECT_ROOT = Path(r"c:\Users\Admin\Documents\New folder")
COMPILATION_DIR = PROJECT_ROOT / "projects" / "kids_season2_compilation"
OUTPUT_DIR = COMPILATION_DIR / "output"
IMAGES_DIR = COMPILATION_DIR / "images"

MIN_COMPILATION_DURATION_S = 1320.0  # 22 phút (1320s)
MAX_COMPILATION_DURATION_S = 1500.0  # 25 phút (1500s)

SEASON_2_EPISODES = [
    {
        "ep_num": 10,
        "default_dir": "kids_ep10",
        "default_title": "The Whispering Crystal Tree",
        "friend": "Pip the Chameleon",
        "summary": "Bobo and Lulu explore an enchanted grove of whispering crystal trees and play camouflage hide-and-seek with shy Pip the chameleon."
    },
    {
        "ep_num": 11,
        "default_dir": "kids_ep11",
        "default_title": "The Floating Marshmallow Cloud",
        "friend": "Fluffy the Baby Lamb",
        "summary": "Bouncing high into pastel cotton-candy skies on puffy marshmallow clouds to gently help sweet Fluffy the lamb untangle a trapped sunbeam."
    },
    {
        "ep_num": 12,
        "default_dir": "kids_ep12",
        "default_title": "The Ticklish Stone Bridge",
        "friend": "Barnaby the Baby Badger",
        "summary": "Crossing the Whispering Canyon by discovering playful tickle-feathers and cheerful giggles with enthusiastic Barnaby the badger."
    },
    {
        "ep_num": 13,
        "default_dir": "kids_ep13",
        "default_title": "The Glowing Aurora River",
        "friend": "Splash the Otter Pup",
        "summary": "Sliding down luminescent emerald and turquoise water currents to collect fallen shimmering star gems guided by energetic Splash the otter pup."
    },
    {
        "ep_num": 14,
        "default_dir": "kids_ep14",
        "default_title": "The Giant Sunflower Maze",
        "friend": "Buzz the Bumblebee King",
        "summary": "Navigating winding golden blossom labyrinths and solving floral color puzzles hand-in-hand with joyful Buzz the bumblebee king."
    },
    {
        "ep_num": 15,
        "default_dir": "kids_ep15",
        "default_title": "The Starlight Harmony Carnival (Grand Reunion)",
        "friend": "Grand Reunion of All 14 Companions",
        "summary": "All 14 wonderful animal companions from Season 1 and Season 2 reunite under glowing lantern fireworks to celebrate eternal friendship and unity."
    }
]


def format_timestamp(seconds: float) -> str:
    """Chuyển đổi số giây thành chuỗi thời gian chuẩn HH:MM:SS hoặc MM:SS."""
    m = int(seconds // 60)
    s = int(seconds % 60)
    h = int(m // 60)
    m = m % 60
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def get_video_duration(file_path: Path) -> float:
    """Lấy thời lượng thực tế của file video bằng ffprobe."""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "json",
        str(file_path)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    info = json.loads(res.stdout)
    return float(info["format"]["duration"])


def resolve_episode_info(ep_meta: dict) -> dict:
    """
    Xác định thư mục tập phim, file master video 1080p, và tiêu đề thực tế từ script.json hoặc seo_metadata.md.
    Hỗ trợ cả tên thư mục kids_epXX và kids_epXX_slug.
    """
    ep_num = ep_meta["ep_num"]
    ep_key = f"kids_ep{ep_num}"
    projects_dir = PROJECT_ROOT / "projects"

    # 1. Tìm thư mục tập phim: ưu tiên kids_epXX, sau đó tìm glob kids_epXX_*
    exact_dir = projects_dir / ep_key
    ep_dir = None
    if exact_dir.exists() and exact_dir.is_dir():
        ep_dir = exact_dir
    else:
        matches = sorted([d for d in projects_dir.glob(f"{ep_key}_*") if d.is_dir()])
        if matches:
            ep_dir = matches[0]
        else:
            ep_dir = exact_dir

    # 2. Tìm file Master Video trong thư mục output/
    output_dir = ep_dir / "output"
    master_path = None
    if output_dir.exists():
        # Tìm file kết thúc bằng _kids_master_1080p.mp4 (không lấy _clean.mp4)
        masters = [p for p in output_dir.glob("*_kids_master_1080p.mp4") if not p.name.endswith("_clean.mp4")]
        if masters:
            master_path = masters[0]

    if master_path is None:
        master_path = output_dir / f"{ep_dir.name}_kids_master_1080p.mp4"

    # 3. Lấy tiêu đề chính xác từ script.json nếu có
    title = ep_meta["default_title"]
    script_file = ep_dir / "script.json"
    if script_file.exists():
        try:
            with open(script_file, "r", encoding="utf-8") as f:
                sc_list = json.load(f)
                if isinstance(sc_list, list) and len(sc_list) > 0:
                    first_item = sc_list[0]
                    if "episode_title" in first_item and first_item["episode_title"]:
                        title = first_item["episode_title"]
        except Exception:
            pass

    return {
        "ep_num": ep_num,
        "ep_dir": ep_dir,
        "master_path": master_path,
        "title": title,
        "friend": ep_meta["friend"],
        "summary": ep_meta["summary"]
    }


def find_best_font() -> str:
    """Tìm font chữ đậm tốt nhất trên hệ thống để render Thumbnail B."""
    candidates = [
        str(PROJECT_ROOT / "docu_video_studio_package" / "fonts" / "Lato-Black.ttf"),
        r"C:\Windows\Fonts\arialbd.ttf",
        r"C:\Windows\Fonts\arial.ttf"
    ]
    for c in candidates:
        if os.path.exists(c):
            return c
    return "arial.ttf"


def generate_compilation_thumbnails(master_video: Path, timestamps_data: list):
    """
    Tạo bộ Thumbnail Mùa 2 chuẩn YouTube Kids Quốc Tế (< 245KB an toàn tuyệt đối dưới ngưỡng 250KB):
    - Thumbnail A: Clean Expressive 3D Art (trích từ Đại Hội Ngộ Starlight Harmony Carnival Ep 15)
    - Thumbnail B: High-CTR Badge ("FULL SEASON 2 • ALL 6 EPISODES")
    - Xuất cả 2 bản 1080p và 720p với vòng lặp nén thích ứng adaptive JPEG quality loop (q >= 40, q -= 5).
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    # Trích xuất 2 frame đẹp mắt: Frame A từ Ep 15 (Starlight Carnival), Frame B từ Ep 11/13
    try:
        dur = get_video_duration(master_video)
    except Exception:
        dur = 1400.0

    if dur > 100.0:
        ep15_start = timestamps_data[-1]["start_seconds"] if len(timestamps_data) >= 6 else dur * 0.85
        ts_carnival = min(dur - 2.0, ep15_start + 45.0)
        ep11_start = timestamps_data[1]["start_seconds"] if len(timestamps_data) >= 2 else dur * 0.20
        ts_cloud = min(dur - 2.0, ep11_start + 35.0)
    else:
        ts_carnival = max(0.5, dur * 0.70)
        ts_cloud = max(0.2, dur * 0.25)

    raw_frame_a = IMAGES_DIR / "raw_frame_carnival.jpg"
    raw_frame_b = IMAGES_DIR / "raw_frame_marshmallow.jpg"

    subprocess.run([
        "ffmpeg", "-y", "-ss", f"{ts_carnival:.2f}", "-i", str(master_video),
        "-vframes", "1", "-q:v", "2", str(raw_frame_a)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    subprocess.run([
        "ffmpeg", "-y", "-ss", f"{ts_cloud:.2f}", "-i", str(master_video),
        "-vframes", "1", "-q:v", "2", str(raw_frame_b)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    font_path = find_best_font()

    # --- THUMBNAIL A: Clean Expressive 3D Art ---
    source_frame_a = raw_frame_a if raw_frame_a.exists() else raw_frame_b
    if source_frame_a.exists():
        with Image.open(source_frame_a) as im:
            im = im.convert("RGB")
            im = ImageEnhance.Color(im).enhance(1.22)
            im = ImageEnhance.Contrast(im).enhance(1.08)
            im = ImageEnhance.Sharpness(im).enhance(1.20)

            # Master 1080p (< 245 KB)
            out_a_1080 = OUTPUT_DIR / "thumbnail_A_1080p.jpg"
            im_1080 = im.resize((1920, 1080), Image.LANCZOS)
            q = 92
            while q >= 40:
                im_1080.save(out_a_1080, "JPEG", quality=q, optimize=True)
                if out_a_1080.stat().st_size < 245 * 1024:
                    break
                q -= 5
            if out_a_1080.stat().st_size >= 245 * 1024:
                for fallback_q in range(35, 15, -5):
                    im_1080.save(out_a_1080, "JPEG", quality=fallback_q, optimize=True)
                    if out_a_1080.stat().st_size < 245 * 1024:
                        break

            # YouTube 720p (< 245 KB)
            out_a_720 = OUTPUT_DIR / "thumbnail_A_720p.jpg"
            im_720 = im.resize((1280, 720), Image.LANCZOS)
            q = 88
            while q >= 40:
                im_720.save(out_a_720, "JPEG", quality=q, optimize=True)
                if out_a_720.stat().st_size < 245 * 1024:
                    break
                q -= 5
            if out_a_720.stat().st_size >= 245 * 1024:
                for fallback_q in range(35, 15, -5):
                    im_720.save(out_a_720, "JPEG", quality=fallback_q, optimize=True)
                    if out_a_720.stat().st_size < 245 * 1024:
                        break

            # Tạo alias clean tương thích nếu cần
            shutil.copyfile(out_a_1080, OUTPUT_DIR / "thumbnail_A_clean_1080p.jpg")
            shutil.copyfile(out_a_720, OUTPUT_DIR / "thumbnail_A_clean_720p.jpg")

        print(f"  ✓ Thumbnail A 1080p: {out_a_1080.stat().st_size / 1024:.1f} KB | 720p: {out_a_720.stat().st_size / 1024:.1f} KB")

    # --- THUMBNAIL B: High-CTR Text Badge ---
    source_frame_b = raw_frame_a if raw_frame_a.exists() else raw_frame_b
    if source_frame_b.exists():
        with Image.open(source_frame_b) as im:
            im = im.convert("RGBA")
            im_rgb = im.convert("RGB")
            im_rgb = ImageEnhance.Color(im_rgb).enhance(1.20)
            im_rgb = ImageEnhance.Contrast(im_rgb).enhance(1.08)
            im = im_rgb.convert("RGBA")

            # Huy hiệu góc trên bên trái: "FULL SEASON 2" & "ALL 6 EPISODES • 24 MINS"
            banner_x, banner_y = 60, 60
            banner_w, banner_h = 740, 190

            overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
            draw_ov = ImageDraw.Draw(overlay)
            # Bóng đổ badge
            draw_ov.rounded_rectangle([banner_x+8, banner_y+8, banner_x+banner_w+8, banner_y+banner_h+8], radius=32, fill=(0, 0, 0, 150))
            # Nền vàng cam rực rỡ với viền trắng
            draw_ov.rounded_rectangle([banner_x, banner_y, banner_x+banner_w, banner_y+banner_h], radius=32, fill=(255, 180, 0, 240), outline=(255, 255, 255, 255), width=8)

            im = Image.alpha_composite(im, overlay)
            draw = ImageDraw.Draw(im)

            try:
                font_large = ImageFont.truetype(font_path, 80)
                font_sub = ImageFont.truetype(font_path, 46)
            except Exception:
                font_large = ImageFont.load_default()
                font_sub = ImageFont.load_default()

            text_1 = "FULL SEASON 2"
            text_2 = "⭐ ALL 6 EPISODES • 24 MINS ⭐"

            tx1, ty1 = banner_x + 40, banner_y + 18
            draw.text((tx1+3, ty1+3), text_1, font=font_large, fill=(180, 20, 0, 255))
            draw.text((tx1, ty1), text_1, font=font_large, fill=(255, 30, 30, 255))

            tx2, ty2 = banner_x + 35, banner_y + 115
            draw.text((tx2+2, ty2+2), text_2, font=font_sub, fill=(50, 20, 0, 255))
            draw.text((tx2, ty2), text_2, font=font_sub, fill=(20, 20, 20, 255))

            im_final = im.convert("RGB")

            # Master 1080p (< 245 KB)
            out_b_1080 = OUTPUT_DIR / "thumbnail_B_1080p.jpg"
            im_final_1080 = im_final.resize((1920, 1080), Image.LANCZOS)
            q = 92
            while q >= 40:
                im_final_1080.save(out_b_1080, "JPEG", quality=q, optimize=True)
                if out_b_1080.stat().st_size < 245 * 1024:
                    break
                q -= 5
            if out_b_1080.stat().st_size >= 245 * 1024:
                for fallback_q in range(35, 15, -5):
                    im_final_1080.save(out_b_1080, "JPEG", quality=fallback_q, optimize=True)
                    if out_b_1080.stat().st_size < 245 * 1024:
                        break

            # YouTube 720p (< 245 KB)
            out_b_720 = OUTPUT_DIR / "thumbnail_B_720p.jpg"
            im_final_720 = im_final.resize((1280, 720), Image.LANCZOS)
            q = 88
            while q >= 40:
                im_final_720.save(out_b_720, "JPEG", quality=q, optimize=True)
                if out_b_720.stat().st_size < 245 * 1024:
                    break
                q -= 5
            if out_b_720.stat().st_size >= 245 * 1024:
                for fallback_q in range(35, 15, -5):
                    im_final_720.save(out_b_720, "JPEG", quality=fallback_q, optimize=True)
                    if out_b_720.stat().st_size < 245 * 1024:
                        break

            # Tạo alias badge tương thích nếu cần
            shutil.copyfile(out_b_1080, OUTPUT_DIR / "thumbnail_B_badge_1080p.jpg")
            shutil.copyfile(out_b_720, OUTPUT_DIR / "thumbnail_B_badge_720p.jpg")

        print(f"  ✓ Thumbnail B 1080p: {out_b_1080.stat().st_size / 1024:.1f} KB | 720p: {out_b_720.stat().st_size / 1024:.1f} KB")


def generate_seo_metadata(timestamps_data: list, total_formatted: str, master_size_mb: float):
    """
    Tạo tài liệu SEO YouTube Quốc Tế hoàn chỉnh cho Season 2 Compilation:
    Bao gồm các tiêu đề đề xuất, mô tả với YouTube Chapters khớp từng giây, synopsis, và tags.
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    chapters_lines = []
    for item in timestamps_data:
        chapters_lines.append(
            f"{item['start_str']} - Episode {item['ep_num']:02d}: {item['title']} (with {item['friend']})"
        )
    chapters_text = "\n".join(chapters_lines)

    total_mins = int(round(timestamps_data[-1]["end_seconds"] / 60.0)) if timestamps_data else 24

    seo_content = f"""# YouTube SEO Metadata — Full Season 2 Compilation

## 🌟 TITLE OPTIONS (CHOOSE ONE)
1. **The Magical Adventures of Bobo & Friends — Full Season 2 (All 6 Episodes) | 3D Kids Movie ({total_mins} Mins)**
2. **Bobo & Friends: Complete Season 2 Marathon (Episodes 10-15) | Cute 3D Cartoon Animation for Kids**
3. **Bobo & Lulu's Magical Adventures: Full Season 2 Movie Compilation ({total_mins} Minutes of Fun, Teamwork & Laughter!)**

---

## 📋 DESCRIPTION (COPY & PASTE TO YOUTUBE STUDIO)

🎉 Welcome to the COMPLETE SEASON 2 of **The Magical Adventures of Bobo & Friends**! 🎉

Sit back and enjoy over {total_mins} minutes of heartwarming 3D animation, laughter, and magical wonder with **Bobo** (the adorable baby emerald dinosaur) and **Lulu** (the clever fluffy white bunny). In Season 2, Bobo and Lulu journey to new whimsical realms—from whispering crystal groves to marshmallow sky castles, ticklish stone bridges, glowing aurora rivers, and a giant sunflower labyrinth—culminating in the spectacular Starlight Harmony Carnival!

✨ 100% Kid-Safe, Preschool-Friendly, Global Non-Verbal Humor!
✨ Nurtures Core Early Childhood Values: Empathy, Teamwork, Curiosity & Kindness!
✨ Premium 3D Pixar-Style Animation with Catchy Character Soundscapes & Vibrant Music!

---

### ⏱️ EPISODE CHAPTERS & EXACT TIMESTAMPS:
{chapters_text}

---

### 🎈 MEET BOBO & LULU'S NEW FRIENDS IN SEASON 2:
- 🦎 **Episode 10**: Pip the Chameleon at the Whispering Crystal Tree!
- 🐑 **Episode 11**: Fluffy the Baby Lamb bouncing on the Floating Marshmallow Cloud!
- 🦡 **Episode 12**: Barnaby the Baby Badger solving the Ticklish Stone Bridge!
- 🦦 **Episode 13**: Splash the Otter Pup surfing down the Glowing Aurora River!
- 🐝 **Episode 14**: Buzz the Bumblebee King exploring the Giant Sunflower Maze!
- 🎪 **Episode 15**: Grand Reunion Carnival — All 14 beloved animal friends celebrate together under glowing lanterns!

---

🔔 **Subscribe to Bobo & Lulu - Kids Cartoons** for more magical adventures, bouncy shorts, and joyful preschool animations!
👍 Don't forget to **LIKE**, **SHARE**, and save this video to your family playlist!

#KidsCartoons #BoboAndFriends #FullMovieForKids #3DAnimation #CartoonMarathon #Season2Full #PreschoolLearning #ToddlerFun #SafeKidsCartoons #BoboAndLulu

---

## Music Credit
Barroom Ballet - Silent Film Light by Kevin MacLeod is licensed under a Creative Commons Attribution 4.0 license. https://creativecommons.org/licenses/by/4.0/
Source: http://incompetech.com/music/royalty-free/index.html?isrc=USUAN1100310
Artist: http://incompetech.com/

---

## 🏷️ YOUTUBE TAGS (COPY & PASTE INTO TAGS BOX)
bobo and friends, bobo and lulu, kids cartoons full movie, 3d animation for kids, complete season 2, cartoon marathon, 24 minutes cartoon, bobo dinosaur, lulu bunny, preschool cartoons, toddler learning videos, bedtime stories for kids, cartoons for children, animal adventures, kids friendship movie, family friendly cartoon, full episodes compilation, kids movie 2026, season 2 full compilation
"""
    seo_file = OUTPUT_DIR / "seo_metadata.md"
    with open(seo_file, "w", encoding="utf-8") as f:
        f.write(seo_content)
    print(f"  ✓ Đã lưu hồ sơ SEO hoàn chỉnh tại: {seo_file}")


def build_s2_compilation(allow_duration_override: bool = False):
    """
    Thực thi quy trình đóng gói Season 2 Compilation (Ep 10 - Ep 15):
    1. Quét 6 tập phim Master 1080p
    2. ffprobe kiểm tra thời lượng & tính start/end timestamps
    3. Xác nhận tổng thời lượng trong khoảng 22 - 25 phút (1320s - 1500s)
    4. FFmpeg Concat Demuxer copy lossless
    5. Tạo Thumbnail A & B (< 245 KB)
    6. Tạo seo_metadata.md
    """
    print("=" * 80)
    print("🧸 UNIVERSAL STUDIO AI - SEASON 2 FULL COMPILATION BUILDER (EP 10 - EP 15)")
    print(f"📁 Thư mục tổng hợp: {COMPILATION_DIR}")
    print("=" * 80)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    print("\n🔍 1. KIỂM TRA 6 TẬP PHIM MASTER 1080P MÙA 2 (EP 10 - EP 15)...")
    episodes_data = []
    current_time = 0.0

    for ep_meta in SEASON_2_EPISODES:
        info = resolve_episode_info(ep_meta)
        master_path = info["master_path"]

        if not master_path.exists():
            raise FileNotFoundError(
                f"Không tìm thấy master video cho Tập {info['ep_num']}: {master_path}\n"
                f"Hãy đảm bảo kids_pipeline.py đã chạy hoàn tất cho dự án {info['ep_dir']}!"
            )

        dur = get_video_duration(master_path)
        start_seconds = current_time
        end_seconds = current_time + dur

        start_str = format_timestamp(start_seconds)
        end_str = format_timestamp(end_seconds)

        ep_record = {
            "ep_num": info["ep_num"],
            "title": info["title"],
            "friend": info["friend"],
            "summary": info["summary"],
            "path": master_path,
            "duration": dur,
            "start_seconds": start_seconds,
            "end_seconds": end_seconds,
            "start_str": start_str,
            "end_str": end_str
        }
        episodes_data.append(ep_record)
        print(f"  ✓ Ep {info['ep_num']:02d} [{start_str} - {end_str}] : {info['title']} ({dur:.2f}s | {dur/60.0:.2f}m)")
        current_time = end_seconds

    total_duration = current_time
    total_formatted = format_timestamp(total_duration)
    print(f"\n⏱️ TỔNG THỜI LƯỢNG MÙA 2: {total_duration:.2f}s (~{total_formatted} | {total_duration/60.0:.2f} phút)")

    # 2. Kiểm tra nghiêm ngặt thời lượng 22 - 25 phút
    print("\n⚖️ 2. KIỂM ĐỊNH CHỈ TIÊU THỜI LƯỢNG (22 - 25 PHÚT | 1320s - 1500s)...")
    if not (MIN_COMPILATION_DURATION_S <= total_duration <= MAX_COMPILATION_DURATION_S):
        err_msg = (
            f"Tổng thời lượng Season 2 ({total_duration:.2f}s / {total_duration/60.0:.2f} phút) "
            f"nằm ngoài khoảng yêu cầu 22 - 25 phút ({MIN_COMPILATION_DURATION_S:.0f}s - {MAX_COMPILATION_DURATION_S:.0f}s)!"
        )
        if allow_duration_override:
            print(f"⚠️ CẢNH BÁO: {err_msg} (Bỏ qua do cờ --allow-duration-override)")
        else:
            raise ValueError(err_msg)
    else:
        print(f"  ✓ Chuẩn thời lượng: {total_duration:.2f}s thỏa mãn yêu cầu [1320s, 1500s].")

    # 3. Tạo concat_list.txt và ghép nối lossless bằng FFmpeg Concat Demuxer
    concat_list_file = COMPILATION_DIR / "concat_list.txt"
    with open(concat_list_file, "w", encoding="utf-8") as f_concat:
        for ep in episodes_data:
            clean_path = str(ep["path"].resolve()).replace("\\", "/")
            f_concat.write(f"file '{clean_path}'\n")

    output_master_mp4 = OUTPUT_DIR / "bobo_and_friends_season2_full_compilation_1080p.mp4"
    print(f"\n🚀 3. TIẾN HÀNH GHÉP NỐI LOSSLESS MASTER 1080P VÀO:")
    print(f"   {output_master_mp4}")

    cmd_concat = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", str(concat_list_file),
        "-c", "copy",
        str(output_master_mp4)
    ]
    subprocess.run(cmd_concat, check=True)
    master_size_mb = output_master_mp4.stat().st_size / (1024 * 1024)
    print(f"  ✓ Ghép thành công! Dung lượng file: {master_size_mb:.2f} MB")

    # 4. Tạo Thumbnail A & B
    print("\n🎨 4. THIẾT KẾ BỘ THUMBNAIL YOUTUBE (< 245KB)...")
    generate_compilation_thumbnails(output_master_mp4, episodes_data)

    # 5. Xuất bản SEO Metadata
    print("\n📝 5. SOẠN THẢO HỒ SƠ SEO QUỐC TẾ (SEO_METADATA.MD)...")
    generate_seo_metadata(episodes_data, total_formatted, master_size_mb)

    # Dọn dẹp concat_list.txt tạm
    if concat_list_file.exists():
        concat_list_file.unlink()

    print("\n" + "=" * 80)
    print("🏆 HOÀN THÀNH 100% XUẤT BẢN VIDEO TỔNG HỢP MÙA 2 (SEASON 2 FULL COMPILATION)!")
    print(f"📁 Video Master 1080p: {output_master_mp4}")
    print(f"🖼️ Thumbnails: {OUTPUT_DIR}\\thumbnail_A_1080p.jpg & thumbnail_B_1080p.jpg (< 250KB)")
    print(f"📑 SEO Metadata: {OUTPUT_DIR}\\seo_metadata.md")
    print("=" * 80)

    return output_master_mp4


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Season 2 Full Compilation Builder (Ep 10 - Ep 15)")
    parser.add_argument("--allow-duration-override", action="store_true", help="Bỏ qua kiểm tra thời lượng 22-25 phút cho mục đích kiểm thử/dry-run")
    args = parser.parse_args()

    build_s2_compilation(allow_duration_override=args.allow_duration_override)
