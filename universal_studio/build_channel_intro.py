# -*- coding: utf-8 -*-
"""
build_channel_intro.py
Quy trình Tự động Hóa Sản Xuất Video Intro Kênh YouTube Kids Chính Thức
Series "The Magical Adventures of Bobo & Friends"
- Nhân vật tham chiếu: Bộ đôi chính Bobo & Lulu (projects/kids_series_shared/images/)
- File âm thanh: audio/bobopipi.wav (thời lượng 16.68s)
- Sinh 2 video shots 10s tiếp nối điện ảnh mượt mà qua Muse2API
- Cắt và ghép nối chuẩn xác 16.68s khớp 100% với file nhạc
- Tích hợp tiêu đề kênh nảy chữ hoạt hình (Bouncy Animated Intro Logo Banner)
- Xuất Master 1080p, Short 9:16 và Thumbnail rực rỡ < 250KB
"""

import os
import sys
import time
import json
import shutil
import subprocess
from pathlib import Path
from PIL import Image, ImageEnhance
from universal_studio.muse_client import MuseClient

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

PROJECT_ROOT = Path(r"c:\Users\Admin\Documents\New folder")
AUDIO_FILE = PROJECT_ROOT / "audio" / "bobopipi.wav"
INTRO_DIR = PROJECT_ROOT / "projects" / "kids_series_intro"
VIDEOS_DIR = INTRO_DIR / "videos"
OUTPUT_DIR = INTRO_DIR / "output"
IMAGES_DIR = INTRO_DIR / "images"

DUO_REF = PROJECT_ROOT / "projects" / "kids_series_shared" / "images" / "char_bobo_and_lulu_duo.jpg"

PROMPT_SHOT_0 = (
    "[Character Reference] 3D Pixar Disney feature animation style. "
    "Official YouTube channel animated intro opener. Wide establishing to medium tracking shot of cute emerald green "
    "baby T-Rex dinosaur Bobo wearing a red adventure hat and adorable fluffy white bunny Lulu with long ears and blue eyes. "
    "They joyfully leap out together onto a sparkling rainbow hill with colorful flowers and glowing mushrooms, "
    "waving their hands enthusiastically towards the camera with huge happy smiles and sparkling eyes, welcoming kids. "
    "Ultra vibrant candy colors, soft volumetric sunbeams, playful whimsical magical atmosphere, cinematic 8k resolution --ar 16:9"
)

PROMPT_SHOT_1 = (
    "3D Pixar Disney feature animation style. "
    "Dynamic camera push-in and low-angle celebration. Bobo the emerald baby T-Rex and Lulu the fluffy white bunny "
    "happily dancing, spinning and laughing together on the rainbow hill, sparkling magical golden confetti and colorful "
    "stars swirling in the air, joyful cute cartoon expressions, cinematic lighting, 8k resolution --ar 16:9"
)

def get_audio_duration(path: Path) -> float:
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(json.loads(res.stdout)["format"]["duration"])

def run():
    print("=" * 80)
    print("🎬 KHỞI ĐỘNG SẢN XUẤT VIDEO INTRO KÊNH CHÍNH THỨC: BOBO & LULU")
    print("=" * 80)

    INTRO_DIR.mkdir(parents=True, exist_ok=True)
    VIDEOS_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    IMAGES_DIR.mkdir(parents=True, exist_ok=True)

    if not AUDIO_FILE.exists():
        raise FileNotFoundError(f"Không tìm thấy file audio: {AUDIO_FILE}")

    audio_dur = get_audio_duration(AUDIO_FILE)
    print(f"🎵 Nhạc nền Intro: {AUDIO_FILE.name} (Thời lượng: {audio_dur:.2f}s)")

    client = MuseClient()
    if not client.is_alive():
        raise RuntimeError("Muse2API gateway không khả dụng!")

    # 1. Sinh Shot 0 (10s)
    shot_0_path = VIDEOS_DIR / "intro_shot_0.mp4"
    if not shot_0_path.exists() or shot_0_path.stat().st_size < 10000:
        print("\n🚀 1. Đang sinh Shot 0 (10s) - Cảnh chào mở màn Bobo & Lulu...")
        client.generate_video(
            prompt=PROMPT_SHOT_0,
            duration=10,
            aspect_ratio="16:9",
            reference_image=str(DUO_REF.resolve()),
            output_path=str(shot_0_path)
        )
    print(f"  ✓ Shot 0 hoàn tất: {shot_0_path} ({shot_0_path.stat().st_size / 1024:.1f} KB)")

    # 2. Trích xuất Last Frame từ Shot 0 làm First Frame tiếp nối cho Shot 1
    last_frame_shot_0 = IMAGES_DIR / "shot_0_last_frame.jpg"
    print("\n📸 2. Trích xuất khung hình cuối cùng của Shot 0...")
    subprocess.run([
        "ffmpeg", "-y", "-sseof", "-0.1", "-i", str(shot_0_path),
        "-vframes", "1", "-q:v", "2", str(last_frame_shot_0)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"  ✓ Đã trích xuất Start Frame tiếp nối: {last_frame_shot_0}")

    # 3. Sinh Shot 1 (10s) tiếp nối điện ảnh
    shot_1_path = VIDEOS_DIR / "intro_shot_1.mp4"
    if not shot_1_path.exists() or shot_1_path.stat().st_size < 10000:
        print("\n🚀 3. Đang sinh Shot 1 (10s) - Màn ăn mừng & nhảy múa...")
        client.generate_video(
            prompt=PROMPT_SHOT_1,
            duration=10,
            aspect_ratio="16:9",
            reference_image=str(last_frame_shot_0.resolve()),
            output_path=str(shot_1_path)
        )
    print(f"  ✓ Shot 1 hoàn tất: {shot_1_path} ({shot_1_path.stat().st_size / 1024:.1f} KB)")

    # 4. Cắt Shot 1 đúng thời lượng phần dư (audio_dur - 10.0s)
    remain_dur = max(2.0, audio_dur - 10.0)
    shot_1_trimmed = VIDEOS_DIR / "intro_shot_1_trimmed.mp4"
    print(f"\n✂️ 4. Cắt Shot 1 chơi đúng {remain_dur:.2f}s để tổng video khớp trọn {audio_dur:.2f}s...")
    subprocess.run([
        "ffmpeg", "-y", "-i", str(shot_1_path),
        "-t", f"{remain_dur:.2f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-an", str(shot_1_trimmed)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Chuẩn hóa Shot 0 bỏ audio gốc
    shot_0_clean = VIDEOS_DIR / "intro_shot_0_clean.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-i", str(shot_0_path),
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-an", str(shot_0_clean)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 5. Ghép nối 2 shot lại với nhau
    concat_txt = VIDEOS_DIR / "concat_list.txt"
    with open(concat_txt, "w", encoding="utf-8") as f:
        f.write(f"file '{str(shot_0_clean.resolve()).replace(chr(92), '/')}'\n")
        f.write(f"file '{str(shot_1_trimmed.resolve()).replace(chr(92), '/')}'\n")

    unmixed_video = VIDEOS_DIR / "intro_unmixed.mp4"
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
        "-c", "copy", str(unmixed_video)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 6. Tạo file phụ đề tiêu đề Intro nảy chữ hoạt hình (Animated Title Banner)
    ass_intro_file = INTRO_DIR / "intro_title_banner.ass"
    fade_out_start = max(1.0, audio_dur - 1.2)
    ass_content = f"""[Script Info]
Title: Bobo & Lulu Official Intro Banner
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: TitleTop,Comic Sans MS,88,&H0000FFFF,&H000000FF,&H00000000,&H90000000,1,0,0,0,100,100,2,0,1,9,4,8,80,80,120,1
Style: SubTitle,Comic Sans MS,50,&H00FFFFFF,&H000000FF,&H00000000,&H90000000,1,0,0,0,100,100,2,0,1,7,3,8,80,80,220,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.80,0:00:{fade_out_start:05.2f},TitleTop,,0,0,0,,{{\\pos(960,140)\\c&H0000FFFF&\\t(0,180,\\fscx120\\fscy120)\\t(180,320,\\fscx100\\fscy100)}}★ BOBO & LULU ★
Dialogue: 0,0:00:01.20,0:00:{fade_out_start:05.2f},SubTitle,,0,0,0,,{{\\pos(960,230)\\c&H00FFFFFF&\\t(0,180,\\fscx115\\fscy115)\\t(180,300,\\fscx100\\fscy100)}}The Magical Adventures
"""
    with open(ass_intro_file, "w", encoding="utf-8") as f:
        f.write(ass_content)

    # 7. Hòa âm nhạc nền bobopipi.wav và dập tiêu đề Intro vào Video Master 1080p
    final_master_mp4 = OUTPUT_DIR / "bobo_lulu_channel_intro_1080p.mp4"
    clean_ass = str(ass_intro_file.resolve()).replace("\\", "/").replace(":", "\\:")
    audio_fade_start = max(1.0, audio_dur - 0.8)

    print("\n🎵 7. Hòa âm bobopipi.wav và dập tiêu đề Intro hoạt hình vào Master 1080p...")
    cmd_master = [
        "ffmpeg", "-y",
        "-i", str(unmixed_video),
        "-i", str(AUDIO_FILE),
        "-vf", f"ass='{clean_ass}'",
        "-af", f"afade=t=in:st=0:d=0.15,afade=t=out:st={audio_fade_start:.2f}:d=0.75,loudnorm=I=-14:TP=-1.0:LRA=11",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
        "-shortest",
        str(final_master_mp4)
    ]
    subprocess.run(cmd_master, check=True)
    print(f"  ✓ Video Intro Master 1080p hoàn tất: {final_master_mp4} ({final_master_mp4.stat().st_size / (1024*1024):.2f} MB)")

    # 8. Xuất bản video YouTube Short 9:16 (1080x1920) cho Intro
    short_9x16_mp4 = OUTPUT_DIR / "bobo_lulu_channel_intro_short_9x16.mp4"
    print("\n📱 8. Xuất YouTube Short 9:16 cho Intro...")
    filter_short = (
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
        "boxblur=25:5,eq=saturation=1.25:brightness=-0.05[bg];"
        "[0:v]scale=1080:810:force_original_aspect_ratio=increase,crop=1080:810,"
        "eq=saturation=1.10:contrast=1.04[fg];"
        "[bg][fg]overlay=0:(H-h)/2,format=yuv420p[vout]"
    )
    cmd_short = [
        "ffmpeg", "-y",
        "-i", str(final_master_mp4),
        "-filter_complex", filter_short,
        "-map", "[vout]", "-map", "0:a",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "copy",
        str(short_9x16_mp4)
    ]
    subprocess.run(cmd_short, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"  ✓ Video Intro Short 9:16 hoàn tất: {short_9x16_mp4}")

    # 9. Xuất Thumbnail Intro 720p (< 250KB)
    print("\n🖼️ 9. Xuất Thumbnail Intro...")
    raw_thumb = IMAGES_DIR / "raw_intro_thumb.jpg"
    subprocess.run([
        "ffmpeg", "-y", "-ss", "00:00:04.50", "-i", str(final_master_mp4),
        "-vframes", "1", "-q:v", "2", str(raw_thumb)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if raw_thumb.exists():
        with Image.open(raw_thumb) as im:
            im = im.convert("RGB")
            im = ImageEnhance.Color(im).enhance(1.20)
            im = ImageEnhance.Contrast(im).enhance(1.08)
            im_720 = im.resize((1280, 720), Image.LANCZOS)
            out_thumb = OUTPUT_DIR / "intro_thumbnail_720p.jpg"
            q = 88
            while q >= 50:
                im_720.save(out_thumb, "JPEG", quality=q, optimize=True)
                if out_thumb.stat().st_size < 245 * 1024:
                    break
                q -= 5
            print(f"  ✓ Thumbnail 720p hoàn tất: {out_thumb} ({out_thumb.stat().st_size / 1024:.1f} KB)")

    print("\n" + "=" * 80)
    print("🏆 HOÀN THÀNH 100% SẢN XUẤT VIDEO INTRO KÊNH!")
    print(f"📁 Video Master 1080p: {final_master_mp4}")
    print(f"📱 Video Short 9:16:   {short_9x16_mp4}")
    print(f"🖼️ Thumbnail:          {OUTPUT_DIR / 'intro_thumbnail_720p.jpg'}")
    print(f"⏱️ Khớp chuẩn thời lượng nhạc: {audio_dur:.2f}s")
    print("=" * 80)

if __name__ == "__main__":
    run()
