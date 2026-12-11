# -*- coding: utf-8 -*-
"""
universal_studio/youtube_audio_master.py
Chuẩn hóa âm thanh Master theo tiêu chuẩn khắt khe nhất của YouTube:
- Chuẩn âm lượng tích hợp: -14 LUFS (Integrated Loudness)
- True Peak tối đa: -1.5 dBTP (tránh méo tiếng khi YouTube nén lại sang Opus/AAC)
- Loudness Range (LRA): <= 11 LU (giọng thuyết minh luôn rõ ràng, không bị chìm)
- Định dạng âm thanh: Stereo 2.0, 48,000 Hz, 256 kbps AAC-LC
- Giữ nguyên 100% chất lượng hình ảnh (copy video stream, không re-encode hình)
"""

import os
import sys
import subprocess
import json
import re

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

def measure_audio(video_path):
    cmd = [
        "ffmpeg", "-nostats", "-i", video_path,
        "-filter_complex", "ebur128=peak=true",
        "-f", "null", "-"
    ]
    p = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL)
    out = p.stderr.decode("utf-8", errors="ignore")
    m_i = re.findall(r"I:\s+([-\d\.]+)\s+LUFS", out)
    m_p = re.findall(r"Peak:\s+([-\d\.]+)\s+dBFS", out)
    return float(m_i[-1]) if m_i else None, float(m_p[-1]) if m_p else None

def normalize_video_to_youtube_standard(video_path):
    if not os.path.exists(video_path):
        return None
    
    cur_i, cur_p = measure_audio(video_path)
    print(f"📊 [Trước chuẩn hóa] {os.path.basename(video_path)}: {cur_i:.1f} LUFS | Peak: {cur_p:.1f} dBFS")

    # Nếu đã đạt chuẩn YouTube (-14.0 +- 0.8 LUFS), không cần xử lý lại
    if cur_i is not None and -14.8 <= cur_i <= -13.5 and cur_p is not None and cur_p <= -1.0:
        print(f"   ✓ Đã đạt chuẩn YouTube (-14 LUFS), bỏ qua.")
        return video_path

    temp_out = video_path + ".yt_master.mp4"
    cmd = [
        "ffmpeg", "-y",
        "-i", video_path,
        "-af", "aformat=channel_layouts=stereo,loudnorm=I=-14:TP=-1.5:LRA=11",
        "-c:v", "copy",
        "-c:a", "aac",
        "-b:a", "256k",
        "-ar", "48000",
        temp_out
    ]
    res = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if res.returncode == 0 and os.path.exists(temp_out) and os.path.getsize(temp_out) > 10000:
        os.replace(temp_out, video_path)
        new_i, new_p = measure_audio(video_path)
        print(f"   ✅ [Đã chuẩn hóa -14 LUFS] {os.path.basename(video_path)}: {new_i:.1f} LUFS | Peak: {new_p:.1f} dBFS")
        return video_path
    else:
        if os.path.exists(temp_out):
            try: os.remove(temp_out)
            except: pass
        print(f"   ⚠️ Lỗi khi chuẩn hóa âm thanh {video_path}")
        return None

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--file", help="File video MP4 cần chuẩn hóa")
    parser.add_argument("--project", help="Thư mục dự án cần chuẩn hóa cả Master và Short")
    args = parser.parse_args()

    if args.file:
        normalize_video_to_youtube_standard(args.file)
    elif args.project:
        out_dir = os.path.join(args.project, "output")
        if os.path.exists(out_dir):
            for f in os.listdir(out_dir):
                if f.endswith(".mp4") and ("documentary" in f or "short" in f):
                    normalize_video_to_youtube_standard(os.path.join(out_dir, f))
