# -*- coding: utf-8 -*-
"""
universal_studio/kids_pipeline.py
Pipeline Dựng Phim Hoạt Hình 3D YouTube Kids Quốc Tế (Global Non-Verbal Kids Animation Pipeline):
- KHÔNG dùng thuyết minh TTS, KHÔNG dùng phụ đề .SRT (100% ngôn ngữ hình thể & biểu cảm quốc tế).
- GIỮ NGUYÊN 100% ÂM THANH GỐC CỦA VIDEO MUSE (tiếng động, tiếng cười, hiệu ứng môi trường).
- Tự động khử tiếng bụp/khựng khi chuyển cảnh bằng Micro-Fade (0.15s fade-in/out mỗi shot).
- Chơi trọn vẹn 100% thời lượng thực tế của mỗi video clip (10.0s/shot).
- Chuẩn hóa âm thanh phát sóng YouTube Quốc tế: -14 LUFS, -1.0 dBTP, 48kHz Stereo, AAC 256kbps.
- Tự động trích xuất YouTube Short 9:16 (1080x1920) không chữ (Clean Kids Short) giữ nguyên tiếng gốc.
- Tự động tạo bộ Thumbnail 1080p & 720p (< 250KB) rực rỡ chuẩn YouTube Kids.
"""

import os
import sys
import json
import time
import shutil
import argparse
import subprocess
from PIL import Image, ImageEnhance

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
if _MODULE_DIR not in sys.path:
    sys.path.insert(0, _MODULE_DIR)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)


def _probe_video_info(video_path: str) -> tuple[float, bool]:
    """
    Kiểm tra thời lượng thực tế (giây) và xem file MP4 có sẵn kênh âm thanh (audio stream) hay không.
    """
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=codec_type",
        "-of", "json",
        video_path
    ]
    try:
        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
        info = json.loads(res.stdout)
        dur = float(info.get("format", {}).get("duration", 10.0))
        streams = info.get("streams", [])
        has_audio = any(s.get("codec_type") == "audio" for s in streams)
        return dur, has_audio
    except Exception:
        return 10.0, True


def normalize_kids_shot_with_native_audio(input_mp4: str, output_mp4: str, dialogue_audio: str = None, fps: int = 30) -> float:
    """
    Chuẩn hóa 1 shot video 1080p 30fps VÀ giữ nguyên 100% âm thanh gốc của video Muse.
    Nếu có file âm thanh thoại nhân vật (dialogue_audio), tự động hòa âm (amix) mượt mà với âm thanh nền video.
    Áp dụng Micro-Fade (0.15s đầu và cuối shot) để nối các shot mượt tuyệt đối, không bị tiếng tách/bụp.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_mp4)), exist_ok=True)
    dur, has_audio = _probe_video_info(input_mp4)
    fade_out_st = max(0.1, round(dur - 0.18, 3))

    vf = f"scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,fps={fps},format=yuv420p"

    has_dialogue = bool(dialogue_audio and os.path.exists(dialogue_audio) and os.path.getsize(dialogue_audio) > 1000)

    if has_dialogue:
        # Hòa âm tiếng thoại nhân vật (ưu tiên rõ ràng) với âm thanh môi trường gốc của video Muse
        filter_complex = (
            f"[0:v]{vf}[vout];"
            f"[0:a]volume=0.65,afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out_st}:d=0.18[v_fx];"
            f"[1:a]volume=1.20,aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[voice];"
            f"[v_fx][voice]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
        )
        cmd = [
            "ffmpeg", "-y",
            "-i", input_mp4,
            "-i", dialogue_audio,
            "-filter_complex", filter_complex,
            "-map", "[vout]", "-map", "[aout]",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
            "-pix_fmt", "yuv420p",
            output_mp4
        ]
    elif has_audio:
        af = (
            f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"afade=t=in:st=0:d=0.15,afade=t=out:st={fade_out_st}:d=0.18"
        )
        cmd = [
            "ffmpeg", "-y",
            "-i", input_mp4,
            "-vf", vf,
            "-af", af,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
            "-pix_fmt", "yuv420p",
            output_mp4
        ]
    else:
        # Fallback nếu có clip hiếm hoi không có kênh tiếng -> chèn luồng stereo im lặng để concat không lỗi
        cmd = [
            "ffmpeg", "-y",
            "-i", input_mp4,
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-vf", vf,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
            "-shortest",
            "-pix_fmt", "yuv420p",
            output_mp4
        ]

    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return dur


def generate_clean_kids_short(master_video_path: str, output_short_path: str, total_dur: float):
    """
    Trích xuất YouTube Short 9:16 (1080x1920) dành riêng cho YouTube Kids Quốc tế:
    - Lấy 20s mở đầu (Hook đáng yêu) + 25s cao trào giữa phim (Tổng ~45s).
    - Nền Blurred Motion rực rỡ + Khung chính ở giữa + KHÔNG CHÈN CHỮ để trẻ em mọi quốc gia đều xem được.
    - Giữ nguyên 100% âm thanh gốc từ Video Master.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_short_path)), exist_ok=True)
    temp_dir = os.path.join(os.path.dirname(output_short_path), "temp_kids_short")
    os.makedirs(temp_dir, exist_ok=True)

    hook_dur = min(20.0, total_dur * 0.4)
    climax_start = max(hook_dur + 2.0, round(total_dur * 0.50, 2))
    climax_dur = min(25.0, max(10.0, total_dur - climax_start - 2.0))

    seg1 = os.path.join(temp_dir, "seg1.mp4")
    seg2 = os.path.join(temp_dir, "seg2.mp4")
    concat_raw = os.path.join(temp_dir, "short_raw.mp4")
    concat_txt = os.path.join(temp_dir, "concat.txt")

    subprocess.run([
        "ffmpeg", "-y", "-ss", "0", "-t", f"{hook_dur:.2f}",
        "-i", master_video_path,
        "-af", f"afade=t=out:st={max(0.1, hook_dur-0.2):.2f}:d=0.2",
        "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", "-ar", "48000", "-ac", "2",
        seg1
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    subprocess.run([
        "ffmpeg", "-y", "-ss", f"{climax_start:.2f}", "-t", f"{climax_dur:.2f}",
        "-i", master_video_path,
        "-af", f"afade=t=in:st=0:d=0.2,afade=t=out:st={max(0.1, climax_dur-0.4):.2f}:d=0.4",
        "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", "-ar", "48000", "-ac", "2",
        seg2
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    with open(concat_txt, "w", encoding="utf-8") as f:
        f.write(f"file '{os.path.abspath(seg1).replace(chr(92), '/')}'\n")
        f.write(f"file '{os.path.abspath(seg2).replace(chr(92), '/')}'\n")

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", concat_raw
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # Dựng khung 9:16 (1080x1920) Clean Cinema cho Kids (không chữ, màu sắc tươi sáng)
    filter_complex = (
        "[0:v]scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,"
        "boxblur=25:5,eq=saturation=1.25:brightness=-0.05[bg];"
        "[0:v]scale=1080:810:force_original_aspect_ratio=increase,crop=1080:810,"
        "eq=saturation=1.10:contrast=1.04[fg];"
        "[bg][fg]overlay=0:(H-h)/2,format=yuv420p[vout]"
    )

    subprocess.run([
        "ffmpeg", "-y",
        "-i", concat_raw,
        "-filter_complex", filter_complex,
        "-map", "[vout]", "-map", "0:a",
        "-c:v", "libx264", "-preset", "fast", "-crf", "18",
        "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
        output_short_path
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    shutil.rmtree(temp_dir, ignore_errors=True)
    return output_short_path


def generate_kids_thumbnails(master_video_path: str, output_dir: str, total_dur: float):
    """
    Trích xuất 2 khung hình biểu cảm rực rỡ nhất từ Video Master để làm Thumbnail YouTube Kids Quốc tế
    (100% Clean Expressive 3D Art, tăng độ tươi màu +18%, xuất cả bản 1080p và 720p < 250KB).
    """
    os.makedirs(output_dir, exist_ok=True)
    ts1 = min(max(1.0, round(total_dur * 0.22, 1)), max(0.5, total_dur - 1.0))
    ts2 = min(max(2.0, round(total_dur * 0.68, 1)), max(0.8, total_dur - 0.5))
    timestamps = [ts1, ts2]
    labels = ["A", "B"]

    for label, ts in zip(labels, timestamps):
        raw_jpg = os.path.join(output_dir, f"_tmp_thumb_{label}.jpg")
        out_1080 = os.path.join(output_dir, f"thumbnail_{label}_1080p.jpg")
        out_720 = os.path.join(output_dir, f"thumbnail_{label}_720p.jpg")

        subprocess.run([
            "ffmpeg", "-y", "-ss", f"{ts:.2f}", "-i", master_video_path,
            "-vframes", "1", "-q:v", "2", raw_jpg
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        if os.path.exists(raw_jpg):
            with Image.open(raw_jpg) as im:
                im = im.convert("RGB")
                # Tăng nhẹ độ tươi màu (Saturation) và độ nét (Sharpness) chuẩn hoạt hình thiếu nhi
                im = ImageEnhance.Color(im).enhance(1.18)
                im = ImageEnhance.Contrast(im).enhance(1.06)
                im = ImageEnhance.Sharpness(im).enhance(1.15)

                # Master 1080p < 245KB
                im_1080 = im.resize((1920, 1080), Image.LANCZOS)
                q_1080 = 92
                while q_1080 >= 40:
                    im_1080.save(out_1080, "JPEG", quality=q_1080, optimize=True)
                    if os.path.getsize(out_1080) < 245 * 1024:
                        break
                    q_1080 -= 5
                if os.path.getsize(out_1080) >= 245 * 1024:
                    for fallback_q in range(35, 15, -5):
                        im_1080.save(out_1080, "JPEG", quality=fallback_q, optimize=True)
                        if os.path.getsize(out_1080) < 245 * 1024:
                            break

                # YouTube 720p < 245KB
                im_720 = im.resize((1280, 720), Image.LANCZOS)
                q_720 = 88
                while q_720 >= 40:
                    im_720.save(out_720, "JPEG", quality=q_720, optimize=True)
                    if os.path.getsize(out_720) < 245 * 1024:
                        break
                    q_720 -= 5
                if os.path.getsize(out_720) >= 245 * 1024:
                    for fallback_q in range(35, 15, -5):
                        im_720.save(out_720, "JPEG", quality=fallback_q, optimize=True)
                        if os.path.getsize(out_720) < 245 * 1024:
                            break
            os.remove(raw_jpg)


def run_kids_production(project_dir: str, bgm_volume: float = 0.0, with_intro: bool = None):
    print("=" * 80)
    print("🧸 UNIVERSAL STUDIO AI - GLOBAL YOUTUBE KIDS PIPELINE (100% NATIVE AUDIO, NO VOICEOVER)")
    print(f"📁 Thư mục dự án: {project_dir}")
    print("=" * 80)

    script_path = os.path.join(project_dir, "script.json")
    if not os.path.exists(script_path):
        raise FileNotFoundError(f"Không tìm thấy script.json tại: {script_path}")

    with open(script_path, "r", encoding="utf-8") as f:
        scenes = json.load(f)

    videos_dir = os.path.join(project_dir, "videos")
    images_dir = os.path.join(project_dir, "images")
    output_dir = os.path.join(project_dir, "output")
    temp_dir = os.path.join(output_dir, "temp_kids_render")

    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(temp_dir, exist_ok=True)

    normalized_shots = []
    total_dur = 0.0
    shot_counter = 0

    print(f"📋 Đã tải kịch bản Kids: {len(scenes)} phân cảnh.")

    for idx, sc in enumerate(scenes):
        sc_id = sc["id"]
        title = sc.get("title", sc_id)
        shots_spec = list(sc.get("shots", []))

        print(f"\n[{idx+1}/{len(scenes)}] 🎬 Chuẩn hóa phân cảnh Kids (Giữ tiếng gốc): {sc_id} - {title} ({len(shots_spec)} shots)")

        for s_idx, shot_info in enumerate(shots_spec):
            mp4_name = shot_info["img"]
            raw_mp4 = os.path.join(videos_dir, mp4_name)
            if not os.path.exists(raw_mp4):
                raise FileNotFoundError(
                    f"Thiếu video clip: {raw_mp4}! Hãy chạy n_shot_video_generator.py để sinh đủ 100% video trước."
                )

            # Tìm kiếm file thoại nhân vật bổ sung nếu có (audio/sc_id_shot_0.mp3 hoặc audio/sc_id.mp3)
            audio_dir = os.path.join(project_dir, "audio")
            shot_base = os.path.splitext(mp4_name)[0]
            cand_audios = [
                os.path.join(audio_dir, f"{shot_base}.mp3"),
                os.path.join(audio_dir, f"{shot_base}.wav"),
                os.path.join(audio_dir, f"{sc_id}_shot_{s_idx}.mp3"),
                os.path.join(audio_dir, f"{sc_id}.mp3") if s_idx == 0 else None,
            ]
            dialogue_file = next((f for f in cand_audios if f and os.path.exists(f) and os.path.getsize(f) > 1000), None)

            norm_mp4 = os.path.join(temp_dir, f"norm_{shot_counter:04d}_{mp4_name}")
            dur = normalize_kids_shot_with_native_audio(raw_mp4, norm_mp4, dialogue_audio=dialogue_file)
            normalized_shots.append(norm_mp4)
            total_dur += dur
            shot_counter += 1
            print(f"    ✓ Shot {s_idx}: {mp4_name} ({dur:.2f}s - Native Audio Preserved)")

    # Ghép nối toàn bộ các shot đã chuẩn hóa
    unmixed_mp4 = os.path.join(temp_dir, "kids_unmixed.mp4")
    concat_txt = os.path.join(temp_dir, "kids_concat_list.txt")
    with open(concat_txt, "w", encoding="utf-8") as f:
        for p in normalized_shots:
            f.write(f"file '{os.path.abspath(p).replace(chr(92), '/')}'\n")

    subprocess.run([
        "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", concat_txt, "-c", "copy", unmixed_mp4
    ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    slug = os.path.basename(project_dir.rstrip("\\/"))
    final_output_mp4 = os.path.join(output_dir, f"{slug}_kids_master_1080p.mp4")
    clean_master_mp4 = os.path.join(temp_dir, f"{slug}_clean_master.mp4")
    bgm_path = os.path.join(project_dir, "bgm_ambient.wav")

    print("\n🔊 CHUẨN HÓA ÂM THANH YOUTUBE BROADCAST (-14 LUFS, 48kHz Stereo 256kbps)...")
    fade_out_start = max(0.0, total_dur - 2.5)

    if bgm_volume > 0.0 and os.path.exists(bgm_path):
        # Tùy chọn trộn thêm một lớp nhạc nền rất nhẹ phía dưới tiếng gốc của video
        filter_complex = (
            f"[0:a]volume=1.0[native];"
            f"[1:a]volume={bgm_volume:.3f},afade=t=in:st=0:d=2.0,afade=t=out:st={fade_out_start:.2f}:d=2.5[bgm];"
            f"[native][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            f"loudnorm=I=-14:TP=-1.0:LRA=11[aout]"
        )
        cmd_master = [
            "ffmpeg", "-y",
            "-i", unmixed_mp4,
            "-stream_loop", "-1", "-i", bgm_path,
            "-filter_complex", filter_complex,
            "-map", "0:v", "-map", "[aout]",
            "-c:v", "copy",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
            "-shortest",
            clean_master_mp4
        ]
    else:
        # Mặc định: Giữ 100% âm thanh gốc thuần túy của video Muse, chuẩn hóa -14 LUFS
        cmd_master = [
            "ffmpeg", "-y",
            "-i", unmixed_mp4,
            "-af", f"afade=t=in:st=0:d=1.0,afade=t=out:st={fade_out_start:.2f}:d=2.0,loudnorm=I=-14:TP=-1.0:LRA=11",
            "-c:v", "copy",
            "-c:a", "aac", "-ar", "48000", "-ac", "2", "-b:a", "256k",
            clean_master_mp4
        ]

    subprocess.run(cmd_master, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    # 1. Xuất YouTube Short 9:16 Quốc tế (Clean, không chữ, giữ tiếng gốc, không dính Intro)
    short_mp4 = os.path.join(output_dir, f"{slug}_kids_short_9x16.mp4")
    print("\n📱 ĐANG XUẤT YOUTUBE SHORT 9:16 QUỐC TẾ (CLEAN NON-VERBAL SHORT)...")
    generate_clean_kids_short(clean_master_mp4, short_mp4, total_dur)

    # 2. Xuất Thumbnail 1080p & 720p (< 250KB) từ các cảnh gốc sạch đẹp
    print("\n🖼️ ĐANG XUẤT THUMBNAIL YOUTUBE KIDS QUỐC TẾ (1080p & 720p < 250KB)...")
    generate_kids_thumbnails(clean_master_mp4, output_dir, total_dur)

    # 3. Xác định ghép Intro kênh + 1.0s Hold + Push Blur (mặc định bật cho Season 2 Ep 10-15 hoặc khi with_intro=True)
    is_season2 = any(f"ep{i}" in slug.lower() for i in range(10, 16)) or "season2" in slug.lower()
    enable_intro = with_intro if with_intro is not None else is_season2

    if enable_intro:
        print("\n🎬 ĐANG TỰ ĐỘNG GHÉP INTRO + 1.0s HOLD + PUSH BLUR VÀO VIDEO MASTER...")
        try:
            from pathlib import Path
            from intro_manager import attach_intro_with_push_blur, OUTPUT_DIR as INTRO_OUT_DIR, build_compact_intro
            intro_mp4 = INTRO_OUT_DIR / "bobo_lulu_compact_intro_1080p.mp4"
            if not intro_mp4.exists():
                intro_mp4 = build_compact_intro()
            attach_intro_with_push_blur(
                intro_mp4,
                Path(clean_master_mp4),
                Path(final_output_mp4),
                hold_seconds=1.0,
                transition_dur=0.75
            )
            print(f"🌟 Video Master có Intro hoàn tất: {final_output_mp4}")
        except Exception as e:
            print(f"⚠️ Lỗi khi ghép intro: {e}, fallback sử dụng clean master.")
            shutil.copyfile(clean_master_mp4, final_output_mp4)
    else:
        # Không dùng intro -> copy clean master thành final_output_mp4
        shutil.copyfile(clean_master_mp4, final_output_mp4)

    # Dọn dẹp file tạm
    shutil.rmtree(temp_dir, ignore_errors=True)
    if os.path.exists(images_dir):
        for f in os.listdir(images_dir):
            if f.endswith(("_last_frame.jpg", "_last_frame.png", "_temp.jpg", ".tmp")):
                try:
                    os.remove(os.path.join(images_dir, f))
                except Exception:
                    pass

    print("\n" + "=" * 80)
    print("🏆 XUẤT BẢN THÀNH CÔNG PHIM HOẠT HÌNH YOUTUBE KIDS QUỐC TẾ!")
    print(f"📁 Video Master 1080p (16:9): {final_output_mp4}")
    print(f"📱 Video YouTube Short (9:16): {short_mp4}")
    print(f"🖼️ Thumbnails: {output_dir}\\thumbnail_A_1080p.jpg & thumbnail_B_1080p.jpg")
    print(f"⏱️ Tổng thời lượng: {total_dur:.2f}s ({total_dur/60.0:.2f} phút | {shot_counter} video clips)")
    print("🔊 Âm thanh: 100% Native Muse Video Audio (-14 LUFS, 48kHz Stereo 256kbps)")
    print("🌍 Thị trường: Global Non-Verbal (Mỹ, Anh, EU, Nhật, Hàn, Brazil...)")
    print("=" * 80)
    return final_output_mp4, short_mp4


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Global YouTube Kids Non-Verbal Pipeline")
    parser.add_argument("--project", type=str, required=True, help="Đường dẫn thư mục dự án (ví dụ: projects/baby_dino_adventure)")
    parser.add_argument("--bgm-volume", type=float, default=0.0, help="Âm lượng nhạc nền phụ trợ (0.0 = tắt nhạc nền, chỉ giữ tiếng gốc video)")
    parser.add_argument("--with-intro", dest="with_intro", action="store_true", default=None, help="Tự động ghép Intro kênh + 1.0s Hold + Push Blur vào đầu phim")
    parser.add_argument("--no-intro", dest="with_intro", action="store_false", help="Không ghép Intro vào đầu phim")
    args = parser.parse_args()

    run_kids_production(args.project, bgm_volume=args.bgm_volume, with_intro=args.with_intro)
