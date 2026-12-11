# -*- coding: utf-8 -*-
"""
universal_studio/tts_generator.py
Sinh âm thanh thuyết minh chuẩn Studio bằng VieNeu-TTS (CUDA GPU) cho mọi dự án:
- Giọng đọc: 'Thiện Minh' (Nam · Bắc · Kể chuyện tài liệu).
- Master âm thanh qua bộ lọc phát thanh chuyên nghiệp ffmpeg.
- Đo thời lượng chính xác từng scene và lưu vào audio/audio_metadata.json.
"""

import os
import sys
import json
import time
import subprocess
import argparse
import numpy as np
import soundfile as sf

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

def synthesize_with_intact_onset(tts, text: str, voice_name: str, sr: int = 48000) -> np.ndarray:
    """
    Tổng hợp giọng đọc bằng kỹ thuật Carrier-Gap Prefix ('Vâng, ...') để chống
    lỗi nuốt/mất chữ cái đầu của VieNeu-TTS v3 Turbo tại frame 0, sau đó cắt bỏ
    sạch từ đệm ngay tại khoảng lặng trước phụ âm đầu tiên.
    """
    clean_text = text.strip()
    if not clean_text:
        return np.zeros(0, dtype=np.float32)

    win = int(0.01 * sr)  # 10ms envelope bins
    for _ in range(3):
        wav = np.asarray(tts.infer(f"Vâng, {clean_text}", voice=voice_name), dtype=np.float32)
        n_bins = len(wav) // win
        if n_bins < 80:
            continue

        env = np.array([float(np.max(np.abs(wav[i * win:(i + 1) * win]))) for i in range(min(n_bins, 110))])
        voiced = np.where(env[:50] > 0.03)[0]
        if len(voiced) == 0:
            continue

        start_search = min(int(voiced[0]) + 8, 60)
        best_gap = None
        cur_start = None
        for i in range(start_search, min(len(env), 95)):
            if env[i] < 0.015:
                if cur_start is None:
                    cur_start = i
            else:
                if cur_start is not None:
                    gap_len = i - cur_start
                    has_main_speech = float(np.max(env[i:min(len(env), i + 15)])) > 0.04
                    if gap_len >= 3 and has_main_speech:
                        if best_gap is None or gap_len > (best_gap[1] - best_gap[0]):
                            best_gap = (cur_start, i)
                    cur_start = None

        if best_gap is not None:
            speech_bin = best_gap[1]
            cut_bin = max(best_gap[0], speech_bin - 5)  # giữ 50ms im lặng an toàn trước phụ âm đầu
            trimmed = wav[cut_bin * win:].copy()
            fade = min(int(0.01 * sr), len(trimmed))
            if fade > 0:
                trimmed[:fade] *= np.linspace(0.0, 1.0, fade, dtype=np.float32)
            return trimmed

    # Fallback an toàn nếu không tìm thấy khe lặng chuẩn
    return np.asarray(tts.infer(clean_text, voice=voice_name), dtype=np.float32)


def generate_tts_for_project(proj_slug_or_path: str, voice_name: str = "Thiện Minh", backbone: str = None):
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    if os.path.isabs(proj_slug_or_path):
        proj_dir = proj_slug_or_path
    elif proj_slug_or_path.startswith("projects"):
        proj_dir = os.path.join(base_dir, proj_slug_or_path)
    else:
        proj_dir = os.path.join(base_dir, "projects", proj_slug_or_path)

    script_path = os.path.join(proj_dir, "script.json")
    audio_dir = os.path.join(proj_dir, "audio")
    os.makedirs(audio_dir, exist_ok=True)

    if not os.path.exists(script_path):
        raise FileNotFoundError(f"Không tìm thấy kịch bản tại: {script_path}")

    with open(script_path, "r", encoding="utf-8") as f:
        scenes = json.load(f)

    print("=" * 75)
    print("🎙️ KHỞI ĐỘNG BỘ NẠP GIỌNG ĐỌC VIENEU-TTS TRÊN GPU CUDA")
    print(f"📁 Dự án: {proj_dir}")
    print(f"🗣️ Giọng đọc: '{voice_name}'")
    if backbone:
        print(f"🧬 Model LoRA riêng: {backbone}")
    print(f"📋 Tổng số phân cảnh cần thu âm: {len(scenes)}")
    print("=" * 75)

    from vieneu import Vieneu
    t0 = time.time()
    tts = Vieneu(mode="v3turbo", backbone_repo=backbone) if backbone else Vieneu()
    print(f"✓ VieNeu-TTS đã nạp xong lên GPU trong {time.time()-t0:.2f}s!")

    results = {}
    total_audio_duration = 0.0

    for idx, sc in enumerate(scenes):
        scene_id = sc["id"]
        text = sc.get("narration", "") or sc.get("text", "")
        raw_wav = os.path.join(audio_dir, f"{scene_id}_raw.wav")
        final_mp3 = os.path.join(audio_dir, f"{scene_id}.mp3")

        # Kiểm tra nếu file audio đã tồn tại hợp lệ
        if os.path.exists(final_mp3) and os.path.getsize(final_mp3) > 10000:
            info = sf.info(final_mp3)
            duration = round(info.frames / float(info.samplerate), 3)
            results[scene_id] = {"duration": duration, "gen_time": 0.0}
            total_audio_duration += duration
            print(f"[{idx+1}/{len(scenes)}] ✓ Đã có sẵn: {scene_id}.mp3 ({duration:.2f}s)")
            continue

        print(f"[{idx+1}/{len(scenes)}] 🎙️ Đang thu âm {scene_id} ({len(text)} ký tự)...", end="", flush=True)
        t_start = time.time()
        audio = synthesize_with_intact_onset(tts, text, voice_name)
        tts.save(audio, raw_wav)
        gen_time = time.time() - t_start
        print(f" ({gen_time:.2f}s)")

        # Master âm thanh chuẩn phát thanh tài liệu bằng ffmpeg (bảo toàn 100% phụ âm đầu)
        audio_filter = (
            "adelay=40:all=1,"
            "silenceremove=stop_periods=-1:stop_threshold=-55dB:stop_silence=0.20,"
            "highpass=f=65,lowpass=f=12500,"
            "equalizer=f=220:width_type=q:w=1.2:g=2.5,"
            "equalizer=f=3400:width_type=q:w=1.5:g=-1.5,"
            "acompressor=threshold=-18dB:ratio=2.8:attack=10:release=65:makeup=2.0"
        )
        cmd = [
            "ffmpeg", "-y",
            "-i", raw_wav,
            "-af", audio_filter,
            "-c:a", "libmp3lame",
            "-b:a", "192k",
            final_mp3
        ]
        subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        if os.path.exists(raw_wav):
            try:
                os.remove(raw_wav)
            except Exception:
                pass

        info = sf.info(final_mp3)
        duration = round(info.frames / float(info.samplerate), 3)
        results[scene_id] = {
            "duration": duration,
            "gen_time": round(gen_time, 2)
        }
        total_audio_duration += duration
        print(f"    -> Đã tạo {scene_id}.mp3: {duration:.2f}s (Lũy kế: {total_audio_duration/60.0:.2f} phút)")

    meta_path = os.path.join(audio_dir, "audio_metadata.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump({
            "voice": voice_name,
            "total_duration_s": round(total_audio_duration, 2),
            "total_duration_m": round(total_audio_duration / 60.0, 2),
            "scenes": results
        }, f, ensure_ascii=False, indent=2)

    print("=" * 75)
    print(f"🎉 THU ÂM THÀNH CÔNG TOÀN BỘ DỰ ÁN!")
    print(f"⏱️ Tổng thời lượng: {total_audio_duration:.2f}s (~{total_audio_duration/60.0:.2f} phút)")
    print(f"📁 Metadata lưu tại: {meta_path}")
    print("=" * 75)
    return total_audio_duration

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Universal Studio TTS Generator")
    parser.add_argument("--project", required=True, help="Project slug or directory")
    parser.add_argument("--voice", default="Thiện Minh", help="Voice name")
    parser.add_argument("--backbone", default=None, help="Path or repo of fine-tuned LoRA merged model")
    args = parser.parse_args()
    generate_tts_for_project(args.project, args.voice, backbone=args.backbone)
