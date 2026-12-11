# -*- coding: utf-8 -*-
"""
universal_studio/generate_batch_tts.py
Worker M4: Batch VieNeu-TTS Voiceover Production & Broadcast Mastering for 13 YouTube Shorts.
- GPU Model: VieNeu-TTS-v3-Turbo on NVIDIA GeForce RTX 3060 CUDA
- Voice: 'Thiện Minh' (Nam · Bắc · Phim tài liệu khoa học)
- Broadcast Mastering Filter Chain:
  silenceremove=start_periods=1:start_duration=0.05:start_threshold=-50dB,
  highpass=f=65,lowpass=f=12500,
  equalizer=f=220:t=q:w=1.2:g=2.5,
  equalizer=f=3400:t=q:w=1.5:g=-1.5,
  acompressor=threshold=-18dB:ratio=2.8:attack=20:release=250,
  apad=pad_dur=0.450
- Outputs: audio/scene_01.mp3 through scene_04.mp3 and audio_metadata.json for each of the 13 projects.
"""

import os
import sys
import json
import time
import subprocess
import soundfile as sf

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

TARGET_PROJECTS = [
    "short_01_fish_rain",
    "short_02_pink_lake",
    "short_03_desert_snow",
    "short_04_forbidden_places",
    "short_05_concrete_truck",
    "short_06_round_manhole",
    "short_07_antikythera",
    "short_08_damascus_steel",
    "short_09_lost_inventions",
    "short_10_survival_without_water",
    "short_11_honey_immortal",
    "short_12_onion_tears",
    "short_13_soda_in_freezer",
]

BROADCAST_FILTER = (
    "silenceremove=start_periods=1:start_duration=0.05:start_threshold=-50dB,"
    "highpass=f=65,"
    "lowpass=f=12500,"
    "equalizer=f=220:t=q:w=1.2:g=2.5,"
    "equalizer=f=3400:t=q:w=1.5:g=-1.5,"
    "acompressor=threshold=-18dB:ratio=2.8:attack=20:release=250,"
    "apad=pad_dur=0.450"
)

def run_batch_tts():
    workspace_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    projects_dir = os.path.join(workspace_root, "projects")

    print("=" * 80)
    print("🎙️ WORKER M4: BATCH VIENEU-TTS VOICEOVER GENERATOR (13 YOUTUBE SHORTS)")
    print(f"📁 Workspace: {workspace_root}")
    print(f"🎯 Target Projects: {len(TARGET_PROJECTS)}")
    print(f"🗣️ Voice: 'Thiện Minh' (Nam · Bắc · Tài liệu khoa học)")
    print("=" * 80)

    # 1. Khởi tạo mô hình VieNeu-TTS một lần duy nhất lên GPU
    print("\n[1/3] Đang nạp mô hình VieNeu-TTS lên NVIDIA GeForce RTX 3060 GPU...")
    t_load_start = time.time()
    from vieneu import Vieneu
    tts = Vieneu()
    load_duration = time.time() - t_load_start
    print(f"✓ VieNeu-TTS đã nạp xong lên GPU trong {load_duration:.2f}s!\n")

    summary_records = {}
    total_audio_time = 0.0
    total_gpu_time = 0.0
    total_scenes_generated = 0

    # 2. Sinh giọng đọc cho từng project
    for p_idx, slug in enumerate(TARGET_PROJECTS):
        proj_dir = os.path.join(projects_dir, slug)
        script_path = os.path.join(proj_dir, "script.json")
        audio_dir = os.path.join(proj_dir, "audio")
        os.makedirs(audio_dir, exist_ok=True)

        if not os.path.exists(script_path):
            raise FileNotFoundError(f"Không tìm thấy kịch bản tại: {script_path}")

        with open(script_path, "r", encoding="utf-8") as f:
            scenes = json.load(f)

        print(f"[{p_idx+1:02d}/{len(TARGET_PROJECTS):02d}] 🚀 Đang sản xuất âm thanh: {slug} ({len(scenes)} phân cảnh)...")
        proj_audio_meta = {
            "project": slug,
            "voice": "Thiện Minh",
            "filter_chain": BROADCAST_FILTER,
            "scenes": {},
            "total_duration_s": 0.0,
            "total_duration_m": 0.0,
        }
        proj_dur = 0.0

        for sc_idx, sc in enumerate(scenes):
            sc_id = sc["id"]
            text = (sc.get("narration") or sc.get("text") or "").strip()
            raw_wav = os.path.join(audio_dir, f"{sc_id}_raw.wav")
            out_mp3 = os.path.join(audio_dir, f"{sc_id}.mp3")

            print(f"    • {sc_id} ({len(text)} ký tự): ", end="", flush=True)
            t_gen_start = time.time()

            # GPU TTS Inference
            audio_wave = tts.infer(text, voice="Thiện Minh")
            tts.save(audio_wave, raw_wav)
            t_gen = time.time() - t_gen_start
            total_gpu_time += t_gen

            # FFmpeg Broadcast Mastering
            cmd = [
                "ffmpeg", "-y",
                "-i", raw_wav,
                "-af", BROADCAST_FILTER,
                "-c:a", "libmp3lame",
                "-b:a", "192k",
                out_mp3
            ]
            subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

            # Xóa file WAV trung gian
            if os.path.exists(raw_wav):
                try:
                    os.remove(raw_wav)
                except Exception:
                    pass

            # Đo đạc thông số file đầu ra
            info = sf.info(out_mp3)
            dur = round(info.frames / float(info.samplerate), 3)
            fsize = os.path.getsize(out_mp3)
            proj_dur += dur
            total_audio_time += dur
            total_scenes_generated += 1

            proj_audio_meta["scenes"][sc_id] = {
                "narration": text,
                "duration_s": dur,
                "size_bytes": fsize,
                "sample_rate": info.samplerate,
                "channels": info.channels,
                "gpu_infer_s": round(t_gen, 2),
            }
            print(f"{dur:.2f}s | {fsize//1024}KB | GPU {t_gen:.2f}s (RTF: {t_gen/dur:.2f}x)")

        proj_audio_meta["total_duration_s"] = round(proj_dur, 3)
        proj_audio_meta["total_duration_m"] = round(proj_dur / 60.0, 3)

        meta_path = os.path.join(audio_dir, "audio_metadata.json")
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(proj_audio_meta, f, ensure_ascii=False, indent=2)

        summary_records[slug] = proj_audio_meta
        print(f"    ✓ Hoàn thành {slug}: {proj_dur:.2f}s (~{proj_dur/60.0:.2f} phút)\n")

    # 3. Tổng kết và kiểm tra toàn bộ 52 file MP3
    print("=" * 80)
    print("📊 BẢNG TỔNG HỢP KIỂM ĐỊNH TOÀN BỘ 13 DỰ ÁN (52 AUDIO CLIPS)")
    print("=" * 80)
    print(f"{'Dự án':<32} | {'Scene 01':<9} | {'Scene 02':<9} | {'Scene 03':<9} | {'Scene 04':<9} | {'Tổng (s)':<9} | {'Chuẩn':<6}")
    print("-" * 88)

    all_verified = True
    for slug, meta in summary_records.items():
        s1 = f"{meta['scenes'].get('scene_01', {}).get('duration_s', 0):.2f}s"
        s2 = f"{meta['scenes'].get('scene_02', {}).get('duration_s', 0):.2f}s"
        s3 = f"{meta['scenes'].get('scene_03', {}).get('duration_s', 0):.2f}s"
        s4 = f"{meta['scenes'].get('scene_04', {}).get('duration_s', 0):.2f}s"
        tot = f"{meta['total_duration_s']:.2f}s"
        valid = (meta['total_duration_s'] >= 30.0 and meta['total_duration_s'] <= 110.0 and len(meta['scenes']) == 4)
        if not valid:
            all_verified = False
        print(f"{slug:<32} | {s1:<9} | {s2:<9} | {s3:<9} | {s4:<9} | {tot:<9} | {'PASS' if valid else 'FAIL'}")

    print("=" * 88)
    print(f"Tổng số phân cảnh đã tạo: {total_scenes_generated}/52")
    print(f"Tổng thời lượng thuyết minh: {total_audio_time:.2f}s ({total_audio_time/60.0:.2f} phút)")
    print(f"Tổng thời gian GPU tính toán: {total_gpu_time:.2f}s (RTF trung bình: {total_gpu_time/total_audio_time:.2f}x)")
    print(f"Trạng thái kiểm định toàn bộ: {'✅ 100% THÀNH CÔNG HỢP LỆ' if all_verified else '❌ CÓ LỖI'}")
    print("=" * 88)

    # Xuất kết quả tổng hợp sang JSON để hỗ trợ làm báo cáo
    stats_path = os.path.join(workspace_root, ".agents", "teamwork", "teamwork_worker_m4_audio", "batch_tts_summary.json")
    with open(stats_path, "w", encoding="utf-8") as f:
        json.dump({
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "total_projects": len(TARGET_PROJECTS),
            "total_scenes": total_scenes_generated,
            "total_audio_duration_s": round(total_audio_time, 3),
            "total_gpu_time_s": round(total_gpu_time, 3),
            "average_rtf": round(total_gpu_time / total_audio_time, 3),
            "all_verified": all_verified,
            "projects": summary_records
        }, f, ensure_ascii=False, indent=2)
    print(f"📁 Báo cáo thống kê đã lưu tại: {stats_path}")

if __name__ == "__main__":
    run_batch_tts()
