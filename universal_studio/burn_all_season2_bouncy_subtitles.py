# -*- coding: utf-8 -*-
"""
universal_studio/burn_all_season2_bouncy_subtitles.py
Hệ thống Tự động Dập Đè Phụ Đề Hoạt Hình Nảy Chữ (Whispering Bouncy Subtitles)
cho toàn bộ 6 tập phim Season 2 (Ep 10 - Ep 15) và Full Season 2 Compilation:
- Sử dụng Whisper Large-v3-Turbo trên GPU CUDA (offline).
- Lọc triệt để hallucination, từ lặp ký tự (Mmmm...), chữ [MUSIC].
- Khớp mốc thời gian chính xác theo Intro rút gọn (9.50s offset) và từng shot.
- Dập đè trực tiếp vào Video Master 1080p (-14 LUFS giữ nguyên).
- Tự động đóng gói lại Full Season 2 Compilation (22 - 25 phút).
"""

import os
import re
import sys
import json
import shutil
import subprocess
from pathlib import Path

BASE_DIR = Path(r"c:\Users\Admin\Documents\New folder")
sys.path.insert(0, str(BASE_DIR))

os.environ["HF_HUB_OFFLINE"] = "1"
import torch
from transformers import pipeline

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

_WHISPER_PIPE = None

def get_whisper_pipeline():
    global _WHISPER_PIPE
    if _WHISPER_PIPE is None:
        device = "cuda:0" if torch.cuda.is_available() else "cpu"
        print(f"🎙️ Đang khởi động Whisper Large-v3-Turbo trên {device}...")
        _WHISPER_PIPE = pipeline(
            "automatic-speech-recognition",
            model="openai/whisper-large-v3-turbo",
            device=device,
            return_timestamps="word"
        )
    return _WHISPER_PIPE

def clean_whisper_word(raw_word: str) -> str:
    """Lọc các từ rác hoặc hallucination của Whisper."""
    text = raw_word.strip()
    if not text:
        return ""
    # Bỏ tag âm nhạc / tiếng cười / vỗ tay
    norm_upper = re.sub(r'[^A-Z]', '', text.upper())
    if norm_upper in ["MUSIC", "APPLAUSE", "LAUGHTER", "CHUCKLE", "GIGGLE", "GASP", "COUGH", "SIGH"]:
        return ""
    # Bỏ chuỗi lặp lại ký tự quá 3 lần (như Mmmmmm, Ahhhhh, Haaaaa)
    if re.search(r'(.)\1{3,}', text, re.IGNORECASE):
        return ""
    # Giới hạn độ dài từ tối đa 18 ký tự
    if len(text) > 18:
        return ""
    # Bắt buộc phải có chữ cái tiếng Anh
    if not re.search(r'[a-zA-Z]', text):
        return ""
    return text

def transcribe_shot_words(shot_path: str) -> list:
    pipe = get_whisper_pipeline()
    try:
        res = pipe(shot_path, generate_kwargs={"language": "en", "task": "transcribe"})
        chunks = res.get("chunks", [])
    except Exception as e:
        print(f"    ⚠️ Whisper error on {os.path.basename(shot_path)}: {e}")
        return []

    cleaned = []
    for c in chunks:
        raw_text = c.get("text", "")
        ts = c.get("timestamp", (None, None))
        if ts[0] is None or ts[1] is None:
            continue
        start, end = float(ts[0]), float(ts[1])
        valid_word = clean_whisper_word(raw_text)
        if not valid_word:
            continue

        if end <= start:
            end = start + 0.35
        elif end - start > 1.2:
            end = start + 0.8

        if start >= 9.6:
            continue

        cleaned.append({
            "word": valid_word,
            "start": round(start, 2),
            "end": round(end, 2)
        })
    return cleaned

def format_ass_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"

def group_words_into_smart_phrases(words: list) -> list:
    sentences = []
    curr_sent = []
    for i, w in enumerate(words):
        curr_sent.append(w)
        has_end_punct = any(p in w["word"] for p in [".", "!", "?"])
        gap = (words[i+1]["start"] - w["end"]) if i + 1 < len(words) else 999.0
        if has_end_punct or gap > 0.8:
            sentences.append(curr_sent)
            curr_sent = []
    if curr_sent:
        sentences.append(curr_sent)

    phrases = []
    for s in sentences:
        if len(s) <= 5:
            phrases.append(s)
        else:
            mid = (len(s) + 1) // 2
            phrases.append(s[:mid])
            phrases.append(s[mid:])
    return phrases

def build_bouncy_ass_script(words: list, output_ass_path: str, font_name: str = "Comic Sans MS") -> str:
    phrases = group_words_into_smart_phrases(words)
    ass_header = f"""[Script Info]
Title: Kids Animated Bouncy Subtitles
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: None
PlayResX: 1920
PlayResY: 1080

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: KidsCartoon,{font_name},76,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,1,0,0,0,100,100,2,0,1,8,3,2,80,80,130,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    for p_idx, phrase in enumerate(phrases):
        if not phrase:
            continue
        p_start = phrase[0]["start"]
        raw_end = phrase[-1]["end"] + 0.30
        if p_idx + 1 < len(phrases):
            next_start = phrases[p_idx + 1][0]["start"]
            p_end = min(raw_end, next_start - 0.05)
        else:
            p_end = raw_end

        if p_end <= p_start:
            p_end = p_start + 0.40

        for active_idx, target_w in enumerate(phrase):
            w_start = target_w["start"]
            if active_idx + 1 < len(phrase):
                w_end = phrase[active_idx + 1]["start"]
            else:
                w_end = p_end

            if w_end <= w_start:
                w_end = w_start + 0.25

            words_formatted = []
            for j, w in enumerate(phrase):
                if j == active_idx:
                    pop_tag = r"{\c&H0000FFFF&\t(0,90,\fscx120\fscy120)\t(90,180,\fscx100\fscy100)}"
                    reset_tag = r"{\c&H00FFFFFF&}"
                    words_formatted.append(f"{pop_tag}{w['word']}{reset_tag}")
                else:
                    words_formatted.append(w["word"])

            line_text = " ".join(words_formatted)
            t_start_ass = format_ass_time(w_start)
            t_end_ass = format_ass_time(w_end)
            events.append(f"Dialogue: 0,{t_start_ass},{t_end_ass},KidsCartoon,,0,0,0,,{line_text}")

    Path(output_ass_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_ass_path, "w", encoding="utf-8") as f:
        f.write(ass_header)
        for ev in events:
            f.write(ev + "\n")
    return output_ass_path

def get_duration(p: Path) -> float:
    cmd = ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(p)]
    res = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return float(json.loads(res.stdout)["format"]["duration"])

def burn_subtitles_for_episode(ep_num: int):
    ep_slug = f"kids_ep{ep_num}"
    ep_dir = BASE_DIR / "projects" / ep_slug
    script_path = ep_dir / "script.json"
    videos_dir = ep_dir / "videos"
    output_dir = ep_dir / "output"
    master_video = output_dir / f"{ep_slug}_kids_master_1080p.mp4"

    if not master_video.exists():
        print(f"⚠️ Không tìm thấy file master: {master_video}")
        return False

    print("\n" + "=" * 80)
    print(f"🎬 BẮT ĐẦU DẬP PHỤ ĐỀ CHỮ NHẢY (BOUNCY SUBTITLES) CHO TẬP {ep_num} ({ep_slug.upper()})")
    print("=" * 80)

    with open(script_path, "r", encoding="utf-8") as f:
        scenes = json.load(f)

    # Intro offset: 8.5s + 1.0s = 9.50s (bắt đầu push blur vào tập phim)
    intro_offset = 9.50
    current_time_offset = intro_offset
    all_words = []

    for sc in scenes:
        sc_id = sc["id"]
        for shot in sc.get("shots", []):
            shot_file = videos_dir / shot["img"]
            if not shot_file.exists():
                continue
            dur = get_duration(shot_file)
            words = transcribe_shot_words(str(shot_file))
            if words:
                print(f"  [{sc_id} - {shot['img']}] {len(words)} từ thoại tại {current_time_offset:.2f}s: {[w['word'] for w in words]}")
                for w in words:
                    all_words.append({
                        "word": w["word"],
                        "start": round(current_time_offset + w["start"], 2),
                        "end": round(current_time_offset + w["end"], 2)
                    })
            current_time_offset += dur

    print(f"\n📊 Tổng cộng {len(all_words)} từ thoại chuẩn đã lọc cho {ep_slug}.")
    ass_path = output_dir / f"{ep_slug}_bouncy_subtitles.ass"
    build_bouncy_ass_script(all_words, str(ass_path), font_name="Comic Sans MS")
    print(f"  ✓ Đã sinh file phụ đề ASS: {ass_path.name}")

    # Dập phụ đề vào video tạm rồi thay thế đè trực tiếp
    temp_subbed_mp4 = output_dir / f"_tmp_subbed_{ep_slug}.mp4"
    clean_ass = str(ass_path).replace("\\", "/").replace(":", "\\:")
    cmd = [
        "ffmpeg", "-y",
        "-i", str(master_video),
        "-vf", f"ass='{clean_ass}'",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "copy",
        str(temp_subbed_mp4)
    ]
    print(f"🎬 Đang dập filter ASS phụ đề hoạt hình vào Video Master...")
    subprocess.run(cmd, check=True)

    if temp_subbed_mp4.exists() and temp_subbed_mp4.stat().st_size > 10 * 1024 * 1024:
        # Thay thế đè trực tiếp
        shutil.move(str(temp_subbed_mp4), str(master_video))
        sz_mb = master_video.stat().st_size / (1024 * 1024)
        print(f"✅ ĐÃ DẬP ĐÈ THÀNH CÔNG VÀO MASTER: {master_video.name} ({sz_mb:.1f} MB)")
        return True
    else:
        print(f"❌ Lỗi: File tạm {temp_subbed_mp4.name} không hợp lệ!")
        return False

def main():
    import argparse
    parser = argparse.ArgumentParser(description="Burn Bouncy Subtitles into All S2 Masters & Rebuild Compilation")
    parser.add_argument("--ep", type=int, default=None, help="Chỉ xử lý 1 tập cụ thể (10-15)")
    parser.add_argument("--from-ep", type=int, default=10, help="Tập bắt đầu (mặc định 10)")
    parser.add_argument("--to-ep", type=int, default=15, help="Tập kết thúc (mặc định 15)")
    args = parser.parse_args()

    if args.ep:
        episodes = [args.ep]
    else:
        episodes = list(range(args.from_ep, args.to_ep + 1))

    for ep in episodes:
        burn_subtitles_for_episode(ep)

    # Đóng gói lại Season 2 Full Compilation
    print("\n" + "=" * 80)
    print("🧸 ĐÓNG GÓI LẠI SEASON 2 FULL COMPILATION VỚI TOÀN BỘ PHỤ ĐỀ NẢY CHỮ")
    print("=" * 80)
    from universal_studio.build_kids_s2_compilation import build_s2_compilation
    comp_mp4 = build_s2_compilation()
    print(f"🏆 TOÀN BỘ DỰ ÁN HOÀN TẤT ĐẬP ĐÈ PHỤ ĐỀ: {comp_mp4}")

if __name__ == "__main__":
    main()
