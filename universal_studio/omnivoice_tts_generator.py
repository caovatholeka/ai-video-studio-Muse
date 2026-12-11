# -*- coding: utf-8 -*-
"""
universal_studio/omnivoice_tts_generator.py
Thu am thuyet minh Zero-Shot bang OmniVoice (k2-fsa/OmniVoice) tren GPU CUDA:
- Tu dong cat cau ngan (~155 ky tu) giu giong on dinh tuyet doi, khong hut hoi.
- Chuan hoa Broadcast Voice Chain (48kHz mono MP3 192kbps, limiter chong re).
- Ho tro --scenes va --force de thu am lai rieng tung canh can sua.
"""
from __future__ import annotations

import os
import re
import sys
import json
import time
import argparse
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf
import torch

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
_BASE_DIR = os.path.dirname(_MODULE_DIR)

BROADCAST_FILTER = (
    "highpass=f=65,lowpass=f=12500,"
    "equalizer=f=220:width_type=q:w=1.2:g=2.0,"
    "equalizer=f=3400:width_type=q:w=1.5:g=-1.2,"
    "acompressor=threshold=-18dB:ratio=2.5:attack=10:release=65:makeup=1.5,"
    "alimiter=limit=0.95,aresample=48000"
)


def resolve_project_dir(proj_arg: str) -> Path:
    p = Path(proj_arg)
    if p.is_absolute():
        return p
    if (Path(_BASE_DIR) / proj_arg).exists():
        return Path(_BASE_DIR) / proj_arg
    return Path(_BASE_DIR) / "projects" / proj_arg


def split_sentences(text: str, max_len: int = 155) -> list[str]:
    raw = re.split(r"(?<=[.!?:])\s+", text.strip())
    chunks = []
    for seg in raw:
        seg = seg.strip()
        if not seg:
            continue
        if len(seg) <= max_len:
            chunks.append(seg)
        else:
            sub = re.split(r"(?<=,)\s+", seg)
            cur = ""
            for s in sub:
                if cur and len(cur) + 1 + len(s) > max_len:
                    chunks.append(cur.strip())
                    cur = s
                else:
                    cur = (cur + " " + s).strip() if cur else s
            if cur:
                chunks.append(cur.strip())
    return chunks


def main():
    ap = argparse.ArgumentParser(description="Generate studio narration MP3s via OmniVoice Zero-Shot")
    ap.add_argument("--project", required=True)
    ap.add_argument("--ref-audio", required=True)
    ap.add_argument("--ref-text", required=True)
    ap.add_argument("--model", default="k2-fsa/OmniVoice")
    ap.add_argument("--language", default="Vietnamese")
    ap.add_argument("--num-step", type=int, default=32)
    ap.add_argument("--intra-pause", type=float, default=0.28)
    ap.add_argument("--scenes", default="", help="Optional comma-separated scene IDs to process")
    ap.add_argument("--force", action="store_true", help="Overwrite existing MP3s")
    args = ap.parse_args()

    proj_dir = resolve_project_dir(args.project)
    script_path = proj_dir / "script.json"
    audio_dir = proj_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)
    meta_path = audio_dir / "audio_metadata.json"

    scenes = json.loads(script_path.read_text(encoding="utf-8"))
    target_set = {s.strip() for s in args.scenes.split(",") if s.strip()} if args.scenes else None

    print("=" * 75)
    print("🎙️ KHỞI ĐỘNG OMNIVOICE ZERO-SHOT TTS TRÊN GPU CUDA")
    print(f"📁 Dự án: {proj_dir}")
    print(f"🎤 Mẫu tham chiếu: {args.ref_audio}")
    print(f"📋 Tổng số phân cảnh trong kịch bản: {len(scenes)}")
    print("=" * 75)

    from omnivoice import OmniVoice
    t0 = time.time()
    model = OmniVoice.from_pretrained(args.model, device_map="cuda:0", dtype=torch.float16)
    vc_prompt = model.create_voice_clone_prompt(ref_audio=args.ref_audio, ref_text=args.ref_text)
    print(f"✓ Nạp OmniVoice + VoiceClonePrompt xong trong {time.time()-t0:.2f}s!")

    existing_meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {}
    results = dict(existing_meta.get("scenes", {}))

    sr = 24000
    pause_arr = np.zeros(int(args.intra_pause * sr), dtype=np.float32)

    for idx, sc in enumerate(scenes):
        sid = sc["id"]
        final_mp3 = audio_dir / f"{sid}.mp3"

        if target_set and sid not in target_set:
            if final_mp3.exists():
                info = sf.info(str(final_mp3))
                results[sid] = {"duration": round(info.frames / float(info.samplerate), 3), "gen_time": results.get(sid, {}).get("gen_time", 0.0)}
            continue

        if not args.force and final_mp3.exists() and final_mp3.stat().st_size > 10000:
            info = sf.info(str(final_mp3))
            dur = round(info.frames / float(info.samplerate), 3)
            results[sid] = {"duration": dur, "gen_time": 0.0}
            print(f"[{idx+1}/{len(scenes)}] ✓ Đã có sẵn: {sid}.mp3 ({dur:.2f}s)")
            continue

        text = (sc.get("narration") or sc.get("text") or "").strip()
        sents = split_sentences(text, max_len=155)
        t_sc = time.time()
        print(f"[{idx+1}/{len(scenes)}] 🎙️ OmniVoice {sid} ({len(text)} ký tự, {len(sents)} câu)...", end="", flush=True)

        wav_parts = []
        for j, sent in enumerate(sents):
            out_list = model.generate(
                text=sent,
                language=args.language,
                voice_clone_prompt=vc_prompt,
                num_step=args.num_step,
            )
            arr = out_list[0]
            if hasattr(arr, "detach"):
                arr = arr.detach().cpu().numpy()
            arr = np.asarray(arr, dtype=np.float32).reshape(-1)
            wav_parts.append(arr)
            if j < len(sents) - 1 and len(pause_arr) > 0:
                wav_parts.append(pause_arr)

        gen_time = time.time() - t_sc
        raw_wav = audio_dir / f"{sid}_omni_raw.wav"
        sf.write(str(raw_wav), np.concatenate(wav_parts), sr, subtype="PCM_16")

        subprocess.run(
            ["ffmpeg", "-y", "-i", str(raw_wav), "-af", BROADCAST_FILTER, "-c:a", "libmp3lame", "-b:a", "192k", str(final_mp3)],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        raw_wav.unlink(missing_ok=True)

        info = sf.info(str(final_mp3))
        dur = round(info.frames / float(info.samplerate), 3)
        results[sid] = {"duration": dur, "gen_time": round(gen_time, 2)}
        print(f" ({gen_time:.2f}s) -> {dur:.2f}s")

    total_s = round(sum(results[sc["id"]]["duration"] for sc in scenes if sc["id"] in results), 2)
    meta_out = {
        "voice": f"OmniVoice ({Path(args.ref_audio).name})",
        "ref_audio": args.ref_audio,
        "total_duration_s": total_s,
        "total_duration_m": round(total_s / 60.0, 2),
        "scenes": results,
    }
    meta_path.write_text(json.dumps(meta_out, ensure_ascii=False, indent=2), encoding="utf-8")
    print("=" * 75)
    print(f"🎉 OMNIVOICE HOÀN TẤT! Tổng thời lượng thoại: {total_s:.2f}s ({total_s/60.0:.2f} phút)")
    print(f"📁 Metadata: {meta_path}")
    print("=" * 75)


if __name__ == "__main__":
    main()
