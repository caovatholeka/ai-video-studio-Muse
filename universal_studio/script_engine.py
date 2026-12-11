# -*- coding: utf-8 -*-
"""
universal_studio/script_engine.py
Engine quản lý kịch bản, tự động phân tích câu và điều phối Shots giữ chân người xem:
- Tự động tách câu tiếng Việt (Vietnamese Sentence Splitter).
- Hỗ trợ chế độ "1 câu 1 ảnh" (High Retention Density) cho các cảnh tự sự / triết lý.
- Giữ nguyên 1 ảnh tĩnh duy nhất (Single-Shot Static) cho các cảnh thí nghiệm, chứng minh, giải thích code.
"""

import re
import json

def split_vietnamese_sentences(text):
    """
    Tách đoạn văn tiếng Việt thành các câu hoàn chỉnh,
    xử lý các dấu chấm câu (. ! ?), ngoặc kép và dấu ba chấm (...).
    """
    if not text:
        return []
    
    # Chuẩn hóa khoảng trắng
    clean_text = re.sub(r'\s+', ' ', text).strip()
    
    # Regex tách theo các dấu ngắt câu phổ biến
    raw_sentences = re.split(r'(?<=[.!?…])\s+', clean_text)
    sentences = []
    
    for s in raw_sentences:
        s = s.strip()
        if len(s) > 10:  # Bỏ qua các mẩu vụn quá ngắn
            sentences.append(s)
            
    return sentences

def prepare_shots_for_scene(scene_data, high_retention_mode=True):
    """
    Chuẩn bị danh sách Shots cho 1 phân cảnh:
    - 100% video clips chuyển động thực tế (.mp4), TUYỆT ĐỐI KHÔNG dùng ảnh sơ đồ 2K tĩnh.
    - Áp dụng chuẩn N-Shot Dynamic Continuity (mỗi 10s là 1 shot video).
    """
    scene_id = scene_data.get("id", "scene_00")
    narration_text = scene_data.get("text", "") or scene_data.get("narration", "")
    existing_shots = scene_data.get("shots", [])

    # Nếu đã có định nghĩa shots đầy đủ (đều là file .mp4)
    if existing_shots:
        return existing_shots

    # Tính toán số lượng shots theo độ dài câu thuyết minh (~20 ký tự/giây)
    approx_dur = max(8.0, len(narration_text) / 19.0)
    import math
    req_shots = max(1, math.ceil(approx_dur / 10.0))

    generated_shots = []
    for idx in range(req_shots):
        generated_shots.append({
            "shot_idx": idx,
            "img": f"{scene_id}_shot_{idx}.mp4",
            "motion": "static",
            "prompt": f"Cinematic 8k documentary visual: {scene_data.get('title', '')}, shot {idx}",
            "sentence": narration_text
        })

    return generated_shots
    motions = ["zoom_in", "pan_right", "zoom_out", "pan_left", "tilt_down", "tilt_up"]
    generated_shots = []

    for idx, sentence in enumerate(sentences):
        motion = motions[idx % len(motions)]
        img_name = f"{scene_id}_shot_{idx}.mp4"
        
        # Nếu có video/ảnh cũ tương ứng thì tái sử dụng tên
        if idx < len(existing_shots):
            img_name = existing_shots[idx].get("img", img_name)

        generated_shots.append({
            "shot_idx": idx,
            "img": img_name,
            "motion": motion,
            "sentence": sentence,
            "prompt_hint": sentence
        })

    # Đảm bảo tối thiểu 1 shot nếu không tách được câu
    if not generated_shots:
        generated_shots.append({
            "shot_idx": 0,
            "img": f"{scene_id}_shot_0.mp4",
            "motion": "zoom_in",
            "sentence": narration_text,
            "prompt_hint": narration_text
        })

    return generated_shots
