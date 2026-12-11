# -*- coding: utf-8 -*-
"""
universal_studio/short_did_you_know_pipeline.py
Pipeline Chuyên Biệt Sản Xuất Short Video Khoa Học (< 2 Phút / 60s - 115s)
Series: "CÓ THỂ BẠN CHƯA BIẾT?" (Did You Know - High-Retention Vertical Documentary)

Tính năng cốt lõi:
1. Cấu trúc Kể chuyện 4 Nhịp (4-Beat High-Retention Storytelling: Shock Hook -> Hidden Mechanism -> Mind-Blowing Twist -> Seamless Loop Question).
2. Thu âm VieNeu-TTS ('Thiện Minh' CUDA GPU) với nhịp nghỉ ngắn (scene_pause_s = 0.45s) giữ nhịp độ cuốn hút liên tục, kiểm soát thời lượng < 120s.
3. Tự động cân bằng N-Shot Continuity (N = ceil(scene_dur / 10s)) & Chạy đa luồng song song theo số tài khoản Muse (ThreadPoolExecutor).
4. Hỗ trợ 2 chế độ khung hình 9:16 (1080x1920):
   - 'native_9x16': Sinh trực tiếp video dọc 9:16 toàn màn hình từ Muse2API.
   - 'cinema_box': Sinh video 16:9 điện ảnh đặt giữa nền Blurred Motion 1080x1920 + Top Hook Banner + Phụ đề động vùng dưới.
5. Xuất đồng thời 2 phiên bản Master 1080x1920 chuẩn âm thanh YouTube Broadcast (-14 LUFS, 48kHz Stereo AAC 256kbps):
   - <slug>_short_clean_9x16.mp4 (100% Clean không chữ + file .SRT rời).
   - <slug>_short_captioned_9x16.mp4 (Bản tích hợp Badge "CÓ THỂ BẠN CHƯA BIẾT?", Hook Title 3D Lato-Black & Phụ đề ASS Pop-up).
6. Tự động tạo ảnh bìa dọc Cover 9:16 (< 250KB) và bộ SEO YouTube Shorts / TikTok / Reels.
"""

import os
import re
import sys
import math
import json
import time
import shutil
import argparse
import subprocess
from concurrent.futures import ThreadPoolExecutor, as_completed
import soundfile as sf
from PIL import Image, ImageDraw, ImageFont

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
_WORKSPACE_ROOT = os.path.dirname(_MODULE_DIR)
if _MODULE_DIR not in sys.path:
    sys.path.insert(0, _MODULE_DIR)
if _WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, _WORKSPACE_ROOT)

from config import AUDIO_CONFIG, TTS_CONFIG
from muse_client import MuseClient
from n_shot_video_generator import generate_video_shot_with_retry, sanitize_prompt, compute_required_shots, resolve_visual_anchor_refs
from renderer import allocate_balanced_shot_durations
from mixer import build_curated_bgm_for_project, detect_project_topic_profile
from subtitle_engine import generate_srt, align_chunks_to_waveform
from script_engine import split_vietnamese_sentences

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

SHORT_CONFIG = {
    "width": 1080,
    "height": 1920,
    "fps": 30,
    "min_duration_s": 60.0,
    "max_duration_s": 118.0,  # Dưới 2 phút (< 120s) chuẩn YouTube Shorts / Reels / TikTok
    "scene_pause_s": 0.45,    # Nhịp nghỉ ngắn 0.45s tạo tiết tấu nhanh, giữ chân người xem
    "bgm_volume": 0.28,       # Ducking nhạc nền -16dB
    "badge_default": "CÓ THỂ BẠN CHƯA BIẾT?",
}

TTS_PYTHON_EXE = os.path.join(_WORKSPACE_ROOT, "tts", "VieNeu-TTS", ".venv", "Scripts", "python.exe")
FONT_CANDIDATES = [
    os.path.join(_WORKSPACE_ROOT, "universal_studio", "fonts", "Lato-Black.ttf"),
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\segoeui.ttf",
]


def _get_font(size: int):
    for fp in FONT_CANDIDATES:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass
    return ImageFont.load_default()


def resolve_project_dir(proj_slug_or_path: str) -> str:
    if os.path.isabs(proj_slug_or_path):
        return proj_slug_or_path
    if proj_slug_or_path.startswith("projects"):
        return os.path.join(_WORKSPACE_ROOT, proj_slug_or_path)
    return os.path.join(_WORKSPACE_ROOT, "projects", proj_slug_or_path)


# ==============================================================================
# BƯỚC 1: THU ÂM VIENEU-TTS (GIỌNG THIỆN MINH) & ĐO THỜI LƯỢNG CHUẨN < 2 PHÚT
# ==============================================================================
def ensure_short_tts(project_dir: str, voice_name: str = "Thiện Minh") -> dict:
    """
    Gọi môi trường VieNeu-TTS GPU CUDA để thu âm toàn bộ phân cảnh trong script.json
    và trả về dict thời lượng từng scene (đã cộng scene_pause_s = 0.45s).
    """
    script_path = os.path.join(project_dir, "script.json")
    audio_dir = os.path.join(project_dir, "audio")
    os.makedirs(audio_dir, exist_ok=True)

    with open(script_path, "r", encoding="utf-8") as f:
        scenes = json.load(f)

    # Tự động kiểm tra và chèn câu mở đầu thương hiệu "Có thể bạn chưa biết..." vào phân cảnh đầu tiên
    if scenes:
        first_narration = (scenes[0].get("narration") or scenes[0].get("text") or "").strip()
        if first_narration and not first_narration.lower().startswith("có thể bạn chưa biết"):
            first_char_lower = first_narration[0].lower() + first_narration[1:] if len(first_narration) > 1 else first_narration.lower()
            scenes[0]["narration"] = f"Có thể bạn chưa biết... {first_char_lower}"
            with open(script_path, "w", encoding="utf-8") as f:
                json.dump(scenes, f, ensure_ascii=False, indent=2)
            print("✨ Đã tự động gắn câu mở đầu thương hiệu: 'Có thể bạn chưa biết...' vào scene_01!")
            # Nếu file audio scene_01 cũ đã tạo mà thiếu câu mở đầu thì xóa để thu âm lại
            sc1_mp3 = os.path.join(audio_dir, f"{scenes[0]['id']}.mp3")
            if os.path.exists(sc1_mp3):
                try:
                    os.remove(sc1_mp3)
                except Exception:
                    pass

    need_tts = False
    for sc in scenes:
        mp3_path = os.path.join(audio_dir, f"{sc['id']}.mp3")
        if not os.path.exists(mp3_path) or os.path.getsize(mp3_path) < 5000:
            need_tts = True
            break

    if need_tts:
        tts_script = os.path.join(_MODULE_DIR, "tts_generator.py")
        py_exe = TTS_PYTHON_EXE if os.path.exists(TTS_PYTHON_EXE) else sys.executable
        print(f"\n🎙️ [BƯỚC 1] Đang thu âm giọng đọc '{voice_name}' qua VieNeu-TTS GPU...")
        cmd = [py_exe, "-X", "utf8", tts_script, "--project", project_dir, "--voice", voice_name]
        subprocess.run(cmd, check=True)

    scene_pause_s = SHORT_CONFIG["scene_pause_s"]
    durations = {}
    total_dur = 0.0
    for sc in scenes:
        sc_id = sc["id"]
        mp3_path = os.path.join(audio_dir, f"{sc_id}.mp3")
        info = sf.info(mp3_path)
        speech_dur = round(info.frames / float(info.samplerate), 3)
        full_dur = round(speech_dur + scene_pause_s, 3)
        durations[sc_id] = {
            "speech_dur": speech_dur,
            "full_dur": full_dur,
            "required_shots": compute_required_shots(full_dur, min_tail_s=2.2),
        }
        total_dur += full_dur

    print(f"⏱️ Tổng thời lượng Short Video: {total_dur:.2f}s ({total_dur/60.0:.2f} phút)")
    if total_dur >= 120.0:
        print(f"⚠️ CẢNH BÁO: Tổng thời lượng {total_dur:.2f}s vượt ngưỡng 120s của Short! Khuyến nghị rút gọn lời bình.")
    elif total_dur < SHORT_CONFIG["min_duration_s"]:
        print(f"⚠️ CẢNH BÁO: Tổng thời lượng {total_dur:.2f}s thấp hơn ngưỡng tối thiểu {SHORT_CONFIG['min_duration_s']:.0f}s!")
    else:
        print(f"✅ Thời lượng đạt chuẩn Short ({total_dur:.2f}s: từ 60s đến dưới 120s)!")

    return durations


# ==============================================================================
# BƯỚC 2: TỰ ĐỘNG CÂN BẰNG SỐ SHOT VIDEO THEO THỜI LƯỢNG AUDIO (N = ceil(dur/10))
# ==============================================================================
def sync_short_shots_with_durations(project_dir: str, durations: dict, layout: str = "cinema_box"):
    """
    Đảm bảo mỗi phân cảnh trong script.json có đủ đúng N = ceil(full_dur / 10.0) shots (.mp4)
    để không bị thiếu hụt hoặc lặp lại khung hình.
    """
    script_path = os.path.join(project_dir, "script.json")
    with open(script_path, "r", encoding="utf-8") as f:
        scenes = json.load(f)

    ar_tag = "--ar 9:16" if layout == "native_9x16" else "--ar 16:9"
    updated = False

    for sc in scenes:
        sc_id = sc["id"]
        req_shots = durations[sc_id]["required_shots"]
        shots = list(sc.get("shots", []))

        # Đảm bảo tất cả tên file shot đều mang đuôi .mp4
        for idx, sh in enumerate(shots):
            sh["img"] = f"{sc_id}_shot_{idx}.mp4"

        while len(shots) < req_shots:
            new_idx = len(shots)
            base_prompt = shots[-1].get("prompt", sc.get("title", "Cinematic scientific visualization")) if shots else sc.get("title", "")
            base_prompt_clean = base_prompt.replace("--ar 16:9", "").replace("--ar 9:16", "").strip()
            cont_prompt = (
                f"Continuing seamlessly from the exact previous frame, dynamic camera push-in revealing deeper microscopic and cosmic physical details, "
                f"{base_prompt_clean}, photorealistic 8k cinematic lighting {ar_tag}"
            )
            shots.append({
                "img": f"{sc_id}_shot_{new_idx}.mp4",
                "motion": "push_in",
                "prompt": cont_prompt
            })
            updated = True

        if len(shots) > req_shots:
            shots = shots[:req_shots]
            updated = True

        sc["shots"] = shots

    if updated:
        with open(script_path, "w", encoding="utf-8") as f:
            json.dump(scenes, f, ensure_ascii=False, indent=2)
        print("🔄 Đã tự động đồng bộ số lượng N-Shot trong script.json khớp 100% với thời lượng giọng đọc.")

    return scenes


# ==============================================================================
# BƯỚC 3: SINH VIDEO CLIP AI ĐA LUỒNG THEO SỐ TÀI KHOẢN MUSE (CHUỖI CONTINUITY)
# ==============================================================================
def _generate_scene_videos_worker(s_idx: int, total_scenes: int, sc: dict, videos_dir: str, images_dir: str, client: MuseClient, aspect_ratio: str):
    sc_id = sc["id"]
    title = sc.get("title", sc_id)
    shots = sc.get("shots", [])
    num_shots = len(shots)

    print(f"\n[{s_idx+1}/{total_scenes}] 🎥 Bắt đầu sinh video phân cảnh Short: {sc_id} - '{title}' ({num_shots} clips, tỷ lệ {aspect_ratio})...")
    prev_video_path = None

    for k, shot in enumerate(shots):
        mp4_name = shot["img"]
        if not mp4_name.endswith(".mp4"):
            mp4_name = os.path.splitext(mp4_name)[0] + ".mp4"

        shot_mp4_path = os.path.join(videos_dir, mp4_name)
        last_frame_path = os.path.join(images_dir, f"{os.path.splitext(mp4_name)[0]}_last_frame.jpg")

        if os.path.exists(shot_mp4_path) and os.path.getsize(shot_mp4_path) > 50000:
            print(f"    ✓ [{sc_id} - Shot {k}/{num_shots-1}] Đã có sẵn: {mp4_name}")
            if not os.path.exists(last_frame_path) or os.path.getsize(last_frame_path) < 10000:
                try:
                    MuseClient.extract_last_frame(shot_mp4_path, last_frame_path)
                except Exception:
                    pass
            prev_video_path = shot_mp4_path
            continue

        resolved_refs = resolve_visual_anchor_refs(shot, sc, images_dir, videos_dir=videos_dir)
        is_camera_cut = bool(shot.get("cut", False) or shot.get("camera_cut", False))

        ref_image = None
        raw_prompt = shot.get("prompt", f"Cinematic scientific documentary visual, {title}, 8k photorealistic")

        if k == 0 or is_camera_cut:
            if resolved_refs:
                ref_image = resolved_refs[0] if len(resolved_refs) == 1 else resolved_refs
                if "[Character Reference]" not in raw_prompt and "[角色参考]" not in raw_prompt:
                    raw_prompt = "[Character Reference] " + raw_prompt
                names_str = ", ".join(os.path.basename(p) for p in resolved_refs)
                print(f"    👤 [{sc_id} - Shot {k}] Dùng Visual Anchor Reference ({len(resolved_refs)}): {names_str}")
            full_prompt = f"{raw_prompt}, cinematic establishing motion, realistic physics, 8k ultra HD"
        else:
            if prev_video_path and os.path.exists(prev_video_path):
                prev_last_jpg = os.path.join(images_dir, f"{os.path.splitext(os.path.basename(prev_video_path))[0]}_last_frame.jpg")
                try:
                    MuseClient.extract_last_frame(prev_video_path, prev_last_jpg)
                    if os.path.exists(prev_last_jpg) and os.path.getsize(prev_last_jpg) > 5000:
                        if resolved_refs:
                            ref_image = [prev_last_jpg] + resolved_refs
                        else:
                            ref_image = prev_last_jpg
                except Exception as e:
                    print(f"    ⚠️ Không trích xuất được Last Frame từ {os.path.basename(prev_video_path)}: {e}")
            full_prompt = f"Continuing seamlessly from the first frame reference image, {raw_prompt}, smooth continuous camera movement, 8k ultra HD"

        # Gọi MuseClient với aspect_ratio tương ứng ('9:16' hoặc '16:9')
        success = False
        for attempt in range(1, 5):
            clean_p = sanitize_prompt(full_prompt, attempt=attempt)
            try:
                client.generate_video(
                    prompt=clean_p,
                    duration=10,
                    aspect_ratio=aspect_ratio,
                    reference_image=ref_image,
                    output_path=shot_mp4_path,
                    timeout=450
                )
                if os.path.exists(shot_mp4_path) and os.path.getsize(shot_mp4_path) > 30000:
                    print(f"      ✅ Đã sinh thành công: {mp4_name} ({os.path.getsize(shot_mp4_path)/1024/1024:.2f} MB)")
                    success = True
                    break
            except Exception as e:
                print(f"      ⚠️ Lỗi Lượt {attempt} ({mp4_name}): {e}")
            time.sleep(3)

        if not success:
            ar_flag = "--ar 9:16" if aspect_ratio == "9:16" else "--ar 16:9"
            safe_fallback = (
                f"Cinematic 8k BBC Earth wildlife and scientific documentary slow motion footage, "
                f"natural lighting, ultra detailed photorealistic motion {ar_flag}"
            )
            print(f"      [Lượt Khẩn Cấp] Thử lại {mp4_name} với prompt thiên nhiên an toàn ({aspect_ratio})...")
            try:
                client.generate_video(
                    prompt=safe_fallback,
                    duration=10,
                    aspect_ratio=aspect_ratio,
                    reference_image=ref_image,
                    output_path=shot_mp4_path,
                    timeout=450
                )
                if os.path.exists(shot_mp4_path) and os.path.getsize(shot_mp4_path) > 30000:
                    print(f"      ✅ Thành công lượt khẩn cấp: {mp4_name} ({os.path.getsize(shot_mp4_path)/1024/1024:.2f} MB)")
                    success = True
            except Exception as e_fb:
                print(f"      ❌ Lỗi lượt khẩn cấp ({mp4_name}): {e_fb}")

        if not success:
            raise RuntimeError(f"❌ Không thể sinh video {mp4_name} sau 4 lượt thử + 1 lượt khẩn cấp!")

        try:
            MuseClient.extract_last_frame(shot_mp4_path, last_frame_path)
        except Exception:
            pass
        prev_video_path = shot_mp4_path

    return sc_id


def generate_all_short_videos(project_dir: str, scenes: list, layout: str = "cinema_box"):
    videos_dir = os.path.join(project_dir, "videos")
    images_dir = os.path.join(project_dir, "images")
    os.makedirs(videos_dir, exist_ok=True)
    os.makedirs(images_dir, exist_ok=True)

    aspect_ratio = "9:16" if layout == "native_9x16" else "16:9"

    # Kiểm tra xem đã đủ 100% video chưa
    missing_count = 0
    for sc in scenes:
        for sh in sc.get("shots", []):
            mp4_path = os.path.join(videos_dir, sh["img"])
            if not os.path.exists(mp4_path) or os.path.getsize(mp4_path) < 50000:
                missing_count += 1

    if missing_count == 0:
        print("⚡ Tất cả video clips của dự án Short đã tồn tại đầy đủ 100%!")
        return

    client = MuseClient()
    if not client.check_health():
        raise RuntimeError("❌ Muse2API Gateway chưa sẵn sàng tại http://127.0.0.1:18610!")

    active_accounts = max(1, client.get_active_accounts_count())
    max_workers = min(active_accounts, len(scenes))
    print(f"🚀 Kích hoạt {max_workers} luồng song song (trên {active_accounts} tài khoản Muse) để sinh {missing_count} video clips...")

    if max_workers <= 1:
        for idx, sc in enumerate(scenes):
            _generate_scene_videos_worker(idx, len(scenes), sc, videos_dir, images_dir, client, aspect_ratio)
    else:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            futures = {
                executor.submit(_generate_scene_videos_worker, idx, len(scenes), sc, videos_dir, images_dir, client, aspect_ratio): sc["id"]
                for idx, sc in enumerate(scenes)
            }
            for fut in as_completed(futures):
                sc_id = futures[fut]
                fut.result()
                print(f"🎯 Hoàn tất 100% chuỗi video cho phân cảnh {sc_id}!")


# ==============================================================================
# BƯỚC 4: DỰNG PHIM VERTICAL 1080x1920, OVERLAY BANNER & PHỤ ĐỀ ĐỘNG ASS
# ==============================================================================
def _create_short_overlay_png(output_png: str, badge_text: str, hook_title: str, layout: str = "cinema_box"):
    W, H = 1080, 1920
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    font_badge = _get_font(34)
    font_hook = _get_font(54)
    font_cta = _get_font(30)

    # Vẽ lớp phủ tối nhẹ ở đỉnh đầu để nổi bật tiêu đề Hook
    for y in range(0, 440):
        alpha = int(200 * (1.0 - y / 440.0))
        draw.line([(0, y), (W, y)], fill=(6, 10, 22, alpha))

    # Vẽ lớp phủ tối vùng dưới cho phụ đề động
    for y in range(1420, H):
        alpha = int(210 * ((y - 1420) / float(H - 1420)))
        draw.line([(0, y), (W, y)], fill=(6, 10, 22, alpha))

    # 1. Vẽ Badge "💡 CÓ THỂ BẠN CHƯA BIẾT?"
    bbox_b = draw.textbbox((0, 0), badge_text, font=font_badge)
    bw = bbox_b[2] - bbox_b[0]
    bh = bbox_b[3] - bbox_b[1]
    pad_x, pad_y = 34, 14
    bx0 = (W - (bw + pad_x * 2)) // 2
    by0 = 105
    bx1 = bx0 + bw + pad_x * 2
    by1 = by0 + bh + pad_y * 2

    draw.rounded_rectangle([bx0, by0, bx1, by1], radius=32, fill=(220, 38, 38, 245), outline=(255, 215, 0, 255), width=3)
    draw.text(((W - bw) // 2, by0 + pad_y - 3), badge_text, font=font_badge, fill=(255, 255, 255, 255))

    # 2. Vẽ Hook Title (Tự động ngắt tối đa 2-3 dòng)
    words = hook_title.upper().split()
    lines, cur = [], ""
    for w in words:
        test = (cur + " " + w).strip()
        tb = draw.textbbox((0, 0), test, font=font_hook)
        if (tb[2] - tb[0]) <= 960:
            cur = test
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    lines = lines[:3]

    y_cursor = 210
    for idx, line in enumerate(lines):
        tb = draw.textbbox((0, 0), line, font=font_hook)
        lw = tb[2] - tb[0]
        x_pos = (W - lw) // 2
        # Đổ bóng 3D + Viền đen
        for dx in range(-4, 5):
            for dy in range(-4, 5):
                if dx * dx + dy * dy <= 18:
                    draw.text((x_pos + dx, y_cursor + dy), line, font=font_hook, fill=(0, 0, 0, 255))
        color = (255, 230, 0, 255) if idx == len(lines) - 1 else (255, 255, 255, 255)
        draw.text((x_pos, y_cursor), line, font=font_hook, fill=color)
        y_cursor += 70

    # Nếu ở chế độ cinema_box, vẽ viền vàng tinh tế ở mép trên và dưới khung 16:9 trung tâm (y=460..1270)
    if layout == "cinema_box":
        draw.line([(0, 458), (W, 458)], fill=(255, 215, 0, 210), width=4)
        draw.line([(0, 1272), (W, 1272)], fill=(255, 215, 0, 210), width=4)

    # 3. Vẽ thanh CTA nhỏ gọn ở đáy (y=1775)
    cta_text = "Đăng ký kênh để khám phá bí ẩn khoa học mỗi ngày!"
    tb_c = draw.textbbox((0, 0), cta_text, font=font_cta)
    cw = tb_c[2] - tb_c[0]
    ch = tb_c[3] - tb_c[1]
    cx0 = (W - (cw + 48)) // 2
    cy0 = 1775
    draw.rounded_rectangle([cx0, cy0, cx0 + cw + 48, cy0 + ch + 26], radius=24, fill=(15, 23, 42, 225), outline=(56, 189, 248, 220), width=2)
    draw.text(((W - cw) // 2, cy0 + 10), cta_text, font=font_cta, fill=(240, 249, 255, 255))

    img.save(output_png, "PNG")
    return output_png


def _format_ass_time(seconds: float) -> str:
    h = int(seconds // 3600)
    m = int((seconds % 3600) // 60)
    s = int(seconds % 60)
    cs = int(round((seconds - int(seconds)) * 100))
    if cs >= 100:
        s += 1
        cs = 0
    return f"{h}:{m:02d}:{s:02d}.{cs:02d}"


def _highlight_ass_keywords(text: str) -> str:
    """
    Tự động tô màu nổi bật (Vàng Gold & Xanh Cyan) cho câu mở đầu thương hiệu,
    con số, đơn vị đo lường, năm tháng và danh từ riêng/địa danh trên nền chữ Trắng Lato Black.
    Màu ASS (BGR):
      - Trắng gốc: &H00FFFFFF&
      - Vàng Gold: &H0000EAFF&
      - Xanh Cyan: &H00FFFF00&
    """
    GOLD = r"{\c&H0000EAFF&}"
    CYAN = r"{\c&H00FFFF00&}"
    WHITE = r"{\c&H00FFFFFF&}"

    # 1. Tô vàng cụm mở đầu thương hiệu "Có thể bạn chưa biết..."
    pattern_hook = re.compile(r"^(Có thể bạn chưa biết(?:\.\.\.|…)?)", re.IGNORECASE)
    text = pattern_hook.sub(lambda m: f"{GOLD}{m.group(1)}{WHITE}", text)

    # 2. Tô màu từng token (số liệu -> Gold, danh từ riêng viết hoa giữa câu -> Cyan)
    tokens = text.split(" ")
    out_tokens = []
    num_words = {
        "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín", "mười",
        "trăm", "nghìn", "ngàn", "triệu", "tỷ", "vài", "hàng"
    }
    unit_words = {"mét", "km", "cm", "mm", "giây", "phút", "giờ", "ngày", "năm", "độ", "lần", "phần"}

    for idx, tok in enumerate(tokens):
        # Bỏ qua token đã chứa mã màu ASS
        if r"{\c" in tok:
            out_tokens.append(tok)
            continue
        clean_tok = tok.strip(".,;:?!…\"'()[]")
        if not clean_tok:
            out_tokens.append(tok)
            continue

        # Số chữ số, phần trăm, năm tháng (ví dụ: 1911, 99%, 20cm)
        if any(ch.isdigit() for ch in clean_tok):
            out_tokens.append(f"{GOLD}{tok}{WHITE}")
        # Số đếm hoặc đơn vị đi kèm số đếm (ví dụ: một nghìn chín trăm mười một, vài mét mỗi phút)
        elif clean_tok.lower() in unit_words and idx > 0 and tokens[idx - 1].strip(".,;:?!").lower() in num_words:
            out_tokens.append(f"{GOLD}{tok}{WHITE}")
        # Danh từ riêng viết hoa ở giữa câu (ví dụ: Kaindy, Kazakhstan, Waitomo, New Zealand, Racetrack Playa)
        elif idx > 0 and clean_tok[0].isupper() and not tokens[idx - 1].endswith((".", "?", "!", "…")):
            out_tokens.append(f"{CYAN}{tok}{WHITE}")
        else:
            out_tokens.append(tok)

    return " ".join(out_tokens)


def _generate_short_ass_subtitles(scenes: list, durations: dict, ass_path: str, audio_dir: str = None):
    """
    Tạo phụ đề động ASS chuẩn Studio (Font Lato Black, hiệu ứng Pop-in mượt, tự động tô màu từ khóa
    và đồng bộ chính xác với biên độ sóng âm Waveform VAD).
    """
    header = """[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: 1920
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: ShortSub,Lato Black,52,&H00FFFFFF,&H0000EAFF,&H00000000,&H96000000,-1,0,0,0,100,100,0.5,0,1,5.0,2.5,2,65,65,285,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    events = []
    cur_t = 0.0

    for sc in scenes:
        sc_id = sc["id"]
        speech_dur = durations[sc_id]["speech_dur"]
        full_dur = durations[sc_id]["full_dur"]
        text = sc.get("narration", "") or sc.get("text", "")
        sentences = split_vietnamese_sentences(text)

        # Chia câu dài thành các cụm nhịp ngắn 7-11 từ, ưu tiên tách ở dấu phẩy để khớp nhịp đọc
        chunks = []
        for s in sentences:
            words = s.split()
            if len(words) <= 11:
                chunks.append(s)
            else:
                cur_part = []
                for w in words:
                    cur_part.append(w)
                    if len(cur_part) >= 6 and w.endswith((",", ";", ":", "—", "…")):
                        chunks.append(" ".join(cur_part))
                        cur_part = []
                    elif len(cur_part) >= 10:
                        chunks.append(" ".join(cur_part))
                        cur_part = []
                if cur_part:
                    if len(cur_part) <= 3 and chunks:
                        chunks[-1] = chunks[-1] + " " + " ".join(cur_part)
                    else:
                        chunks.append(" ".join(cur_part))

        mp3_path = os.path.join(audio_dir, f"{sc_id}.mp3") if audio_dir else ""
        if mp3_path and os.path.exists(mp3_path):
            aligned_chunks = align_chunks_to_waveform(mp3_path, chunks, scene_dur=speech_dur)
        else:
            total_chars = sum(len(c) for c in chunks) or 1
            t_ptr = 0.0
            aligned_chunks = []
            for idx, ch in enumerate(chunks):
                c_dur = round(speech_dur * (len(ch) / float(total_chars)), 3) if idx < len(chunks) - 1 else max(0.2, round(speech_dur - t_ptr, 3))
                aligned_chunks.append((t_ptr, t_ptr + c_dur, ch))
                t_ptr += c_dur

        for rel_st, rel_et, ch in aligned_chunks:
            st = _format_ass_time(cur_t + rel_st)
            et = _format_ass_time(cur_t + min(speech_dur, rel_et))

            # Ngắt dòng cân đối trước rồi tô màu từ khóa cho từng dòng
            w_list = ch.split()
            if len(ch) > 36 and len(w_list) >= 4:
                mid = len(w_list) // 2
                line1 = _highlight_ass_keywords(" ".join(w_list[:mid]))
                line2 = _highlight_ass_keywords(" ".join(w_list[mid:]))
                disp = line1 + r"\N" + line2
            else:
                disp = _highlight_ass_keywords(ch)

            pop_tag = r"{\fad(45,45)\t(0,75,\fscx106\fscy106)\t(75,155,\fscx100\fscy100)}"
            events.append(f"Dialogue: 0,{st},{et},ShortSub,,0,0,0,,{pop_tag}{disp}")

        cur_t += full_dur

    with open(ass_path, "w", encoding="utf-8") as f:
        f.write(header + "\n".join(events) + "\n")
    return ass_path


def _render_single_short_scene(sc: dict, sc_dur_info: dict, videos_dir: str, audio_dir: str, temp_dir: str, layout: str = "cinema_box") -> str:
    """
    Dựng 1 phân cảnh Short ở độ phân giải chuẩn 1080x1920 (9:16):
    - Phân bổ thời lượng cân bằng (không có shot dư < 2.6s bị nháy cụt).
    - Không dùng -stream_loop -1 gây giật về frame đầu; dùng setpts slow-mo mượt + tpad clone.
    - Áp dụng Micro-Fade 0.18s ở đầu và cuối phân cảnh, giữ nguyên hard-cut liền mạch cho các shot nội bộ.
    """
    sc_id = sc["id"]
    full_dur = sc_dur_info["full_dur"]
    scene_pause_s = SHORT_CONFIG["scene_pause_s"]
    shots = sc.get("shots", [])
    num_shots = len(shots)
    balanced_durs = allocate_balanced_shot_durations(full_dur, num_shots, min_tail_s=2.6)

    shot_norm_paths = []
    for s_idx, sh in enumerate(shots):
        s_dur = balanced_durs[s_idx] if s_idx < len(balanced_durs) else max(0.2, round(full_dur - s_idx * 10.0, 3))

        raw_mp4 = os.path.join(videos_dir, sh["img"])
        norm_mp4 = os.path.join(temp_dir, f"{sc_id}_shot_{s_idx}_norm916.mp4")

        fade_parts = []
        if s_idx == 0 and s_dur > 0.5:
            fade_parts.append("fade=t=in:st=0:d=0.18")
        if s_idx == num_shots - 1 and s_dur > 0.5:
            fade_parts.append(f"fade=t=out:st={max(0.0, s_dur - 0.18):.3f}:d=0.18")
        fade_suffix = ("," + ",".join(fade_parts)) if fade_parts else ""

        pts_prefix = f"setpts={round(s_dur / 9.85, 4)}*PTS," if s_dur > 9.95 else ""

        if layout == "native_9x16":
            vf_chain = (
                f"{pts_prefix}scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop=1080:1920,setsar=1,fps=30,tpad=stop_mode=clone:stop_duration=1.5{fade_suffix},format=yuv420p"
            )
            cmd = [
                "ffmpeg", "-y",
                "-i", raw_mp4,
                "-t", f"{s_dur:.3f}",
                "-vf", vf_chain,
                "-an",
                "-c:v", "libx264", "-preset", "fast", "-crf", "18",
                norm_mp4
            ]
        else:
            # Chế độ cinema_box: Nền Blurred Motion 1080x1920 + Khung trung tâm 1080x810 tại y=460
            vf_complex = (
                f"[0:v]{pts_prefix}scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop=1080:1920,boxblur=28:4,eq=brightness=-0.22:saturation=1.15[bg];"
                f"[0:v]{pts_prefix}scale=1080:810:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop=1080:810[fg];"
                f"[bg][fg]overlay=0:460,setsar=1,fps=30,tpad=stop_mode=clone:stop_duration=1.5{fade_suffix},format=yuv420p[vout]"
            )
            cmd = [
                "ffmpeg", "-y",
                "-i", raw_mp4,
                "-t", f"{s_dur:.3f}",
                "-filter_complex", vf_complex,
                "-map", "[vout]",
                "-an",
                "-c:v", "libx264", "-preset", "fast", "-crf", "18",
                norm_mp4
            ]

        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        shot_norm_paths.append(norm_mp4)

    # Nối các shots trong cảnh và gắn audio thuyết minh (+ pad 0.45s)
    concat_list_txt = os.path.join(temp_dir, f"{sc_id}_shots.txt")
    with open(concat_list_txt, "w", encoding="utf-8") as f:
        for p in shot_norm_paths:
            f.write(f"file '{os.path.abspath(p).replace(chr(92), '/')}'\n")

    scene_mp3 = os.path.join(audio_dir, f"{sc_id}.mp3")
    scene_out_mp4 = os.path.join(temp_dir, f"{sc_id}_rendered.mp4")

    cmd_scene = [
        "ffmpeg", "-y",
        "-f", "concat", "-safe", "0", "-i", concat_list_txt,
        "-i", scene_mp3,
        "-filter_complex", f"[1:a]apad=pad_dur={scene_pause_s:.3f}[aout]",
        "-map", "0:v", "-map", "[aout]",
        "-t", f"{full_dur:.3f}",
        "-c:v", "copy",
        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
        scene_out_mp4
    ]
    subprocess.run(cmd_scene, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return scene_out_mp4


# ==============================================================================
# BƯỚC 5: TẠO COVER 9:16 (< 250KB) & SEO METADATA CHUẨN YOUTUBE SHORTS / TIKTOK
# ==============================================================================
def generate_short_cover_and_seo(project_dir: str, clean_video_path: str, scenes: list, durations: dict, hook_title: str, badge_text: str):
    output_dir = os.path.join(project_dir, "output")
    slug = os.path.basename(project_dir.rstrip("\\/"))

    # Trích xuất khung hình đẹp nhất của cảnh mở đầu (scene_01_shot_0) làm nền Cover 9:16
    total_dur = sum(d["full_dur"] for d in durations.values())
    mid_t = min(4.0, max(1.5, total_dur * 0.06))
    raw_frame = os.path.join(output_dir, "_temp_cover_frame.jpg")

    cmd = [
        "ffmpeg", "-y", "-ss", f"{mid_t:.2f}",
        "-i", clean_video_path,
        "-frames:v", "1", "-q:v", "2",
        raw_frame
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    if os.path.exists(raw_frame):
        im = Image.open(raw_frame).convert("RGBA").resize((1080, 1920), Image.Resampling.LANCZOS)
        overlay = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        for y in range(1150, 1920):
            alpha = int(235 * ((y - 1150) / 770.0))
            draw.line([(0, y), (1080, y)], fill=(5, 8, 18, alpha))

        font_b = _get_font(38)
        font_t = _get_font(68)

        draw.rounded_rectangle([140, 1260, 940, 1340], radius=28, fill=(220, 38, 38, 250), outline=(255, 215, 0, 255), width=3)
        tb_b = draw.textbbox((0, 0), badge_text, font=font_b)
        draw.text(((1080 - (tb_b[2] - tb_b[0])) // 2, 1274), badge_text, font=font_b, fill=(255, 255, 255, 255))

        words = hook_title.upper().split()
        lines, cur = [], ""
        for w in words:
            test = (cur + " " + w).strip()
            tb = draw.textbbox((0, 0), test, font=font_t)
            if (tb[2] - tb[0]) <= 960:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                cur = w
        if cur:
            lines.append(cur)

        y_pos = 1380
        for idx, line in enumerate(lines[:3]):
            tb = draw.textbbox((0, 0), line, font=font_t)
            x_pos = (1080 - (tb[2] - tb[0])) // 2
            for dx in range(-5, 6):
                for dy in range(-5, 6):
                    if dx * dx + dy * dy <= 25:
                        draw.text((x_pos + dx, y_pos + dy), line, font=font_t, fill=(0, 0, 0, 255))
            c = (255, 230, 0, 255) if idx == len(lines[:3]) - 1 else (255, 255, 255, 255)
            draw.text((x_pos, y_pos), line, font=font_t, fill=c)
            y_pos += 86

        comp = Image.alpha_composite(im, overlay).convert("RGB")
        cover_1080 = os.path.join(output_dir, "cover_9x16_1080p.jpg")
        cover_720 = os.path.join(output_dir, "cover_9x16_720p.jpg")
        for q in (86, 80, 74, 68, 62):
            comp.save(cover_1080, "JPEG", quality=q, optimize=True)
            if os.path.getsize(cover_1080) <= 256000:
                break
        comp_720 = comp.resize((720, 1280), Image.Resampling.LANCZOS)
        for q in (82, 76, 70, 64, 58):
            comp_720.save(cover_720, "JPEG", quality=q, optimize=True)
            if os.path.getsize(cover_720) <= 256000:
                break
        try:
            os.remove(raw_frame)
        except Exception:
            pass

    # Tạo file SEO Metadata cho YouTube Shorts / TikTok / Reels
    seo_path = os.path.join(output_dir, "seo_short_metadata.md")
    ts_lines = []
    t_acc = 0.0
    for sc in scenes:
        sc_id = sc["id"]
        mm = int(t_acc // 60)
        ss = int(t_acc % 60)
        ts_lines.append(f"- `{mm:02d}:{ss:02d}` - {sc.get('title', sc_id)}")
        t_acc += durations[sc_id]["full_dur"]

    seo_content = f"""# 📱 BỘ METADATA ĐĂNG TẢI YOUTUBE SHORTS / TIKTOK / REELS
- **Dự án**: `{slug}`
- **Chủ đề**: Có Thể Bạn Chưa Biết? (Did You Know Science Short)
- **Thời lượng**: `{total_dur:.2f}s` (Chuẩn Short < 2 phút)

## 🎯 3 Phương án Tiêu đề Viral (Title Options)
1. **{hook_title} | Có Thể Bạn Chưa Biết? #Shorts**
2. **Sự Thật Khoa Học Gây Sốc: {hook_title} #KhoaHoc #Shorts**
3. **99% Con Người Chưa Biết Bí Mật Này: {hook_title}!**

## 📝 Mô tả Video (Description)
{scenes[0].get('narration', '')}

⏱️ **Cấu trúc thời gian (Timestamps):**
{chr(10).join(ts_lines)}

#CoTheBanChuaBiet #KhoaHoc #BiAn #KhamPha #Shorts #TrendingKhoaHoc
"""
    with open(seo_path, "w", encoding="utf-8") as f:
        f.write(seo_content)

    return seo_path


def generate_short_qc_contact_sheet(project_dir: str, scenes: list) -> str:
    """
    Tự động trích xuất frame đại diện từ từng shot trong dự án Short và ghép thành bảng
    qc/contact_sheet.jpg để kiểm định chất lượng thị giác & tính liên tục vật lý (Upgrade 5).
    """
    qc_dir = os.path.join(project_dir, "qc")
    videos_dir = os.path.join(project_dir, "videos")
    os.makedirs(qc_dir, exist_ok=True)

    frame_items = []
    for sc in scenes:
        sc_id = sc["id"]
        sc_num = sc_id.replace("scene_", "sc")
        for s_idx, sh in enumerate(sc.get("shots", [])):
            mp4_path = os.path.join(videos_dir, sh["img"])
            if not os.path.exists(mp4_path):
                continue
            for t_sec, t_tag in [(2.5, "2s"), (7.5, "7s")]:
                frame_jpg = os.path.join(qc_dir, f"frame_{sc_id}_shot_{s_idx}_{t_tag}.jpg")
                cmd = [
                    "ffmpeg", "-y", "-ss", str(t_sec),
                    "-i", mp4_path,
                    "-frames:v", "1", "-q:v", "2",
                    frame_jpg
                ]
                subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                if os.path.exists(frame_jpg) and os.path.getsize(frame_jpg) > 1000:
                    frame_items.append((f"{sc_num}_s{s_idx}_{t_tag}", frame_jpg))

    if not frame_items:
        return ""

    cols = 4 if len(frame_items) >= 8 else min(4, max(2, int(math.ceil(math.sqrt(len(frame_items))))))
    rows = int(math.ceil(len(frame_items) / float(cols)))
    cell_w, cell_h = 270, 480
    sheet = Image.new("RGB", (cols * cell_w, rows * cell_h), (15, 23, 42))
    draw = ImageDraw.Draw(sheet)
    label_font = _get_font(18)

    for idx, (label, fpath) in enumerate(frame_items):
        r, c = divmod(idx, cols)
        x0, y0 = c * cell_w, r * cell_h
        try:
            with Image.open(fpath) as im:
                thumb = im.convert("RGB").resize((cell_w - 6, cell_h - 6), Image.Resampling.LANCZOS)
                sheet.paste(thumb, (x0 + 3, y0 + 3))
            draw.rectangle([x0 + 8, y0 + 8, x0 + 165, y0 + 36], fill=(0, 0, 0))
            draw.text((x0 + 14, y0 + 11), label, font=label_font, fill=(255, 230, 0))
        except Exception:
            pass

    sheet_path = os.path.join(qc_dir, "contact_sheet.jpg")
    sheet.save(sheet_path, "JPEG", quality=88, optimize=True)
    return sheet_path
def run_short_production(
    project_slug_or_dir: str,
    layout: str = "cinema_box",
    hook_title: str = None,
    badge_text: str = SHORT_CONFIG["badge_default"],
    skip_video_gen: bool = False
):
    project_dir = resolve_project_dir(project_slug_or_dir)
    slug = os.path.basename(project_dir.rstrip("\\/"))
    audio_dir = os.path.join(project_dir, "audio")
    videos_dir = os.path.join(project_dir, "videos")
    images_dir = os.path.join(project_dir, "images")
    output_dir = os.path.join(project_dir, "output")
    temp_dir = os.path.join(output_dir, "temp_short_pipeline")

    for d in [audio_dir, videos_dir, images_dir, output_dir, temp_dir]:
        os.makedirs(d, exist_ok=True)

    print("=" * 80)
    print("⚡ UNIVERSAL STUDIO - PIPELINE CHUYÊN BIỆT SHORT VIDEO (< 2 PHÚT)")
    print(f"📁 Dự án: {project_dir}")
    print(f"📐 Chế độ hiển thị 9:16: {layout}")
    print("=" * 80)

    # Bước 1: Thu âm VieNeu-TTS & Đo thời lượng
    durations = ensure_short_tts(project_dir, voice_name=TTS_CONFIG.get("voice_name", "Thiện Minh"))

    # Bước 2: Đồng bộ N-Shot trong script.json
    scenes = sync_short_shots_with_durations(project_dir, durations, layout=layout)

    if not hook_title:
        hook_title = scenes[0].get("hook_banner") or scenes[0].get("title") or slug.replace("_", " ").upper()

    # Bước 3: Sinh Video Clip AI đa luồng
    if not skip_video_gen:
        generate_all_short_videos(project_dir, scenes, layout=layout)

    # Bước 4: Render từng Scene ở chuẩn 1080x1920
    print("\n🎬 [BƯỚC 4] Đang dựng các phân cảnh dọc 1080x1920 (30fps)...")
    rendered_scenes = []
    for idx, sc in enumerate(scenes):
        sc_id = sc["id"]
        print(f"    • Dựng {sc_id}: {sc.get('title', sc_id)} ({durations[sc_id]['full_dur']:.2f}s)...")
        sc_mp4 = _render_single_short_scene(sc, durations[sc_id], videos_dir, audio_dir, temp_dir, layout=layout)
        rendered_scenes.append(sc_mp4)

    # Ghép nối thành unmixed vertical master
    concat_all_txt = os.path.join(temp_dir, "all_scenes.txt")
    with open(concat_all_txt, "w", encoding="utf-8") as f:
        for p in rendered_scenes:
            f.write(f"file '{os.path.abspath(p).replace(chr(92), '/')}'\n")

    unmixed_mp4 = os.path.join(temp_dir, "short_unmixed_9x16.mp4")
    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_all_txt,
        "-c", "copy", unmixed_mp4
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Hòa âm nhạc nền theo chủ đề với Dynamic Sidechain Ducking (Fade-in 0.8s, Fade-out 1.5s, chuẩn -14 LUFS)
    total_dur = sum(d["full_dur"] for d in durations.values())
    bgm_path = os.path.join(project_dir, "bgm_short.wav")
    if not os.path.exists(bgm_path):
        build_curated_bgm_for_project(project_dir, bgm_path, target_duration_s=max(120, int(total_dur) + 20))

    clean_out_mp4 = os.path.join(output_dir, f"{slug}_short_clean_9x16.mp4")
    bgm_vol = SHORT_CONFIG["bgm_volume"]
    swell_vol = round(min(0.48, max(0.32, bgm_vol * 1.45)), 3)
    fade_out_st = max(0.0, total_dur - 1.5)

    sidechain_mix_filter = (
        f"[0:a]asplit=2[vo_sc][vo_mix];"
        f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{total_dur:.3f},"
        f"volume={swell_vol},afade=t=in:ss=0:d=0.8,afade=t=out:st={fade_out_st:.3f}:d=1.5[bgm_raw];"
        f"[bgm_raw][vo_sc]sidechaincompress=threshold=0.015:ratio=4.5:attack=40:release=550:makeup=1.0[bgm_ducked];"
        f"[vo_mix][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
        f"loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
    )
    mix_cmd = [
        "ffmpeg", "-y",
        "-i", unmixed_mp4,
        "-i", bgm_path,
        "-filter_complex", sidechain_mix_filter,
        "-map", "0:v", "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
        "-movflags", "+faststart",
        clean_out_mp4
    ]
    res_mix = subprocess.run(mix_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if res_mix.returncode != 0:
        fallback_mix_filter = (
            f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{total_dur:.3f},"
            f"volume={bgm_vol},afade=t=in:ss=0:d=0.8,afade=t=out:st={fade_out_st:.3f}:d=1.5[bgm];"
            f"[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            f"loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
        )
        mix_cmd[mix_cmd.index("-filter_complex") + 1] = fallback_mix_filter
        subprocess.run(mix_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Xuất phụ đề rời .SRT (Waveform-aligned)
    srt_path = os.path.join(output_dir, f"{slug}_short_subtitles.srt")
    generate_srt(scenes, audio_dir, srt_path, scene_pause_s=SHORT_CONFIG["scene_pause_s"])

    # Xuất bản Captioned 9:16 (Tích hợp Badge + Hook Title + Phụ đề động ASS Lato Black & Highlight từ khóa)
    overlay_png = os.path.join(temp_dir, "short_overlay.png")
    _create_short_overlay_png(overlay_png, badge_text=badge_text, hook_title=hook_title, layout=layout)

    ass_path = os.path.join(temp_dir, "short_subs.ass")
    _generate_short_ass_subtitles(scenes, durations, ass_path, audio_dir=audio_dir)

    fonts_src_dir = os.path.join(_MODULE_DIR, "fonts")
    fonts_temp_dir = os.path.join(temp_dir, "fonts")
    if os.path.exists(fonts_src_dir):
        shutil.copytree(fonts_src_dir, fonts_temp_dir, dirs_exist_ok=True)

    captioned_out_mp4 = os.path.join(output_dir, f"{slug}_short_captioned_9x16.mp4")
    cap_filter = f"[0:v][1:v]overlay=0:0,subtitles=short_subs.ass:fontsdir=fonts,format=yuv420p[vout]"
    subprocess.run([
        "ffmpeg", "-y",
        "-i", os.path.abspath(clean_out_mp4),
        "-i", os.path.abspath(overlay_png),
        "-filter_complex", cap_filter,
        "-map", "[vout]", "-map", "0:a",
        "-c:v", "libx264", "-preset", "medium", "-crf", "18",
        "-c:a", "copy",
        "-movflags", "+faststart",
        os.path.abspath(captioned_out_mp4)
    ], cwd=temp_dir, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Bước 5: Tạo Cover 9:16, SEO Metadata & Bảng QC Contact Sheet
    seo_path = generate_short_cover_and_seo(
        project_dir=project_dir,
        clean_video_path=clean_out_mp4,
        scenes=scenes,
        durations=durations,
        hook_title=hook_title,
        badge_text=badge_text
    )
    qc_sheet_path = generate_short_qc_contact_sheet(project_dir, scenes)

    # Dọn dẹp thư mục tạm
    shutil.rmtree(temp_dir, ignore_errors=True)
    if os.path.exists(images_dir):
        for fn in os.listdir(images_dir):
            if fn.endswith(("_last_frame.jpg", "_last_frame.png", ".tmp")):
                try:
                    os.remove(os.path.join(images_dir, fn))
                except Exception:
                    pass

    print("\n" + "=" * 80)
    print("🏆 HOÀN TẤT SẢN XUẤT SHORT VIDEO (< 2 PHÚT) CHUẨN STUDIO!")
    print(f"📱 1. Bản Clean 9:16 (Không chữ): {clean_out_mp4}")
    print(f"🔥 2. Bản Full Hook & Phụ đề động: {captioned_out_mp4}")
    print(f"📝 3. Phụ đề rời (.SRT): {srt_path}")
    print(f"🖼️ 4. Ảnh bìa dọc 9:16: {os.path.join(output_dir, 'cover_9x16_1080p.jpg')}")
    if qc_sheet_path:
        print(f"🔍 5. Bảng kiểm định QC Contact Sheet: {qc_sheet_path}")
    print(f"📊 6. Hồ sơ SEO Shorts/TikTok: {seo_path}")
    print(f"⏱️ Tổng thời lượng: {total_dur:.2f}s ({total_dur/60.0:.2f} phút)")
    print("=" * 80)
    return clean_out_mp4, captioned_out_mp4, srt_path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Standalone Short Video (< 2 min) Production Pipeline - Series: Có Thể Bạn Chưa Biết")
    parser.add_argument("--project", required=True, help="Đường dẫn hoặc slug dự án (ví dụ: projects/short_dark_oxygen)")
    parser.add_argument("--layout", choices=["cinema_box", "native_9x16"], default="cinema_box", help="Chế độ khung hình dọc 9:16")
    parser.add_argument("--hook", default=None, help="Tiêu đề Hook hiển thị trên đỉnh video")
    parser.add_argument("--badge", default=SHORT_CONFIG["badge_default"], help="Nhãn series trên đỉnh video")
    parser.add_argument("--skip-video-gen", action="store_true", help="Bỏ qua bước gọi Muse2API nếu đã có đủ video")
    args = parser.parse_args()

    run_short_production(
        project_slug_or_dir=args.project,
        layout=args.layout,
        hook_title=args.hook,
        badge_text=args.badge,
        skip_video_gen=args.skip_video_gen
    )
