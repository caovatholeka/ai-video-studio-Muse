# -*- coding: utf-8 -*-
"""
universal_studio/intro_manager.py
Bộ Quản Lý & Tích Hợp Intro Kênh Hoạt Hình Bobo & Lulu
1. Cắt Video 1 (Shot 0) lấy đoạn sau khớp chuẩn với thời lượng nhạc Intro rút ngắn (~8.5s).
2. Tích hợp phụ đề tiêu đề kênh hoạt hình nảy chữ.
3. Ghép Intro vào phim chính: Intro chạy hết -> Đợi 1 giây (Hold frame) -> Hiệu ứng Push Blur (hblur) mượt mà vào phim chính.
"""

import os
import sys
import json
import subprocess
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

PROJECT_ROOT = Path(r"c:\Users\Admin\Documents\New folder")
RAW_SHOT_0 = PROJECT_ROOT / "projects" / "kids_series_intro" / "videos" / "intro_shot_0.mp4"
AUDIO_FILE = PROJECT_ROOT / "audio" / "bobopipi.wav"
OUTPUT_DIR = PROJECT_ROOT / "projects" / "kids_series_intro" / "output"

def get_duration(path: Path) -> float:
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(path)]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(json.loads(res.stdout)["format"]["duration"])

def build_compact_intro(target_audio_dur: float = 8.50, font_name: str = "Comic Sans MS") -> Path:
    """
    Rút ngắn Intro theo đúng chỉ đạo:
    - Lấy nhạc ~8.5 giây (hoặc thời lượng nhạc thực tế nếu file đã cắt).
    - Video 1 (Shot 0) dài 10s: cắt bỏ đoạn đầu, lấy từ (10.0 - audio_dur) đến 10.0s.
    - Dập tiêu đề nảy chữ '★ BOBO & LULU ★'
    """
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    
    # Kiểm tra thời lượng file audio hiện tại
    actual_audio_dur = get_duration(AUDIO_FILE)
    if actual_audio_dur < 12.0:
        # File đã được người dùng cắt sẵn
        use_dur = actual_audio_dur
        print(f"🎵 Nhạc Intro đã cắt sẵn: {use_dur:.2f}s")
        trimmed_audio = AUDIO_FILE
    else:
        # File gốc 16.68s, cắt lấy đoạn đầu hơn 8 giây (~8.50s)
        use_dur = target_audio_dur
        trimmed_audio = OUTPUT_DIR / f"intro_music_{use_dur:.2f}s.wav"
        print(f"🎵 Cắt file nhạc bobopipi.wav lấy đoạn vàng {use_dur:.2f}s...")
        subprocess.run([
            "ffmpeg", "-y", "-i", str(AUDIO_FILE),
            "-t", f"{use_dur:.2f}",
            "-af", f"afade=t=in:st=0:d=0.15,afade=t=out:st={use_dur-0.5:.2f}:d=0.5",
            str(trimmed_audio)
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Video 1 dài 10s: Cắt bỏ đoạn đầu, lấy từ (10.0 - use_dur) đến hết
    video_dur = get_duration(RAW_SHOT_0)
    start_offset = max(0.0, video_dur - use_dur)
    print(f"✂️ Video 1 gốc dài {video_dur:.2f}s: Cắt bỏ {start_offset:.2f}s đầu, lấy {use_dur:.2f}s đuôi...")

    trimmed_video_raw = OUTPUT_DIR / "intro_shot_0_trimmed_raw.mp4"
    subprocess.run([
        "ffmpeg", "-y",
        "-ss", f"{start_offset:.2f}",
        "-i", str(RAW_SHOT_0),
        "-t", f"{use_dur:.2f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-an", str(trimmed_video_raw)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Tạo ASS Subtitle cho Intro rút gọn
    ass_file = OUTPUT_DIR / "compact_intro_title.ass"
    fade_end = max(1.0, use_dur - 0.4)
    ass_content = f"""[Script Info]
Title: Compact Intro Banner
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: TitleTop,{font_name},86,&H0000FFFF,&H000000FF,&H00000000,&H90000000,1,0,0,0,100,100,2,0,1,9,4,8,80,80,120,1
Style: SubTitle,{font_name},48,&H00FFFFFF,&H000000FF,&H00000000,&H90000000,1,0,0,0,100,100,2,0,1,7,3,8,80,80,220,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
Dialogue: 0,0:00:00.30,0:00:{fade_end:05.2f},TitleTop,,0,0,0,,{{\\pos(960,140)\\c&H0000FFFF&\\t(0,160,\\fscx120\\fscy120)\\t(160,280,\\fscx100\\fscy100)}}★ BOBO & LULU ★
Dialogue: 0,0:00:00.60,0:00:{fade_end:05.2f},SubTitle,,0,0,0,,{{\\pos(960,230)\\c&H00FFFFFF&\\t(0,160,\\fscx115\\fscy115)\\t(160,280,\\fscx100\\fscy100)}}The Magical Adventures
"""
    with open(ass_file, "w", encoding="utf-8") as f:
        f.write(ass_content)

    clean_ass = str(ass_file.resolve()).replace("\\", "/").replace(":", "\\:")
    compact_intro_mp4 = OUTPUT_DIR / "bobo_lulu_compact_intro_1080p.mp4"

    cmd = [
        "ffmpeg", "-y",
        "-i", str(trimmed_video_raw),
        "-i", str(trimmed_audio),
        "-vf", f"scale=1920:1080:flags=lanczos,fps=30,ass='{clean_ass}'",
        "-af", "loudnorm=I=-14:TP=-1.0:LRA=11",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
        "-shortest",
        str(compact_intro_mp4)
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"🏆 Xuất bản Intro rút gọn thành công: {compact_intro_mp4} ({use_dur:.2f}s)")
    return compact_intro_mp4


def attach_intro_with_push_blur(intro_mp4: Path, episode_mp4: Path, output_mp4: Path, hold_seconds: float = 1.0, transition_dur: float = 0.75):
    """
    Ghép Intro vào phim chính:
    1. Intro chạy hết trọn vẹn (vd 8.50s).
    2. Đợi 1 giây (Hold last frame đúng 1.0s).
    3. Hiệu ứng Push Blur (hblur) chuyển mượt mà vào phim chính.
    """
    intro_dur = get_duration(intro_mp4)
    print(f"\n🎬 GHÉP INTRO ({intro_dur:.2f}s) + HOLD ({hold_seconds:.1f}s) + PUSH BLUR ({transition_dur:.2f}s) VÀO PHIM CHÍNH...")

    # Tổng thời gian pad cho video và audio intro = hold_seconds + transition_dur
    total_pad = hold_seconds + transition_dur
    intro_with_hold = OUTPUT_DIR / "temp_intro_hold.mp4"
    
    # Bước 1: Tạo đoạn Intro có Hold last frame (tpad) và silence (apad)
    subprocess.run([
        "ffmpeg", "-y", "-i", str(intro_mp4),
        "-vf", f"tpad=stop_mode=clone:stop_duration={total_pad:.2f},scale=1920:1080:flags=lanczos,fps=30",
        "-af", f"apad=pad_dur={total_pad:.2f}",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "aac", "-ar", "48000", "-ac", "2",
        str(intro_with_hold)
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Offset bắt đầu hiệu ứng Push Blur: Sau khi intro chạy hết + đợi 1s hold
    offset = intro_dur + hold_seconds

    # Bước 2: Dùng xfade=transition=hblur để tạo hiệu ứng Push Blur chuyển vào phim chính
    filter_complex = (
        f"[0:v][1:v]xfade=transition=hblur:duration={transition_dur:.2f}:offset={offset:.2f}[vout];"
        f"[0:a][1:a]acrossfade=d={transition_dur:.2f}[aout]"
    )

    cmd = [
        "ffmpeg", "-y",
        "-i", str(intro_with_hold),
        "-i", str(episode_mp4),
        "-filter_complex", filter_complex,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
        str(output_mp4)
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    
    # Dọn dẹp file tạm
    if intro_with_hold.exists():
        try:
            intro_with_hold.unlink()
        except Exception:
            pass

    print(f"🏆 Ghép Intro & Phim chính thành công: {output_mp4}")
    return output_mp4


def attach_to_episode(episode_path: Path, output_path: Path = None, hold_seconds: float = 1.0, transition_dur: float = 0.75) -> Path:
    intro_mp4 = OUTPUT_DIR / "bobo_lulu_compact_intro_1080p.mp4"
    if not intro_mp4.exists():
        intro_mp4 = build_compact_intro()

    if output_path is None:
        output_path = episode_path.parent / f"{episode_path.stem}_with_intro.mp4"

    return attach_intro_with_push_blur(intro_mp4, episode_path, output_path, hold_seconds=hold_seconds, transition_dur=transition_dur)


def attach_all_episodes(hold_seconds: float = 1.0, transition_dur: float = 0.75):
    """
    Tự động ghép Intro + 1s Hold + Push Blur vào toàn bộ 9 tập phim trong thư mục projects/
    """
    intro_mp4 = OUTPUT_DIR / "bobo_lulu_compact_intro_1080p.mp4"
    if not intro_mp4.exists():
        intro_mp4 = build_compact_intro()

    projects_dir = PROJECT_ROOT / "projects"
    ep_dirs = sorted([d for d in projects_dir.glob("kids_ep*") if d.is_dir()])
    
    print(f"\n🚀 TỰ ĐỘNG GHÉP INTRO VÀO TOÀN BỘ {len(ep_dirs)} TẬP PHIM...")
    for ep_dir in ep_dirs:
        masters = list((ep_dir / "output").glob("*kids_master_1080p.mp4"))
        if not masters:
            continue
        master_mp4 = masters[0]
        out_mp4 = ep_dir / "output" / f"{master_mp4.stem}_with_intro.mp4"
        print(f"\n--- Đang xử lý: {ep_dir.name} ---")
        attach_intro_with_push_blur(intro_mp4, master_mp4, out_mp4, hold_seconds=hold_seconds, transition_dur=transition_dur)
    print("\n🎉 ĐÃ HOÀN TẤT GHÉP INTRO CHO TOÀN BỘ CÁC TẬP PHIM!")


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Bộ Quản Lý Intro Kênh Bobo & Lulu")
    parser.add_argument("--build-intro", action="store_true", help="Sinh video Intro rút gọn ~8.5s")
    parser.add_argument("--demo", action="store_true", help="Tạo video demo ghép Intro + 1s Hold + Push Blur vào Tập 1")
    parser.add_argument("--attach", type=str, help="Ghép Intro vào file video tập phim chỉ định")
    parser.add_argument("--attach-all", action="store_true", help="Ghép Intro vào toàn bộ các tập phim Season 1")
    parser.add_argument("--hold", type=float, default=1.0, help="Thời gian dừng tĩnh khung hình cuối Intro (giây)")
    parser.add_argument("--transition", type=float, default=0.75, help="Thời gian hiệu ứng Push Blur (giây)")
    args = parser.parse_args()

    if args.demo:
        intro_mp4 = OUTPUT_DIR / "bobo_lulu_compact_intro_1080p.mp4"
        if not intro_mp4.exists():
            intro_mp4 = build_compact_intro()
        ep1_mp4 = PROJECT_ROOT / "projects" / "kids_ep01_magic_strawberry" / "output" / "kids_ep01_magic_strawberry_kids_master_1080p.mp4"
        demo_out = OUTPUT_DIR / "demo_intro_hold_pushblur_ep01.mp4"
        
        ep1_snippet = OUTPUT_DIR / "temp_ep1_snippet.mp4"
        subprocess.run(["ffmpeg", "-y", "-i", str(ep1_mp4), "-t", "20", "-c", "copy", str(ep1_snippet)], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        attach_intro_with_push_blur(intro_mp4, ep1_snippet, demo_out, hold_seconds=args.hold, transition_dur=args.transition)
        if ep1_snippet.exists():
            ep1_snippet.unlink()
        print(f"✅ Demo sẵn sàng: {demo_out}")

    elif args.attach:
        target_path = Path(args.attach)
        attach_to_episode(target_path, hold_seconds=args.hold, transition_dur=args.transition)

    elif args.attach_all:
        attach_all_episodes(hold_seconds=args.hold, transition_dur=args.transition)

    else:
        # Mặc định sinh video intro rút gọn
        compact_intro = build_compact_intro(target_audio_dur=8.50)
