# -*- coding: utf-8 -*-
"""
universal_studio/shorts_engine.py
Bộ sản xuất YouTube Shorts / TikTok (9:16 - 1080x1920) tự động từ dự án Video chính:
- Chi phí Token Muse = 0 (Tận dụng 100% tài nguyên video AI và giọng đọc Thiện Minh đã sinh).
- Hỗ trợ 2 chế độ:
  1. Chế độ Trích xuất Phân cảnh Đỉnh cao (Peak Hook + Twist Scene: 35s - 58s).
  2. Chế độ Teaser Độc lập (nếu có file audio/short_teaser.mp3 riêng: cắt nhanh 3-4s/shot).
- Bố cục Điện ảnh 9:16 (1080x1920):
  + Nền Blurred Motion Ambient tràn viền 1080x1920.
  + Khung hình chính Cinema 4:3 / 16:9 sắc nét ở trung tâm.
  + Top Banner Hook (Font Lato-Black tiếng Việt có dấu, viền đen 3D nổi bật).
  + Phụ đề Shorts (.SRT) đồng bộ từng nhịp đọc + CTA dẫn người xem sang video dài.
"""

import os
import sys
import json
import subprocess
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
if _MODULE_DIR not in sys.path:
    sys.path.insert(0, _MODULE_DIR)

from thumbnail_engine import get_font, draw_3d_text_with_outline
from subtitle_engine import split_sentence_into_subchunks, format_timestamp
from script_engine import split_vietnamese_sentences

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

SHORT_W = 1080
SHORT_H = 1920


def _wrap_short_title(text, font, max_w=960):
    """Tự động ngắt dòng tiêu đề Hook cho khung dọc 1080px (tối đa 3 dòng)."""
    words = text.upper().split()
    lines = []
    curr = []
    dummy_img = Image.new("RGB", (10, 10))
    draw = ImageDraw.Draw(dummy_img)

    for w in words:
        test_line = " ".join(curr + [w])
        bbox = draw.textbbox((0, 0), test_line, font=font)
        if (bbox[2] - bbox[0]) <= max_w or not curr:
            curr.append(w)
        else:
            lines.append(" ".join(curr))
            curr = [w]
    if curr:
        lines.append(" ".join(curr))
    return lines[:3]


def create_short_overlay_png(output_png, hook_title, badge_text="KHOA HỌC · GIẢ THUYẾT", cta_text="▶ Xem phân tích đầy đủ tại video chính trên kênh"):
    """
    Tạo lớp phủ 투명 (RGBA 1080x1920) chứa:
    - Dải tối Scrim trên và dưới giúp chữ luôn nổi bật.
    - Badge chủ đề phía trên.
    - Tiêu đề Hook (Lato-Black) có viền đen + đổ bóng 3D.
    - Dòng Call-To-Action (CTA) ở đáy màn hình dẫn sang video dài.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_png)), exist_ok=True)
    overlay = Image.new("RGBA", (SHORT_W, SHORT_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    # 1. Vẽ Scrim tối nhẹ ở đỉnh (y: 0 -> 520) và đáy (y: 1450 -> 1920)
    for y in range(520):
        alpha = int(190 * ((1.0 - y / 520.0) ** 1.3))
        draw.line([(0, y), (SHORT_W, y)], fill=(5, 8, 18, alpha))

    for y in range(1450, SHORT_H):
        ratio = (y - 1450) / float(SHORT_H - 1450)
        alpha = int(200 * (ratio ** 1.3))
        draw.line([(0, y), (SHORT_W, y)], fill=(5, 8, 18, alpha))

    # 2. Vẽ Badge Pill ở y = 150
    badge_font = get_font(34)
    b_bbox = draw.textbbox((0, 0), badge_text.upper(), font=badge_font)
    bw = (b_bbox[2] - b_bbox[0]) + 56
    bh = (b_bbox[3] - b_bbox[1]) + 28
    bx = (SHORT_W - bw) // 2
    by = 145

    draw.rounded_rectangle([bx, by, bx + bw, by + bh], radius=bh // 2, fill=(220, 38, 38, 240), outline=(255, 255, 255, 210), width=3)
    draw.text((bx + 28, by + 10), badge_text.upper(), font=badge_font, fill=(255, 255, 255, 255))

    # 3. Vẽ Hook Title (y = 240)
    title_font = get_font(64)
    lines = _wrap_short_title(hook_title, title_font, max_w=960)
    curr_y = 240
    for idx, line in enumerate(lines):
        l_bbox = draw.textbbox((0, 0), line, font=title_font)
        lw = l_bbox[2] - l_bbox[0]
        lx = (SHORT_W - lw) // 2
        color = (255, 230, 0, 255) if idx == len(lines) - 1 else (255, 255, 255, 255)
        draw_3d_text_with_outline(
            draw, (lx, curr_y), line, title_font,
            text_color=color, outline_color=(0, 0, 0, 255),
            outline_w=8, shadow_depth=6
        )
        curr_y += 82

    # 4. Vẽ khung viền sáng mỏng cho vùng video chính (y = 520 -> 1330, cao 810px)
    draw.line([(0, 520), (SHORT_W, 520)], fill=(255, 255, 255, 90), width=3)
    draw.line([(0, 1330), (SHORT_W, 1330)], fill=(255, 255, 255, 90), width=3)

    # 5. Vẽ thanh Call-To-Action (CTA) ở dưới (y = 1720)
    cta_font = get_font(34)
    c_bbox = draw.textbbox((0, 0), cta_text, font=cta_font)
    cw = (c_bbox[2] - c_bbox[0]) + 64
    ch = (c_bbox[3] - c_bbox[1]) + 32
    cx = (SHORT_W - cw) // 2
    cy = 1710

    draw.rounded_rectangle([cx, cy, cx + cw, cy + ch], radius=20, fill=(15, 23, 42, 230), outline=(255, 215, 0, 220), width=3)
    draw.text((cx + 32, cy + 12), cta_text, font=cta_font, fill=(255, 235, 120, 255))

    overlay.save(output_png, "PNG")
    return output_png


def select_peak_scenes_for_short(scenes, audio_dir, max_total_dur=56.0, scene_pause_s=1.25):
    """
    Tự động chọn tổ hợp phân cảnh hấp dẫn nhất cho YouTube Short (thời lượng 30s - 56s):
    - Luôn bắt đầu bằng Scene 01 (Mở đầu / Hook gây tò mò).
    - Ghép thêm phân cảnh Cao trào / Nghịch lý (hoặc Scene 02) sao cho tổng thời lượng <= 56 giây.
    Trả về danh sách: [(scene_idx, scene_dict, start_s_in_master, total_dur_s, speech_dur_s), ...]
    """
    scene_timings = []
    cursor = 0.0
    for idx, sc in enumerate(scenes):
        sid = sc["id"]
        af = os.path.join(audio_dir, f"{sid}.mp3")
        if os.path.exists(af):
            info = sf.info(af)
            speech_dur = round(info.frames / float(info.samplerate), 3)
        else:
            speech_dur = 18.0
        total_dur = round(speech_dur + scene_pause_s, 3)
        scene_timings.append((idx, sc, round(cursor, 3), total_dur, speech_dur))
        cursor += total_dur

    if not scene_timings:
        return []

    selected = [scene_timings[0]]
    current_dur = scene_timings[0][3]

    # Tìm scene cao trào / twist (ưu tiên từ khóa 'cao trào', 'nghịch lý', 'twist', 'bí ẩn', 'sự thật', hoặc scene 2)
    twist_candidates = []
    for item in scene_timings[1:]:
        idx, sc, st, d, sp_d = item
        title_lower = sc.get("title", "").lower()
        if any(k in title_lower for k in ["twist", "cao trào", "nghịch lý", "tuyệt chủng", "con người", "bí ẩn", "giới hạn", "kết cục"]):
            twist_candidates.append(item)

    # Nếu không có từ khóa đặc biệt, ưu tiên scene 2 rồi scene giữa bài
    ordered_pool = twist_candidates + [x for x in scene_timings[1:] if x not in twist_candidates]

    for cand in ordered_pool:
        if current_dur + cand[3] <= max_total_dur:
            selected.append(cand)
            current_dur += cand[3]
        if current_dur >= 38.0:
            break

    return selected


def _format_ass_time(seconds):
    """Định dạng thời gian chuẩn ASS: H:MM:SS.cc"""
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        cs = 99
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def generate_short_from_master(project_dir, master_video_path, scenes=None, hook_title=None, badge_text="KHOA HỌC · GIẢ THUYẾT", scene_pause_s=1.25):
    """
    Tự động trích xuất và dựng 1 video YouTube Short (1080x1920, 9:16) từ Video Master 1080p:
    - Không tốn thêm bất kỳ token Muse nào.
    - Chạy hoàn toàn bằng FFmpeg trong ~10-15 giây.
    - Khung video trung tâm sạch 100%, phụ đề động chạy ở vùng mờ phía dưới + xuất kèm file .SRT.
    """
    project_dir = os.path.abspath(project_dir)
    master_video_path = os.path.abspath(master_video_path)
    slug = os.path.basename(project_dir.rstrip("\\/"))
    audio_dir = os.path.join(project_dir, "audio")
    output_dir = os.path.join(project_dir, "output")
    temp_short_dir = os.path.join(output_dir, "temp_short")
    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(temp_short_dir, exist_ok=True)

    if scenes is None:
        script_path = os.path.join(project_dir, "script.json")
        with open(script_path, "r", encoding="utf-8") as f:
            scenes = json.load(f)

    selected = select_peak_scenes_for_short(scenes, audio_dir, max_total_dur=56.0, scene_pause_s=scene_pause_s)
    if not selected:
        raise RuntimeError("Không tìm thấy phân cảnh hợp lệ để tạo Short.")

    # Tự động lấy tiêu đề Hook từ Scene 01 nếu chưa truyền vào
    if not hook_title:
        raw_t = selected[0][1].get("title", slug.replace("_", " "))
        if ":" in raw_t:
            parts = [p.strip() for p in raw_t.split(":")]
            hook_title = parts[1] if len(parts[1].split()) >= 4 else raw_t
        else:
            hook_title = raw_t

    overlay_png = os.path.join(temp_short_dir, "short_overlay.png")
    create_short_overlay_png(overlay_png, hook_title=hook_title, badge_text=badge_text)

    # Cắt các đoạn từ master_video_path và ghép lại
    segment_files = []
    short_srt_entries = []
    short_ass_events = []
    short_cursor = 0.0
    srt_idx = 1

    print(f"\n📱 ĐANG DỰNG YOUTUBE SHORT 9:16 (1080x1920) TỪ VIDEO CHÍNH...")
    for seg_i, (sc_idx, sc, start_s, dur_s, speech_dur_s) in enumerate(selected):
        seg_path = os.path.join(temp_short_dir, f"seg_{seg_i:02d}.mp4")
        print(f"    ✂️ Trích xuất phân cảnh [{sc['id']}] ({start_s:.1f}s -> {start_s+dur_s:.1f}s, dài {dur_s:.1f}s): {sc.get('title', '')}")

        cmd_cut = [
            "ffmpeg", "-y",
            "-ss", f"{start_s:.3f}",
            "-i", master_video_path,
            "-t", f"{dur_s:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k",
            seg_path
        ]
        subprocess.run(cmd_cut, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        segment_files.append(seg_path)

        # Tạo phụ đề SRT & ASS (hiển thị trong suốt speech_dur_s, nghỉ ở khoảng scene_pause_s cuối cảnh)
        text = sc.get("text", "") or sc.get("narration", "")
        chunks = split_sentence_into_subchunks(text, max_chars=42)
        total_chars = sum(len(c) for c in chunks) or 1
        seg_speech_cursor = short_cursor
        for ch in chunks:
            c_dur = speech_dur_s * (len(ch) / float(total_chars))
            st_str = format_timestamp(seg_speech_cursor)
            et_str = format_timestamp(seg_speech_cursor + c_dur)
            short_srt_entries.append(f"{srt_idx}\n{st_str} --> {et_str}\n{ch}\n")

            ass_st = _format_ass_time(seg_speech_cursor)
            ass_et = _format_ass_time(seg_speech_cursor + c_dur)
            clean_ass_txt = ch.replace("\n", " ").strip()
            short_ass_events.append(f"Dialogue: 0,{ass_st},{ass_et},Default,,0,0,0,,{clean_ass_txt}")

            srt_idx += 1
            seg_speech_cursor += c_dur

        short_cursor += dur_s

    # Nối các segment
    concat_txt = os.path.join(temp_short_dir, "concat_short.txt")
    with open(concat_txt, "w", encoding="utf-8") as f:
        for sf_path in segment_files:
            safe_p = sf_path.replace("\\", "/")
            f.write(f"file '{safe_p}'\n")

    raw_short_16_9 = os.path.join(temp_short_dir, "raw_short_16_9.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0",
        "-i", concat_txt, "-c", "copy", raw_short_16_9
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Lưu file SRT cho Short
    short_srt_path = os.path.join(output_dir, f"{slug}_short_subtitles.srt")
    with open(short_srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(short_srt_entries))

    # Lưu file ASS vào temp_short_dir (đặt ở vùng dưới y=1400..1650, MarginV=310, hoàn toàn không đè lên video chính)
    ass_path = os.path.join(temp_short_dir, "short_subs.ass")
    ass_header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,Lato Black,54,&H0000EAFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,5,3,2,70,70,310,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(ass_header + "\n".join(short_ass_events) + "\n")

    # Chuyển đổi sang khung dọc 1080x1920
    short_output_mp4 = os.path.join(output_dir, f"{slug}_short_9x16.mp4")
    fade_out_st = max(0.0, short_cursor - 2.0)

    filter_complex = (
        f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
        f"boxblur=25:4,eq=brightness=-0.20:saturation=1.15[bg];"
        f"[0:v]scale=1080:810:force_original_aspect_ratio=increase,crop=1080:810[fg];"
        f"[bg][fg]overlay=0:520[tmp1];"
        f"[tmp1][1:v]overlay=0:0,ass=short_subs.ass,"
        f"fade=t=in:st=0:d=0.8,fade=t=out:st={fade_out_st:.2f}:d=1.8,format=yuv420p[vout];"
        f"[0:a]afade=t=in:st=0:d=0.8,afade=t=out:st={fade_out_st:.2f}:d=1.8,aformat=channel_layouts=stereo,loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
    )

    cmd_render_short = [
        "ffmpeg", "-y",
        "-i", raw_short_16_9,
        "-i", overlay_png,
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-map", "[aout]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        short_output_mp4
    ]
    subprocess.run(cmd_render_short, cwd=temp_short_dir, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Dọn dẹp thư mục tạm của Short
    import shutil
    shutil.rmtree(temp_short_dir, ignore_errors=True)

    print(f"    ✅ Đã xuất bản YouTube Short (9:16): {short_output_mp4} ({short_cursor:.1f}s)")
    print(f"    📝 Phụ đề Short (.SRT): {short_srt_path}")
    return short_output_mp4, short_srt_path
