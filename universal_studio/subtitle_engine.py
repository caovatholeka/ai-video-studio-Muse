# -*- coding: utf-8 -*-
"""
universal_studio/subtitle_engine.py
Engine sinh file phụ đề rời (.SRT) chuẩn YouTube Closed Captions:
- Tự động đo thời lượng audio thực tế của từng phân cảnh.
- Chia nhỏ văn bản thành các sub-chunks (khoảng 3-6 giây / đoạn).
- Khớp mốc thời gian (timestamps) chính xác từng mili-giây (00:00:00,000 --> 00:00:00,000).
- Xuất file UTF-8 không lỗi font, sẵn sàng tải trực tiếp lên YouTube / Facebook / TikTok.
"""

import os
import re
import numpy as np
import soundfile as sf
try:
    from .script_engine import split_vietnamese_sentences
except (ImportError, ValueError):
    from script_engine import split_vietnamese_sentences

def format_timestamp(seconds):
    """Đổi số giây float sang định dạng chuẩn SRT: HH:MM:SS,mmm"""
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = int(seconds % 60)
    millis = int(round((seconds - int(seconds)) * 1000))
    if millis >= 1000:
        millis = 999
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"

def split_sentence_into_subchunks(sentence, max_chars=75):
    """
    Chia nhỏ một câu dài thành các cụm từ vừa mắt khi hiển thị trên màn hình,
    ưu tiên ngắt tại dấu phẩy, chấm phẩy hoặc từ nối tự nhiên.
    """
    words = sentence.split()
    chunks = []
    current_chunk = []
    current_len = 0

    for w in words:
        if current_len + len(w) + 1 > max_chars and current_chunk:
            chunks.append(" ".join(current_chunk))
            current_chunk = [w]
            current_len = len(w)
        else:
            current_chunk.append(w)
            current_len += len(w) + 1
            # Nếu cụm đã đủ dài (>= 55% max_chars) và kết thúc bằng dấu ngắt câu thì tách luôn để khớp nhịp thở TTS
            if current_len >= int(max_chars * 0.58) and w.endswith((",", ";", ":", "—", "…")):
                chunks.append(" ".join(current_chunk))
                current_chunk = []
                current_len = 0

    if current_chunk:
        chunks.append(" ".join(current_chunk))

    return chunks


def _estimate_chunk_acoustic_weight(chunk: str) -> float:
    """
    Tính trọng số thời lượng âm học cho từng cụm phụ đề dựa trên số âm tiết (từ tiếng Việt)
    cộng với độ trễ nhịp nghỉ tự nhiên của dấu câu trong VieNeu-TTS.
    """
    words = chunk.split()
    # Mỗi âm tiết tiếng Việt chiếm trung bình ~1.0 đơn vị; từ dài hơn cộng thêm nhẹ
    word_weight = sum(1.0 + max(0, len(w.strip(".,;:?!…\"'()")) - 4) * 0.12 for w in words)
    pause_weight = 0.0
    for ch in chunk:
        if ch in (",", ";", ":"):
            pause_weight += 0.65
        elif ch in (".", "?", "!"):
            pause_weight += 1.15
    if "..." in chunk or "…" in chunk:
        pause_weight += 1.10
    return max(1.0, word_weight + pause_weight)


def align_chunks_to_waveform(audio_file: str, chunks: list, scene_dur: float = None) -> list:
    """
    Đồng bộ danh sách cụm phụ đề (chunks) với biên độ sóng âm thực tế (Waveform VAD & Valley Snapping):
    1. Phát hiện điểm bắt đầu nói thực tế (speech_onset) và kết thúc nói (speech_offset).
    2. Tìm các thung lũng năng lượng thấp (khoảng nghỉ lấy hơi giữa các vế câu).
    3. Phân bổ thời lượng theo trọng số âm tiết + dấu câu và hút (snap) ranh giới phụ đề vào đúng nhịp nghỉ giọng đọc.
    Trả về: list các tuple (rel_start_s, rel_end_s, chunk_text) tính từ đầu scene.
    """
    if not chunks:
        return []

    try:
        data, sr = sf.read(audio_file, always_2d=True)
        mono = np.mean(np.abs(data), axis=1)
        total_dur = len(mono) / float(sr)
    except Exception:
        total_dur = scene_dur if scene_dur is not None else 5.0
        mono = None
        sr = 24000

    if scene_dur is not None:
        total_dur = scene_dur

    if len(chunks) == 1:
        return [(0.0, round(total_dur, 3), chunks[0])]

    speech_start = 0.0
    speech_end = total_dur
    valleys = []

    if mono is not None and len(mono) > int(sr * 0.2):
        win_sec = 0.020  # Cửa sổ 20ms
        win_len = max(1, int(sr * win_sec))
        n_frames = len(mono) // win_len
        if n_frames > 5:
            rms = np.sqrt(np.mean(mono[:n_frames * win_len].reshape(n_frames, win_len) ** 2, axis=1))
            peak_rms = float(np.percentile(rms, 95)) if len(rms) > 0 else 0.01
            active_thresh = max(1e-4, peak_rms * 0.08)

            active_idx = np.where(rms > active_thresh)[0]
            if len(active_idx) > 0:
                speech_start = max(0.0, round(float(active_idx[0]) * win_sec - 0.03, 3))
                speech_end = min(total_dur, round(float(active_idx[-1] + 1) * win_sec + 0.06, 3))
                if speech_end - speech_start < total_dur * 0.5:
                    speech_start, speech_end = 0.0, total_dur

            # Tìm các khoảng nghỉ lấy hơi (valleys) kéo dài >= 60ms
            valley_thresh = max(1e-4, peak_rms * 0.16)
            is_low = rms < valley_thresh
            run_start = None
            for i, low in enumerate(is_low):
                if low and run_start is None:
                    run_start = i
                elif not low and run_start is not None:
                    if (i - run_start) >= 3:  # >= 60ms
                        mid_idx = (run_start + i - 1) / 2.0
                        v_time = round(mid_idx * win_sec, 3)
                        if speech_start + 0.25 < v_time < speech_end - 0.25:
                            valleys.append((v_time, (i - run_start) * win_sec))
                    run_start = None

    active_span = max(0.2, speech_end - speech_start)
    weights = [_estimate_chunk_acoustic_weight(c) for c in chunks]
    total_w = sum(weights) or 1.0

    # Tính các mốc cắt lý thuyết theo trọng số âm học
    cum_w = 0.0
    boundaries = [speech_start]
    for idx in range(len(chunks) - 1):
        cum_w += weights[idx]
        expected_t = speech_start + active_span * (cum_w / total_w)

        # Tìm valley gần nhất trong bán kính ±0.42s để snap vào đúng nhịp nghỉ của giọng đọc
        best_t = expected_t
        if valleys:
            candidates = [
                (v_t, v_dur) for (v_t, v_dur) in valleys
                if abs(v_t - expected_t) <= 0.42 and v_t > boundaries[-1] + 0.35
            ]
            if candidates:
                # Ưu tiên khoảng nghỉ dài và gần mốc dự kiến nhất
                candidates.sort(key=lambda x: abs(x[0] - expected_t) - min(0.18, x[1] * 0.3))
                best_t = candidates[0][0]

        best_t = max(boundaries[-1] + 0.25, min(speech_end - 0.25 * (len(chunks) - 1 - idx), best_t))
        boundaries.append(round(best_t, 3))

    boundaries.append(round(total_dur, 3))
    # Mở rộng mốc đầu về 0.0 để phụ đề đầu cảnh hiện ngay khi vào cảnh
    boundaries[0] = 0.0

    aligned = []
    for idx, ch in enumerate(chunks):
        st = boundaries[idx]
        et = max(st + 0.20, boundaries[idx + 1])
        aligned.append((round(st, 3), round(et, 3), ch))
    return aligned

def generate_srt(scenes, audio_dir, output_srt_path, scene_pause_s=1.25):
    """
    Tạo file .SRT hoàn chỉnh cho toàn bộ video (đồng bộ chính xác với khoảng nghỉ scene_pause_s giữa các cảnh).
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_srt_path)), exist_ok=True)
    srt_entries = []
    entry_counter = 1
    current_timeline_s = 0.0

    for sc in scenes:
        scene_id = sc["id"]
        narration = sc.get("narration", "") or sc.get("text", "")
        audio_file = os.path.join(audio_dir, f"{scene_id}.mp3")

        if not os.path.exists(audio_file):
            print(f"⚠️ Cảnh báo: Không tìm thấy {audio_file}, bỏ qua phân cảnh {scene_id} trong SRT.")
            continue

        info = sf.info(audio_file)
        scene_dur = info.frames / float(info.samplerate)

        # Tách câu và chia nhỏ thành các chunks
        sentences = split_vietnamese_sentences(narration)
        all_chunks = []
        for s in sentences:
            sub = split_sentence_into_subchunks(s, max_chars=72)
            all_chunks.extend(sub)

        if not all_chunks:
            all_chunks = [narration]

        # Đồng bộ từng cụm phụ đề với biên độ sóng âm & nhịp nghỉ thực tế trong file audio
        aligned_chunks = align_chunks_to_waveform(audio_file, all_chunks, scene_dur=scene_dur)

        # Ghi các mục phụ đề (hiển thị khớp từng nhịp thở giọng đọc, tắt trong khoảng nghỉ cuối cảnh)
        for rel_st, rel_et, chunk in aligned_chunks:
            start_t = current_timeline_s + rel_st
            end_t = min(current_timeline_s + scene_dur, current_timeline_s + rel_et)

            srt_entries.append(
                f"{entry_counter}\n"
                f"{format_timestamp(start_t)} --> {format_timestamp(end_t)}\n"
                f"{chunk}\n"
            )
            entry_counter += 1

        # Cộng thêm khoảng nghỉ scene_pause_s giữa các phân cảnh để khớp tuyệt đối với video master
        current_timeline_s += scene_dur + scene_pause_s

    with open(output_srt_path, "w", encoding="utf-8") as f:
        f.write("\n".join(srt_entries) + "\n")

    print(f"✅ Đã tạo file phụ đề SRT thành công: {output_srt_path} ({len(srt_entries)} phụ đề, tổng: {current_timeline_s:.2f}s)")
    return output_srt_path
