# -*- coding: utf-8 -*-
"""
universal_studio/renderer.py
Bộ dựng video chuyên nghiệp (Universal Video Renderer) Full HD 1080p:
- Khung hình sạch 100% (Clean Cinematic Video), không có HUD hay hardcode phụ đề che hình.
- Tiền xử lý 4K (3840x2160) khử rung lắc hoàn toàn cho các chuyển động Ken Burns.
- Hỗ trợ 'static' cho các phân cảnh thử nghiệm tương tác và sơ đồ khoa học.
- Tự động ghép nối các shot thành scene và ghép toàn bộ các scene thành master track.
"""

import os
import subprocess
from PIL import Image

def prepare_16_9_frame(input_path, output_path, target_w=1920, target_h=1080):
    """
    Chuẩn hóa ảnh bất kỳ về tỷ lệ 16:9 (1920x1080) chất lượng cao.
    Không làm méo ảnh, tự động căn giữa và crop thông minh nếu cần.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    with Image.open(input_path) as im:
        im = im.convert("RGB")
        w, h = im.size
        target_ratio = target_w / float(target_h)
        img_ratio = w / float(h)

        if img_ratio > target_ratio:
            # Ảnh quá rộng -> crop 2 bên
            new_w = int(h * target_ratio)
            left = (w - new_w) // 2
            im = im.crop((left, 0, left + new_w, h))
        else:
            # Ảnh quá cao -> crop trên dưới
            new_h = int(w / target_ratio)
            top = (h - new_h) // 2
            im = im.crop((0, top, w, top + new_h))

        im = im.resize((target_w, target_h), Image.LANCZOS)
        im.save(output_path, quality=95)
    return output_path

def allocate_balanced_shot_durations(total_dur: float, num_shots: int, min_tail_s: float = 2.6) -> list:
    """
    Phân bổ thời lượng thông minh cho N shots trong 1 phân cảnh:
    - Nếu chỉ có 1 shot: chơi trọn total_dur (nếu > 10s sẽ được render_single_shot giãn slow-mo mượt).
    - Nếu tổng thời lượng > num_shots * 10.0s (ví dụ 21.4s cho 2 shots): chia đều (10.7s/shot) để giãn slow-mo nhẹ 7%.
    - Nếu shot cuối cùng có phần dư quá ngắn (< min_tail_s, ví dụ 1.2s): tự động mượn nhẹ thời lượng từ các shot trước
      để shot cuối luôn đủ ít nhất min_tail_s (2.6s), triệt tiêu hoàn toàn lỗi nháy cảnh cụt ngủn.
    """
    if num_shots <= 0:
        return []
    if num_shots == 1:
        return [round(max(0.2, total_dur), 3)]

    if total_dur >= num_shots * 10.0:
        even_dur = round(total_dur / float(num_shots), 3)
        durs = [even_dur] * (num_shots - 1)
        durs.append(round(max(0.2, total_dur - sum(durs)), 3))
        return durs

    # Phân bổ chuẩn 10s cho các shot đầu và phần dư cho shot cuối
    durs = []
    for i in range(num_shots - 1):
        durs.append(min(10.0, max(0.2, round(total_dur - i * 10.0, 3))))
    rem = round(total_dur - sum(durs), 3)

    if rem < min_tail_s and total_dur >= min_tail_s * num_shots:
        # Cần mượn (min_tail_s - rem) từ các shot phía trước
        target_tail = min(min_tail_s, round(total_dur / float(num_shots), 3))
        needed = round(target_tail - rem, 3)
        borrow_per_shot = round(needed / float(num_shots - 1), 3)
        durs = [round(max(min_tail_s, d - borrow_per_shot), 3) for d in durs]
        rem = round(max(0.2, total_dur - sum(durs)), 3)

    durs.append(max(0.2, rem))
    return durs


def render_single_shot(bg_img, motion_type, duration_s, output_path, fps=30, fade_in_s=0.0, fade_out_s=0.0):
    """
    Dựng 1 shot video từ ảnh nền hoặc clip video AI với chuyển động điện ảnh mượt mà.
    Hỗ trợ cả file video (.mp4, .webm, .mov) lẫn file ảnh (.jpg, .png, .webp).
    Hỗ trợ micro fade-in (đầu phân cảnh) và micro fade-out (cuối phân cảnh), giữ nguyên hard-cut liền mạch cho các shot nối tiếp nội bộ.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    total_frames = max(1, int(duration_s * fps))

    fade_filters = []
    if fade_in_s > 0.01 and duration_s > fade_in_s * 2:
        fade_filters.append(f"fade=t=in:st=0:d={fade_in_s:.3f}")
    if fade_out_s > 0.01 and duration_s > fade_out_s * 2:
        st_out = max(0.0, duration_s - fade_out_s)
        fade_filters.append(f"fade=t=out:st={st_out:.3f}:d={fade_out_s:.3f}")
    fade_suffix = ("," + ",".join(fade_filters)) if fade_filters else ""

    # Nếu đầu vào là một video clip AI (từ Muse hoặc model video khác)
    if bg_img.lower().endswith(('.mp4', '.webm', '.mov', '.mkv')):
        if duration_s > 9.95:
            # Nếu cần kéo dài nhẹ do cộng thêm khoảng nghỉ cuối cảnh: làm chậm mượt mà (slow-mo nhẹ), tuyệt đối không lặp frame
            pts_factor = round(duration_s / 9.85, 4)
            vf = (
                f"setpts={pts_factor}*PTS,scale=1920:1080:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop=1920:1080,fps={fps},tpad=stop_mode=clone:stop_duration=1.5{fade_suffix},format=yuv420p"
            )
            cmd = [
                "ffmpeg", "-y",
                "-i", bg_img,
                "-vf", vf,
                "-an",
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-t", f"{duration_s:.3f}",
                "-pix_fmt", "yuv420p",
                output_path
            ]
        else:
            vf = (
                f"scale=1920:1080:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop=1920:1080,fps={fps}{fade_suffix},format=yuv420p"
            )
            cmd = [
                "ffmpeg", "-y",
                "-i", bg_img,
                "-vf", vf,
                "-an",  # Tách bỏ hoàn toàn âm thanh gốc của video gen ra để không bị đứt đoạn nhạc
                "-c:v", "libx264",
                "-preset", "veryfast",
                "-t", f"{duration_s:.3f}",
                "-pix_fmt", "yuv420p",
                output_path
            ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return output_path

    # Nếu đầu vào là ảnh tĩnh -> Áp dụng chuyển động Ken Burns
    if motion_type == "static":
        zoom_filter = f"scale=1920:1080,fps={fps}"
    elif motion_type == "zoom_in":
        zoom_filter = f"scale=3840:2160,zoompan=z='min(zoom+0.0006,1.14)':d={total_frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps={fps}"
    elif motion_type == "zoom_out":
        zoom_filter = f"scale=3840:2160,zoompan=z='max(1.14-0.0005*on,1.01)':d={total_frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps={fps}"
    elif motion_type == "pan_right":
        zoom_filter = f"scale=3840:2160,zoompan=z='1.10':d={total_frames}:x='(iw-iw/zoom)*(on/{total_frames})':y='ih/2-(ih/zoom/2)':s=1920x1080:fps={fps}"
    elif motion_type == "pan_left":
        zoom_filter = f"scale=3840:2160,zoompan=z='1.10':d={total_frames}:x='(iw-iw/zoom)*(1-on/{total_frames})':y='ih/2-(ih/zoom/2)':s=1920x1080:fps={fps}"
    elif motion_type == "tilt_down":
        zoom_filter = f"scale=3840:2160,zoompan=z='1.12':d={total_frames}:x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*(on/{total_frames})':s=1920x1080:fps={fps}"
    elif motion_type == "tilt_up":
        zoom_filter = f"scale=3840:2160,zoompan=z='1.12':d={total_frames}:x='iw/2-(iw/zoom/2)':y='(ih-ih/zoom)*(1-on/{total_frames})':s=1920x1080:fps={fps}"
    else:
        zoom_filter = f"scale=3840:2160,zoompan=z='min(zoom+0.0005,1.12)':d={total_frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s=1920x1080:fps={fps}"

    filter_complex = f"[0:v]{zoom_filter}{fade_suffix},format=yuv420p[vout]"

    cmd = [
        "ffmpeg", "-y",
        "-loop", "1", "-i", bg_img,
        "-filter_complex", filter_complex,
        "-map", "[vout]",
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-t", f"{duration_s:.3f}",
        "-pix_fmt", "yuv420p",
        output_path
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return output_path

def render_scene_from_shots(shot_list, audio_path, output_scene_mp4, scene_pause_s=1.25, scene_boundary_fade_s=0.20):
    """
    shot_list: list các tuple (bg_img, motion_type, duration_s)
    Dựng từng shot và nối lại cùng track audio (kèm khoảng nghỉ tự nhiên scene_pause_s ở cuối cảnh
    và Micro-Fade 0.20s ở ranh giới mở/kết phân cảnh) thành 1 scene video hoàn chỉnh.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_scene_mp4)), exist_ok=True)
    temp_dir = os.path.join(os.path.dirname(output_scene_mp4), "temp_shots")
    os.makedirs(temp_dir, exist_ok=True)

    base_name = os.path.splitext(os.path.basename(output_scene_mp4))[0]
    shot_video_paths = []
    num_shots = len(shot_list)

    for idx, (bg_img, motion, s_dur) in enumerate(shot_list):
        shot_mp4 = os.path.join(temp_dir, f"{base_name}_shot_{idx}.mp4")
        f_in = scene_boundary_fade_s if idx == 0 else 0.0
        f_out = scene_boundary_fade_s if idx == num_shots - 1 else 0.0
        render_single_shot(bg_img, motion, s_dur, shot_mp4, fade_in_s=f_in, fade_out_s=f_out)
        shot_video_paths.append(shot_mp4)

    # Nối các shot lại thành track video của scene
    concat_txt = os.path.join(temp_dir, f"{base_name}_concat.txt")
    with open(concat_txt, "w", encoding="utf-8") as f:
        for p in shot_video_paths:
            posix_path = os.path.abspath(p).replace('\\', '/')
            f.write(f"file '{posix_path}'\n")

    # Mux với file audio thuyết minh + khoảng nghỉ tự nhiên (apad) cuối mỗi phân cảnh
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", concat_txt,
        "-i", audio_path,
        "-c:v", "copy",
        "-af", f"apad=pad_dur={scene_pause_s:.3f}",
        "-c:a", "aac",
        "-b:a", "192k",
        "-shortest",
        output_scene_mp4
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return output_scene_mp4

def concatenate_all_scenes(scene_mp4_list, output_unmixed_mp4):
    """
    Ghép nối danh sách tất cả các scene MP4 thành 1 video liền mạch.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_unmixed_mp4)), exist_ok=True)
    temp_dir = os.path.dirname(output_unmixed_mp4)
    concat_txt = os.path.join(temp_dir, "master_concat_list.txt")

    with open(concat_txt, "w", encoding="utf-8") as f:
        for p in scene_mp4_list:
            posix_path = os.path.abspath(p).replace('\\', '/')
            f.write(f"file '{posix_path}'\n")

    cmd = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", concat_txt,
        "-c", "copy",
        output_unmixed_mp4
    ]
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return output_unmixed_mp4
