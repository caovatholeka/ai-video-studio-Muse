# -*- coding: utf-8 -*-
"""
universal_studio/build_kids_compilation.py
Tự động hóa đóng gói Video Tổng Hợp Toàn Bộ Mùa 1 (Season 1 Compilation)
cho Series Hoạt Hình 3D "The Magical Adventures of Bobo & Friends"
- Nối liền 9 tập phim Master 1080p bằng FFmpeg lossless copy
- Đo đạc chính xác Timestamps từng tập cho YouTube Chapters
- Tạo bộ Thumbnail A (Clean 3D Art) & B (Badge High-CTR) chuẩn YouTube < 250KB
- Xuất bản tài liệu SEO Quốc tế hoàn chỉnh kèm Mục lục thời gian
"""

import os
import sys
import json
import shutil
import subprocess
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

PROJECT_ROOT = Path(r"c:\Users\Admin\Documents\New folder")
COMPILATION_DIR = PROJECT_ROOT / "projects" / "kids_season1_compilation"
OUTPUT_DIR = COMPILATION_DIR / "output"
IMAGES_DIR = COMPILATION_DIR / "images"

EPISODES = [
    {
        "ep_num": 1,
        "title": "The Magic Glowing Strawberry",
        "friend": "Pipi the Flying Squirrel",
        "path": PROJECT_ROOT / "projects" / "kids_ep01_magic_strawberry" / "output" / "kids_ep01_magic_strawberry_kids_master_1080p.mp4",
        "summary": "Bobo and Lulu climb the giant mushroom mountain to pick glowing strawberries and make friends with playful Pipi the flying squirrel."
    },
    {
        "ep_num": 2,
        "title": "The Lost Baby Sea Turtle",
        "friend": "Titi the Baby Sea Turtle",
        "path": PROJECT_ROOT / "projects" / "kids_ep02_lost_baby_turtle" / "output" / "kids_ep02_lost_baby_turtle_kids_master_1080p.mp4",
        "summary": "Bobo and Lulu help little Titi navigate across crystal sandy shores and shimmering bubble fields to reunite safely with mama turtle."
    },
    {
        "ep_num": 3,
        "title": "The Rainbow Cloud Kite",
        "friend": "Kiki the Bluebird",
        "path": PROJECT_ROOT / "projects" / "kids_ep03_rainbow_cloud_kite" / "output" / "kids_ep03_rainbow_cloud_kite_kids_master_1080p.mp4",
        "summary": "Building a giant kite to soar high into the pastel sky and catch seven-colored rainbow clouds with clever Kiki the bluebird."
    },
    {
        "ep_num": 4,
        "title": "The Singing Crystal Cave",
        "friend": "Momi the Musical Panda",
        "path": PROJECT_ROOT / "projects" / "kids_ep04_singing_crystal_cave" / "output" / "kids_ep04_singing_crystal_cave_kids_master_1080p.mp4",
        "summary": "Exploring glowing crystal caverns and solving musical stone chime puzzles with cheerful Momi the panda."
    },
    {
        "ep_num": 5,
        "title": "The Giant Bubble Rescue",
        "friend": "Nunu the Gentle Hedgehog",
        "path": PROJECT_ROOT / "projects" / "kids_ep05_giant_bubble_rescue" / "output" / "kids_ep05_giant_bubble_rescue_kids_master_1080p.mp4",
        "summary": "Teaming up with gentle Nunu to carefully rescue a floating water bubble from thorny branches using soft moss cushions."
    },
    {
        "ep_num": 6,
        "title": "The First Snow Festival",
        "friend": "Pupu the Cute Penguin",
        "path": PROJECT_ROOT / "projects" / "kids_ep06_first_snow_festival" / "output" / "kids_ep06_first_snow_festival_kids_master_1080p.mp4",
        "summary": "Ice skating on a frozen peppermint candy lake and building a sparkling giant snowman with joyful Pupu the penguin."
    },
    {
        "ep_num": 7,
        "title": "The Glowing Flower Garden",
        "friend": "Bibi the Honeybee",
        "path": PROJECT_ROOT / "projects" / "kids_ep07_glowing_flower_garden" / "output" / "kids_ep07_glowing_flower_garden_kids_master_1080p.mp4",
        "summary": "Sprinkling magic morning dew to bring a sleeping meadow back to life with glowing nighttime flowers alongside sweet Bibi."
    },
    {
        "ep_num": 8,
        "title": "The Floating Island Picnic",
        "friend": "Titi the Golden Monkey",
        "path": PROJECT_ROOT / "projects" / "kids_ep08_floating_island_picnic" / "output" / "kids_ep08_floating_island_picnic_kids_master_1080p.mp4",
        "summary": "Gliding across rainbow waterfalls to enjoy a sunny tropical fruit picnic high above the clouds with cheeky monkey Titi."
    },
    {
        "ep_num": 9,
        "title": "The Star Catcher Night (Grand Reunion)",
        "friend": "All 8 Animal Companions",
        "path": PROJECT_ROOT / "projects" / "kids_ep09_star_catcher_night" / "output" / "kids_ep09_star_catcher_night_kids_master_1080p.mp4",
        "summary": "All 10 friends gather on a glowing hilltop under a magical meteor shower to catch wishing stars and celebrate eternal friendship."
    }
]


def format_timestamp(seconds: float) -> str:
    m = int(seconds // 60)
    s = int(seconds % 60)
    h = int(m // 60)
    m = m % 60
    if h > 0:
        return f"{h:02d}:{m:02d}:{s:02d}"
    return f"{m:02d}:{s:02d}"


def get_video_duration(file_path: Path) -> float:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "json",
        str(file_path)
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(json.loads(res.stdout)["format"]["duration"])


def build_compilation():
    print("=" * 80)
    print("🎬 KHỞI ĐỘNG XÂY DỰNG VIDEO TỔNG HỢP MÙA 1 (SEASON 1 FULL COMPILATION)")
    print("=" * 80)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Kiểm tra các tập phim và tính toán thời lượng & timestamps
    print("\n🔍 1. KIỂM TRA 9 TẬP PHIM MASTER 1080P...")
    concat_list_file = COMPILATION_DIR / "concat_list.txt"
    timestamps_data = []
    current_time = 0.0

    with open(concat_list_file, "w", encoding="utf-8") as f_concat:
        for ep in EPISODES:
            p = ep["path"]
            if not p.exists():
                raise FileNotFoundError(f"Không tìm thấy tập phim: {p}")
            dur = get_video_duration(p)
            ts_str = format_timestamp(current_time)
            timestamps_data.append({
                "ep_num": ep["ep_num"],
                "title": ep["title"],
                "friend": ep["friend"],
                "summary": ep["summary"],
                "timestamp_str": ts_str,
                "start_seconds": current_time,
                "duration": dur
            })
            print(f"  ✓ Ep {ep['ep_num']:02d} [{ts_str}] : {ep['title']} ({dur:.2f}s)")
            clean_path = str(p.resolve()).replace("\\", "/")
            f_concat.write(f"file '{clean_path}'\n")
            current_time += dur

    total_duration = current_time
    total_formatted = format_timestamp(total_duration)
    print(f"\n⏱️ TỔNG THỜI LƯỢNG MÙA 1: {total_duration:.2f}s (~{total_formatted})")

    # 2. Ghép nối lossless bằng FFmpeg Concat Demuxer
    output_master_mp4 = OUTPUT_DIR / "bobo_and_friends_season1_full_compilation_1080p.mp4"
    print(f"\n🚀 2. TIẾN HÀNH GHÉP NỐI LOSSLESS 1080P VÀO:")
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

    # 3. Tạo Thumbnail A (Clean 3D Art) & Thumbnail B (High-CTR Text Badge)
    print("\n🎨 3. THIẾT KẾ BỘ THUMBNAIL YOUTUBE (< 250KB)...")
    generate_compilation_thumbnails(output_master_mp4, timestamps_data)

    # 4. Xuất bản tài liệu SEO Quốc Tế
    print("\n📝 4. SOẠN THẢO HỒ SƠ SEO QUỐC TẾ (SEO_METADATA.MD)...")
    generate_seo_metadata(timestamps_data, total_formatted, master_size_mb)

    # Dọn dẹp concat_list tạm
    if concat_list_file.exists():
        concat_list_file.unlink()

    print("\n" + "=" * 80)
    print("🏆 HOÀN THÀNH 100% XUẤT BẢN VIDEO TỔNG HỢP MÙA 1!")
    print(f"📁 Video Master 1080p: {output_master_mp4}")
    print(f"🖼️ Thumbnails: {OUTPUT_DIR}\\thumbnail_A_720p.jpg & thumbnail_B_720p.jpg (< 250KB)")
    print(f"📑 SEO Metadata: {OUTPUT_DIR}\\seo_metadata.md")
    print("=" * 80)


def generate_compilation_thumbnails(master_video: Path, timestamps_data: list):
    # Trích xuất 1 frame ấn tượng nhất từ Ep 9 (Đại hội ngộ dưới mưa sao băng) và 1 frame từ Ep 1 / Ep 8
    # Frame 1: Ep 9 Grand Reunion (thời điểm ~33m 30s)
    ts_reunion = timestamps_data[8]["start_seconds"] + 65.0
    # Frame 2: Ep 1 / Ep 8 Picnic (thời điểm ~29m 10s)
    ts_picnic = timestamps_data[7]["start_seconds"] + 45.0

    raw_frame_a = IMAGES_DIR / "raw_frame_reunion.jpg"
    raw_frame_b = IMAGES_DIR / "raw_frame_picnic.jpg"

    subprocess.run([
        "ffmpeg", "-y", "-ss", f"{ts_reunion:.2f}", "-i", str(master_video),
        "-vframes", "1", "-q:v", "2", str(raw_frame_a)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    subprocess.run([
        "ffmpeg", "-y", "-ss", f"{ts_picnic:.2f}", "-i", str(master_video),
        "-vframes", "1", "-q:v", "2", str(raw_frame_b)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    font_path = r"C:\Windows\Fonts\arialbd.ttf"
    if not os.path.exists(font_path):
        font_path = r"C:\Windows\Fonts\arial.ttf"

    # THUMBNAIL A: Clean Expressive 3D Art (Đại hội ngộ tất cả bạn bè lấp lánh sao băng)
    if raw_frame_a.exists():
        with Image.open(raw_frame_a) as im:
            im = im.convert("RGB")
            im = ImageEnhance.Color(im).enhance(1.22)
            im = ImageEnhance.Contrast(im).enhance(1.08)
            im = ImageEnhance.Sharpness(im).enhance(1.20)

            # Master 1080p
            im_1080 = im.resize((1920, 1080), Image.LANCZOS)
            im_1080.save(OUTPUT_DIR / "thumbnail_A_clean_1080p.jpg", "JPEG", quality=92, optimize=True)

            # YouTube 720p < 250KB
            im_720 = im.resize((1280, 720), Image.LANCZOS)
            q = 88
            while q >= 50:
                im_720.save(OUTPUT_DIR / "thumbnail_A_clean_720p.jpg", "JPEG", quality=q, optimize=True)
                if (OUTPUT_DIR / "thumbnail_A_clean_720p.jpg").stat().st_size < 245 * 1024:
                    break
                q -= 5
        print(f"  ✓ Thumbnail A (Clean 3D Art): {(OUTPUT_DIR / 'thumbnail_A_clean_720p.jpg').stat().st_size / 1024:.1f} KB")

    # THUMBNAIL B: High-CTR Badge (Thêm Huy hiệu Nổi Bật: "FULL SEASON 1 • 36 MINS")
    if raw_frame_a.exists():
        with Image.open(raw_frame_a) as im:
            im = im.convert("RGBA")
            im_rgb = im.convert("RGB")
            im_rgb = ImageEnhance.Color(im_rgb).enhance(1.20)
            im_rgb = ImageEnhance.Contrast(im_rgb).enhance(1.08)
            im = im_rgb.convert("RGBA")

            # Vẽ Badge nổi bật ở góc trên bên trái
            w, h = im.size
            draw = ImageDraw.Draw(im)

            # Banner Top-Left: "FULL SEASON 1" & "ALL 9 EPISODES"
            banner_x, banner_y = 60, 60
            banner_w, banner_h = 720, 190

            # Nền bo góc mềm mại màu vàng cam ấm áp với viền trắng
            overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
            draw_ov = ImageDraw.Draw(overlay)
            # Bóng đổ badge
            draw_ov.rounded_rectangle([banner_x+8, banner_y+8, banner_x+banner_w+8, banner_y+banner_h+8], radius=32, fill=(0, 0, 0, 150))
            # Hộp chính
            draw_ov.rounded_rectangle([banner_x, banner_y, banner_x+banner_w, banner_y+banner_h], radius=32, fill=(255, 185, 0, 240), outline=(255, 255, 255, 255), width=8)

            im = Image.alpha_composite(im, overlay)
            draw = ImageDraw.Draw(im)

            font_large = ImageFont.truetype(font_path, 80)
            font_sub = ImageFont.truetype(font_path, 48)

            # Chữ "FULL SEASON 1" viền đỏ đậm
            text_1 = "FULL SEASON 1"
            text_2 = "⭐ ALL 9 EPISODES • 36 MINS ⭐"

            # Vẽ text 1 với shadow
            tx1, ty1 = banner_x + 40, banner_y + 18
            draw.text((tx1+3, ty1+3), text_1, font=font_large, fill=(180, 20, 0, 255))
            draw.text((tx1, ty1), text_1, font=font_large, fill=(255, 30, 30, 255))

            # Vẽ text 2
            tx2, ty2 = banner_x + 35, banner_y + 115
            draw.text((tx2+2, ty2+2), text_2, font=font_sub, fill=(50, 20, 0, 255))
            draw.text((tx2, ty2), text_2, font=font_sub, fill=(20, 20, 20, 255))

            im_final = im.convert("RGB")
            im_final_1080 = im_final.resize((1920, 1080), Image.LANCZOS)
            im_final_1080.save(OUTPUT_DIR / "thumbnail_B_badge_1080p.jpg", "JPEG", quality=92, optimize=True)

            im_final_720 = im_final.resize((1280, 720), Image.LANCZOS)
            q = 88
            while q >= 50:
                im_final_720.save(OUTPUT_DIR / "thumbnail_B_badge_720p.jpg", "JPEG", quality=q, optimize=True)
                if (OUTPUT_DIR / "thumbnail_B_badge_720p.jpg").stat().st_size < 245 * 1024:
                    break
                q -= 5
        print(f"  ✓ Thumbnail B (High-CTR Badge): {(OUTPUT_DIR / 'thumbnail_B_badge_720p.jpg').stat().st_size / 1024:.1f} KB")


def generate_seo_metadata(timestamps_data: list, total_formatted: str, master_size_mb: float):
    chapters_text = "\n".join([f"{item['timestamp_str']} - Episode {item['ep_num']:02d}: {item['title']} ({item['friend']})" for item in timestamps_data])

    seo_content = f"""# YouTube SEO Metadata — Full Season 1 Compilation

## 🌟 TITLE OPTIONS (CHOOSE ONE)
1. **The Magical Adventures of Bobo & Friends — Full Season 1 (All 9 Episodes) | 3D Kids Movie (36 Mins)**
2. **Bobo & Friends: Complete Season 1 Marathon (All Episodes 1-9) | Cute 3D Cartoon Animation for Kids**
3. **Bobo & Lulu's Magical Adventures: Full Movie Compilation (36 Minutes of Fun & Friendship!)**

---

## 📋 DESCRIPTION (COPY & PASTE TO YOUTUBE STUDIO)

🎉 Welcome to the COMPLETE SEASON 1 of **The Magical Adventures of Bobo & Friends**! 🎉

Sit back and enjoy over 36 minutes of heartwarming adventures, colorful magic, and joyful laughter with **Bobo** (the adorable baby emerald T-Rex) and **Lulu** (the clever fluffy white bunny). In this full movie compilation, Bobo and Lulu journey across enchanted wonderlands, solve puzzles, and make 8 wonderful new animal friends!

✨ 100% Kid-Safe, Preschool-Friendly, Family Fun!
✨ Promotes Kindness, Teamwork, Curiosity, and Problem-Solving!
✨ Stunning 3D Pixar-Style Animation with Catchy Dialogue & Vibrant Music!

---

### ⏱️ EPISODE CHAPTERS & TIMESTAMPS:
{chapters_text}

---

### 🎈 MEET THE FRIENDS IN SEASON 1:
- 🍓 **Episode 01**: Pipi the playful Flying Squirrel at the Giant Mushroom Peak!
- 🐢 **Episode 02**: Titi the lost Baby Sea Turtle on the Crystal Bubble Beach!
- 🪁 **Episode 03**: Kiki the clever Bluebird flying the Rainbow Cloud Kite!
- 🎵 **Episode 04**: Momi the sweet Panda in the Singing Crystal Cave!
- 🎈 **Episode 05**: Nunu the gentle Hedgehog rescuing the Giant Floating Bubble!
- ⛄ **Episode 06**: Pupu the happy Penguin at the Frozen Candy Lake Snow Festival!
- 🌸 **Episode 07**: Bibi the golden Honeybee reviving the Glowing Flower Meadow!
- 🍌 **Episode 08**: Titi the cheeky Golden Monkey on the Rainbow Floating Island!
- 🌠 **Episode 09**: Grand Reunion — All 10 friends catching wishing stars together!

---

🔔 **Subscribe to Bobo & Lulu - Kids Cartoons** for brand new seasons, fun shorts, and preschool learning adventures!
👍 Don't forget to **LIKE**, **SHARE**, and save this video to your family playlist!

#KidsCartoons #BoboAndFriends #FullMovieForKids #3DAnimation #CartoonMarathon #PreschoolLearning #ToddlerFun #SafeKidsCartoons #CompilationForKids #Season1Full

---

## 🏷️ YOUTUBE TAGS (COPY & PASTE INTO TAGS BOX)
bobo and friends, bobo and lulu, kids cartoons full movie, 3d animation for kids, complete season 1, cartoon marathon, 30 minutes cartoon, bobo dinosaur, lulu bunny, preschool cartoons, toddler learning videos, bedtime stories for kids, cartoons for children, animal adventures, kids friendship movie, family friendly cartoon, full episodes compilation, kids movie 2026
"""
    seo_file = OUTPUT_DIR / "seo_metadata.md"
    with open(seo_file, "w", encoding="utf-8") as f:
        f.write(seo_content)
    print(f"  ✓ Đã lưu hồ sơ SEO hoàn chỉnh tại: {seo_file}")


if __name__ == "__main__":
    build_compilation()
