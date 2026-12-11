# -*- coding: utf-8 -*-
"""
universal_studio/config.py
Cấu hình và tiêu chuẩn kỹ thuật thống nhất cho toàn bộ hệ thống Studio Video AI.
Áp dụng cho mọi chủ đề tài liệu: Khoa học, Vũ trụ, Lịch sử, Tâm lý, Đại dương, Công nghệ...
"""

import os

# Đường dẫn gốc
BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UNIVERSAL_DIR = os.path.dirname(os.path.abspath(__file__))

# 1. Tiêu chuẩn Video
VIDEO_CONFIG = {
    "width": 1920,
    "height": 1080,
    "fps": 30,
    "codec": "libx264",
    "preset": "veryfast",
    "pixel_format": "yuv420p",
    "crf": 18,
    "bitrate_video": "6000k",
    "min_duration_s": 180,   # Tối thiểu 3 phút (180s) cho chủ đề ngắn nhanh linh hoạt
    "max_duration_s": 900,   # Tối đa 15 phút (900s) cho chủ đề vĩ mô chuyên sâu
}

# 1.1. Ma trận Quy mô Kịch bản & Phân cảnh theo Thời lượng (Dynamic Duration Matrix)
DURATION_TIERS = {
    "short": {
        "label": "3 - 5 phút (Quick Deep-Dive)",
        "duration_min": 3,
        "duration_max": 5,
        "target_scenes": (12, 16),
        "target_chars": (4500, 7000),
        "target_shots": (24, 32)
    },
    "medium": {
        "label": "6 - 9 phút (Documentary Standard)",
        "duration_min": 6,
        "duration_max": 9,
        "target_scenes": (18, 24),
        "target_chars": (8000, 12000),
        "target_shots": (36, 48)
    },
    "long": {
        "label": "10 - 12 phút (Full Cinematic Film)",
        "duration_min": 10,
        "duration_max": 12,
        "target_scenes": (26, 32),
        "target_chars": (13000, 16000),
        "target_shots": (52, 64)
    },
    "extended": {
        "label": "12 - 15 phút (Grand Documentary)",
        "duration_min": 12,
        "duration_max": 15,
        "target_scenes": (32, 38),
        "target_chars": (16000, 20000),
        "target_shots": (64, 76)
    }
}

def get_target_metrics(target_minutes=12):
    """
    Tính toán số lượng phân cảnh, ký tự thuyết minh và video clips cần sinh
    dựa trên thời lượng mục tiêu (phút).
    """
    target_minutes = float(target_minutes)
    if target_minutes <= 5:
        tier = DURATION_TIERS["short"]
    elif target_minutes <= 9:
        tier = DURATION_TIERS["medium"]
    elif target_minutes <= 12:
        tier = DURATION_TIERS["long"]
    else:
        tier = DURATION_TIERS["extended"]
    
    # Tính số scene ước tính: trung bình mỗi scene dài ~23 giây (0.383 phút)
    approx_scenes = int(round((target_minutes * 60) / 23.0))
    scenes = max(tier["target_scenes"][0], min(approx_scenes, tier["target_scenes"][1]))
    chars = int(scenes * 480) # ~480 ký tự mỗi phân cảnh (tương đương ~22-24s đọc)
    shots = scenes * 2        # Ước tính trung bình 2-3 video/scene
    
    return {
        "tier_label": tier["label"],
        "target_minutes": target_minutes,
        "target_seconds": int(target_minutes * 60),
        "scenes_count": scenes,
        "chars_count": chars,
        "shots_count": shots
    }

def calculate_required_shots(duration_s: float) -> int:
    """
    Tính số lượng video clip AI Muse (10s/clip) cần thiết để phủ kín thời lượng audio:
    - <= 10.0s: 1 clip (shot_0)
    - 10.1s - 20.0s: 2 clips (shot_0, shot_1)
    - 20.1s - 30.0s: 3 clips (shot_0, shot_1, shot_2)
    - 30.1s - 40.0s: 4 clips (shot_0, shot_1, shot_2, shot_3)
    ...
    Đảm bảo 100% không lặp lại khung hình.
    """
    import math
    return max(1, math.ceil(round(float(duration_s), 2) / 10.0))

# 2. Tiêu chuẩn Khung hình sạch (Clean Cinematic Video)
FRAME_RULES = {
    "clean_video": True,           # 100% khung hình sạch, KHÔNG có HUD bar, KHÔNG hardcode phụ đề che hình
    "show_hud": False,             # Bỏ hoàn toàn thanh trạng thái HUD trên cùng
    "hardcode_subtitles": False,   # Tắt hardcode phụ đề vào pixel video
    "export_srt": True             # Bắt buộc xuất kèm file .SRT riêng chuẩn YouTube Closed Captions
}

# 3. Tiêu chuẩn 100% Video Chuyển động Điện ảnh (Pure Motion Cinema - Zero Static Diagrams)
PACING_RULES = {
    "pure_video_mode": True,               # 100% các phân cảnh bắt buộc là Video Clip chuyển động thực MP4
    "allow_static_diagrams": False,        # TUYỆT ĐỐI CẤM chèn bất kỳ ảnh giải thích / sơ đồ 2K tĩnh nào
    "min_shot_duration_s": 2.0,            # Độ dài tối thiểu của shot
    "max_shot_duration_s": 10.0,           # Độ dài tối đa 1 shot video từ Muse (10s)
    "scientific_visualization": "3d_cgi_video" # Khi giải thích khoa học: sinh video CGI 3D chuyển động, KHÔNG dùng ảnh sơ đồ 2K
}

# 4. Tiêu chuẩn Giọng đọc Thuyết minh (TTS)
TTS_CONFIG = {
    "engine": "vieneu",
    "voice_name": "Thiện Minh",
    "voice_gender": "Nam",
    "voice_region": "Bắc",
    "voice_style": "Phong cách kể chuyện truyền cảm hứng",
    "device": "cuda",
    "hf_offline": True,
    "venv_python": os.path.join(BASE_DIR, "tts", "VieNeu-TTS", ".venv", "Scripts", "python.exe")
}

# 5. Tiêu chuẩn Xử lý Âm thanh & Nhạc nền Chuẩn YouTube Broadcast (Audio Mastering)
AUDIO_CONFIG = {
    "sample_rate": 48000,        # Chuẩn phát sóng YouTube (48 kHz)
    "channels": 2,               # Stereo 2.0 (Giọng đọc cân bằng 2 tai + Nhạc nền không gian Stereo)
    "codec": "aac",              # AAC-LC chuẩn YouTube
    "bitrate": "256k",           # 256 kbps High-Quality Audio
    "target_lufs": -14.0,        # Độ lớn âm thanh tích hợp chuẩn YouTube (-14 LUFS)
    "true_peak_dbtp": -1.0,      # Đỉnh âm lượng tối đa (-1.0 dBTP chống rè/vỡ tiếng)
    "loudness_range_lra": 11.0,  # Dải động giọng đọc phim tài liệu (11 LU)
    "highpass_hz": 65,
    "lowpass_hz": 12500,
    "eq_bass_boost_hz": 220,
    "eq_bass_boost_db": 2.5,
    "eq_harsh_cut_hz": 3400,
    "eq_harsh_cut_db": -1.5,
    "compressor_threshold_db": -18,
    "compressor_ratio": 2.8,
    "bgm_volume": 0.30,          # Âm lượng nhạc nền nâng lên rõ nét, đạt chuẩn cân bằng điện ảnh (~ -16dB)
    "bgm_fade_in_s": 3.0,
    "bgm_fade_out_s": 4.0,
    "scene_pause_s": 1.25        # Khoảng nghỉ tự nhiên 1.25s giữa các phân cảnh trước khi đọc tiếp
}
