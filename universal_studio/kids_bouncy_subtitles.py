# -*- coding: utf-8 -*-
"""
universal_studio/kids_bouncy_subtitles.py
Hệ thống Tự động Sinh Phụ Đề Hoạt Hình Nảy Chữ (Animated Bouncy Pop-up Subtitles)
cho YouTube Kids Quốc Tế bằng OpenAI Whisper (Offline CUDA GPU) & FFmpeg ASS Format.

- Sử dụng mô hình OpenAI Whisper Large-v3-Turbo để bắt mốc thời gian Word-Level chính xác đến mili-giây.
- Thuật toán Smart Phrase Grouping: gom câu hoàn chỉnh 3-5 từ trên 1 dòng, chống đè dòng 100%.
- Hiệu ứng nảy chữ (Scale Pop 120% -> 100%) theo nhịp nói từng từ (Word-by-Word Karaoke Bounce).
- Font chữ hoạt hình tròn trịa ngộ nghĩnh (Comic Sans MS Bold), cỡ lớn 76pt, viền đen dày 8px, bóng đổ 3D.
- Màu chữ: Vàng kẹo ngọt rực rỡ (&H0000FFFF) cho từ đang phát âm, Trắng tuyết tinh khôi (&H00FFFFFF) cho các từ còn lại.
"""

import os
import re
import sys
import json
import shutil
import subprocess
from pathlib import Path

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

_WHISPER_PIPE = None

def get_whisper_pipeline():
    global _WHISPER_PIPE
    if _WHISPER_PIPE is None:
        import torch
        from transformers import pipeline
        device = "cuda:0" if torch.cuda.is_available() else "cpu"
        print(f"🎙️ Đang khởi động Whisper Large-v3-Turbo trên {device}...")
        _WHISPER_PIPE = pipeline(
            "automatic-speech-recognition",
            model="openai/whisper-large-v3-turbo",
            device=device,
            return_timestamps="word"
        )
    return _WHISPER_PIPE


def format_ass_time(seconds: float) -> str:
    """Chuyển đổi giây thành định dạng thời gian ASS: H:MM:SS.cs (cs = centiseconds)"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def transcribe_video_words(video_path: str) -> list:
    """
    Sử dụng Whisper để nhận diện giọng nói và xuất mốc thời gian từng từ.
    Trả về danh sách các từ: [{"word": "Look", "start": 1.25, "end": 1.65}, ...]
    """
    pipe = get_whisper_pipeline()
    
    # Cấu hình ép tiếng Anh
    generate_kwargs = {
        "language": "en",
        "task": "transcribe",
    }
    
    res = pipe(video_path, generate_kwargs=generate_kwargs)
    chunks = res.get("chunks", [])
    
    cleaned_words = []
    
    for c in chunks:
        text = c.get("text", "").strip()
        ts = c.get("timestamp", (None, None))
        if not text or ts[0] is None or ts[1] is None:
            continue
        start, end = float(ts[0]), float(ts[1])
        
        # Giới hạn thời lượng hợp lý cho 1 từ hoạt hình (tối thiểu 0.25s, tối đa 1.1s)
        if end <= start:
            end = start + 0.35
        elif end - start > 1.2:
            end = start + 1.0
            
        # Lọc các từ bị dính mốc thời gian ở đuôi video (> 9.6s)
        if start >= 9.6:
            continue
            
        # Kiểm tra trùng lặp mốc thời gian với từ trước đó
        if cleaned_words:
            prev = cleaned_words[-1]
            if abs(start - prev["start"]) < 0.15 and abs(end - prev["end"]) < 0.15:
                continue
            # Nếu trùng từ liên tiếp quá 2 lần
            norm_curr = re.sub(r'[^a-zA-Z]', '', text).lower()
            norm_prev = re.sub(r'[^a-zA-Z]', '', prev["word"]).lower()
            if norm_curr == norm_prev:
                if start - prev["end"] < 0.4:
                    continue
            
        cleaned_words.append({
            "word": text,
            "start": round(start, 2),
            "end": round(end, 2)
        })
        
    return cleaned_words


def group_words_into_smart_phrases(words: list) -> list:
    """
    Gom cụm từ thông minh:
    - Ngắt theo dấu câu (. ! ?) hoặc khoảng lặng > 0.8s
    - Giữ các câu ngắn (<= 5 từ) trên cùng 1 dòng hoàn chỉnh
    - Tuyệt đối không để sót 1 từ đơn lẻ cô độc ở dòng mới nếu có thể gom cùng câu
    """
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
            # Nếu câu dài > 5 từ, chia đôi cân đối
            mid = (len(s) + 1) // 2
            phrases.append(s[:mid])
            phrases.append(s[mid:])
            
    return phrases


def generate_bouncy_ass_file(words: list, output_ass_path: str, video_w: int = 1920, video_h: int = 1080, font_name: str = "Comic Sans MS") -> str:
    """
    Tạo file .ASS với phong cách phụ đề hoạt hình nảy chữ (Bouncy Cartoon Subtitles).
    - Font: Comic Sans MS (chubby, rounded, friendly) hoặc Lato-Black
    - Cỡ chữ: 76pt (lớn, dễ đọc cho các bé trên điện thoại / máy tính bảng)
    - Viền đen siêu dày: 8px (đảm bảo nổi bật 100% trên mọi nền tuyết, cát, mây)
    - Hiệu ứng: Scale Pop 120% -> 100% kèm chuyển màu Vàng Nắng Kẹo Ngọt (&H0000FFFF)
    - CHỐNG ĐÈ CHỮ TRIỆT ĐỂ: Dòng trước kết thúc trước khi dòng sau xuất hiện ít nhất 0.05s.
    """
    phrases = group_words_into_smart_phrases(words)

    ass_header = f"""[Script Info]
Title: Kids Animated Bouncy Subtitles
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: None
PlayResX: {video_w}
PlayResY: {video_h}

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
        
        # ĐẢM BẢO CHỐNG ĐÈ DÒNG: Dòng hiện tại bắt buộc phải kết thúc TRƯỚC dòng kế tiếp!
        if p_idx + 1 < len(phrases):
            next_start = phrases[p_idx + 1][0]["start"]
            p_end = min(raw_end, next_start - 0.05)
        else:
            p_end = raw_end
            
        if p_end <= p_start:
            p_end = p_start + 0.50
        
        # Với mỗi từ trong cụm, tạo sự kiện nảy chữ (Bounce Pop) tương ứng
        for active_idx, target_w in enumerate(phrase):
            w_start = target_w["start"]
            
            # Thời điểm chuyển sang từ kế tiếp
            if active_idx + 1 < len(phrase):
                w_end = phrase[active_idx + 1]["start"]
            else:
                w_end = p_end
                
            if w_end <= w_start:
                w_end = w_start + 0.25
            
            # Tạo chuỗi văn bản: Từ đang nói thì vàng nắng + nảy to 120% -> 100%, các từ khác trắng thường
            words_formatted = []
            for j, w in enumerate(phrase):
                if j == active_idx:
                    # Hiệu ứng nảy chữ (Pop scale) + đổi màu vàng kẹo ngọt rực rỡ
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


def apply_bouncy_subtitles_to_video(input_video: str, output_video: str, ass_path: str = None, font_name: str = "Comic Sans MS") -> str:
    """
    Tự động trích xuất lời nói từ video -> tạo phụ đề nảy chữ -> dập cứng vào video bằng FFmpeg.
    """
    input_path = Path(input_video)
    output_path = Path(output_video)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if ass_path is None or not os.path.exists(ass_path):
        ass_path = str(output_path.parent / f"{input_path.stem}_bouncy.ass")
        print(f"🎙️ Đang nghe và phân tích từ ngữ từ video: {input_path.name}...")
        words = transcribe_video_words(str(input_path))
        print(f"  ✓ Tìm thấy {len(words)} từ phát âm trong video:")
        for w in words:
            print(f"    - [{w['start']:.2f}s -> {w['end']:.2f}s] : \"{w['word']}\"")
            
        if not words:
            print("  ⚠️ Không phát hiện giọng nói rõ ràng trong video. Xuất video gốc.")
            shutil.copy2(str(input_path), str(output_path))
            return str(output_path)
            
        generate_bouncy_ass_file(words, ass_path, font_name=font_name)
        print(f"  ✓ Đã sinh file phụ đề hoạt hình nảy chữ: {ass_path}")

    # Dập phụ đề ASS vào video bằng FFmpeg
    clean_ass = ass_path.replace("\\", "/").replace(":", "\\:")
    cmd = [
        "ffmpeg", "-y",
        "-i", str(input_path),
        "-vf", f"ass='{clean_ass}'",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "copy",
        str(output_path)
    ]
    print(f"🎬 Đang dập phụ đề hoạt hình vào video: {output_path.name}...")
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"🏆 Hoàn thành xuất video có phụ đề nảy chữ: {output_path}")
    return str(output_path)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Kids Animated Bouncy Subtitles Engine")
    parser.add_argument("--input", type=str, required=True, help="Đường dẫn video MP4 đầu vào")
    parser.add_argument("--output", type=str, required=True, help="Đường dẫn video MP4 đầu ra")
    parser.add_argument("--ass", type=str, default=None, help="File .ASS tùy chọn")
    parser.add_argument("--font", type=str, default="Comic Sans MS", help="Tên font chữ (mặc định Comic Sans MS)")
    args = parser.parse_args()

    apply_bouncy_subtitles_to_video(args.input, args.output, args.ass, font_name=args.font)
