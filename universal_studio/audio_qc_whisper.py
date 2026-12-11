# -*- coding: utf-8 -*-
"""
universal_studio/audio_qc_whisper.py
Kiem tra chat luong giong doc TTS bang faster-whisper + phan tich song am (glitches, cut onset/tail, lap tu, noi sai).
Ho tro che do --fix de tu dong thu am lai toi da 4 luot va chon ban dat chuan cao nhat.
"""
from __future__ import annotations

import os
import re
import sys
import json
import time
import shutil
import argparse
import subprocess
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

import numpy as np
import soundfile as sf

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
_BASE_DIR = os.path.dirname(_MODULE_DIR)
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

BROADCAST_FILTER = (
    "adelay=40:all=1,"
    "silenceremove=stop_periods=-1:stop_threshold=-55dB:stop_silence=0.20,"
    "highpass=f=65,lowpass=f=12500,"
    "equalizer=f=220:width_type=q:w=1.2:g=2.5,"
    "equalizer=f=3400:width_type=q:w=1.5:g=-1.5,"
    "acompressor=threshold=-18dB:ratio=2.8:attack=10:release=65:makeup=2.0,"
    "alimiter=limit=0.95"
)


def resolve_project_dir(proj_arg: str) -> Path:
    p = Path(proj_arg)
    if p.is_absolute():
        return p
    if (Path(_BASE_DIR) / proj_arg).exists():
        return Path(_BASE_DIR) / proj_arg
    return Path(_BASE_DIR) / "projects" / proj_arg


def norm_vi_words(text: str) -> list[str]:
    t = text.lower().strip()
    t = t.replace("-", " ")
    t = re.sub(r"[^\w\s]", " ", t, flags=re.UNICODE)
    t = re.sub(r"\s+", " ", t).strip()
    return t.split() if t else []


def word_error_rate(ref_words: list[str], hyp_words: list[str]) -> float:
    n = len(ref_words)
    if n == 0:
        return 0.0 if not hyp_words else 1.0
    m = len(hyp_words)
    dp = list(range(m + 1))
    for i in range(1, n + 1):
        prev = dp[0]
        dp[0] = i
        rw = ref_words[i - 1]
        for j in range(1, m + 1):
            cur = dp[j]
            cost = 0 if rw == hyp_words[j - 1] else 1
            dp[j] = min(dp[j] + 1, dp[j - 1] + 1, prev + cost)
            prev = cur
    return dp[m] / float(n)


def text_similarity(ref_text: str, hyp_text: str) -> tuple[float, float, list[str], list[str]]:
    rw = norm_vi_words(ref_text)
    hw = norm_vi_words(hyp_text)
    if not rw or not hw:
        return 0.0, 1.0, rw, hw
    sim_w = SequenceMatcher(None, rw, hw).ratio()
    sim_c = SequenceMatcher(None, " ".join(rw), " ".join(hw)).ratio()
    sim = 0.55 * sim_w + 0.45 * sim_c
    wer = word_error_rate(rw, hw)
    return sim, wer, rw, hw


def has_repeated_ngram_hallucination(rw: list[str], hw: list[str], n: int = 3) -> list[str]:
    if len(hw) < n:
        return []
    ref_counts = Counter(tuple(rw[i:i + n]) for i in range(max(0, len(rw) - n + 1)))
    hyp_counts = Counter(tuple(hw[i:i + n]) for i in range(len(hw) - n + 1))
    bad = []
    for ng, cnt in hyp_counts.items():
        if cnt >= 2 and cnt - ref_counts.get(ng, 0) >= 2:
            bad.append(" ".join(ng) + f" (x{cnt})")
    return bad


def inspect_acoustics(audio_path: Path) -> dict:
    wav, sr = sf.read(str(audio_path), dtype="float32")
    if wav.ndim > 1:
        wav = wav.mean(axis=1)
    dur = len(wav) / float(sr)
    peak = float(np.max(np.abs(wav))) if len(wav) else 0.0
    rms = float(np.sqrt(np.mean(wav ** 2)) + 1e-9)
    rms_db = 20.0 * np.log10(rms)

    win = max(1, int(0.02 * sr))
    n_bins = len(wav) // win
    max_internal_gap_s = 0.0
    tail_silence_s = 0.0
    if n_bins > 0:
        env = np.array([float(np.max(np.abs(wav[i * win:(i + 1) * win]))) for i in range(n_bins)])
        voiced = np.where(env >= 0.01)[0]
        if len(voiced) > 0:
            first_v, last_v = int(voiced[0]), int(voiced[-1])
            tail_silence_s = (n_bins - 1 - last_v) * 0.02
            run = 0
            max_run = 0
            for idx in range(first_v, last_v + 1):
                if env[idx] < 0.008:
                    run += 1
                    if run > max_run:
                        max_run = run
                else:
                    run = 0
            max_internal_gap_s = max_run * 0.02
        else:
            max_internal_gap_s = dur
    return {
        "duration": round(dur, 3),
        "peak": round(peak, 4),
        "rms_db": round(rms_db, 2),
        "max_internal_gap_s": round(max_internal_gap_s, 2),
        "tail_silence_s": round(tail_silence_s, 2),
    }


def evaluate_audio(whisper_model, audio_path: Path, ref_text: str) -> dict:
    segs, _ = whisper_model.transcribe(
        str(audio_path),
        language="vi",
        beam_size=5,
        vad_filter=False,
    )
    hyp_text = " ".join(s.text.strip() for s in segs if s.text.strip()).strip()
    sim, wer, rw, hw = text_similarity(ref_text, hyp_text)
    ac = inspect_acoustics(audio_path)
    dur = max(0.1, ac["duration"])
    word_ratio = (len(hw) / float(len(rw))) if rw else 0.0
    chars_per_sec = len(ref_text.strip()) / dur

    onset_sim = SequenceMatcher(None, " ".join(rw[:2]), " ".join(hw[:2])).ratio() if len(rw) >= 2 and len(hw) >= 2 else 1.0
    tail_sim = SequenceMatcher(None, " ".join(rw[-2:]), " ".join(hw[-2:])).ratio() if len(rw) >= 2 and len(hw) >= 2 else 1.0
    rep_ngrams = has_repeated_ngram_hallucination(rw, hw, n=3)

    reasons = []
    if sim < 0.84:
        reasons.append(f"sim={sim:.3f}<0.84")
    if wer > 0.22:
        reasons.append(f"wer={wer:.3f}>0.22")
    if word_ratio < 0.82 or word_ratio > 1.18:
        reasons.append(f"word_ratio={word_ratio:.2f}")
    if chars_per_sec < 10.5 or chars_per_sec > 23.0:
        reasons.append(f"speed={chars_per_sec:.1f}c/s")
    if onset_sim < 0.55:
        reasons.append(f"onset_mismatch({onset_sim:.2f}: '{' '.join(rw[:2])}' vs '{' '.join(hw[:2])}')")
    if tail_sim < 0.55:
        reasons.append(f"tail_mismatch({tail_sim:.2f}: '{' '.join(rw[-2:])}' vs '{' '.join(hw[-2:])}')")
    if rep_ngrams:
        reasons.append(f"repeat={rep_ngrams}")
    if ac["peak"] >= 0.995:
        reasons.append(f"clipping(peak={ac['peak']})")
    if ac["max_internal_gap_s"] > 1.6:
        reasons.append(f"dead_air={ac['max_internal_gap_s']}s")
    if ac["tail_silence_s"] > 1.4:
        reasons.append(f"long_tail_silence={ac['tail_silence_s']}s")

    return {
        "passed": len(reasons) == 0,
        "reasons": reasons,
        "sim": round(sim, 4),
        "wer": round(wer, 4),
        "word_ratio": round(word_ratio, 3),
        "chars_per_sec": round(chars_per_sec, 2),
        "onset_sim": round(onset_sim, 3),
        "tail_sim": round(tail_sim, 3),
        "ref_words": len(rw),
        "asr_words": len(hw),
        "asr_text": hyp_text,
        "ref_text": ref_text,
        **ac,
    }


def main():
    ap = argparse.ArgumentParser(description="Whisper + Acoustic Audio QC & Auto-Repair for Universal Studio")
    ap.add_argument("--project", required=True)
    ap.add_argument("--fix", action="store_true", help="Regenerate failed scenes up to 4 attempts")
    ap.add_argument("--scenes", default="", help="Comma-separated scene IDs to force-repair (with --fix)")
    ap.add_argument("--voice", default="TruongConLoRA_v2")
    ap.add_argument("--backbone", default=None)
    ap.add_argument("--attempts", type=int, default=4)
    args = ap.parse_args()

    proj_dir = resolve_project_dir(args.project)
    script_path = proj_dir / "script.json"
    audio_dir = proj_dir / "audio"
    scenes = json.loads(script_path.read_text(encoding="utf-8"))

    from faster_whisper import WhisperModel
    print(f"Loading faster-whisper (small, cpu int8) for {proj_dir.name}...")
    wmodel = WhisperModel("small", device="cpu", compute_type="int8")

    report = {}
    flagged = []
    for sc in scenes:
        sid = sc["id"]
        mp3_path = audio_dir / f"{sid}.mp3"
        if not mp3_path.exists():
            print(f"[MISSING] {sid}.mp3")
            flagged.append(sid)
            continue
        res = evaluate_audio(wmodel, mp3_path, sc.get("narration", ""))
        report[sid] = res
        status = "PASS" if res["passed"] else "FAIL"
        print(
            f"[{status}] {sid}: dur={res['duration']:.2f}s | sim={res['sim']:.3f} | wer={res['wer']:.3f} | "
            f"ratio={res['word_ratio']:.2f} | spd={res['chars_per_sec']:.1f}c/s | gap={res['max_internal_gap_s']}s"
            + (f" | REASONS: {', '.join(res['reasons'])}" if res["reasons"] else "")
        )
        if not res["passed"]:
            flagged.append(sid)

    if args.scenes:
        forced = [s.strip() for s in args.scenes.split(",") if s.strip()]
        for s in forced:
            if s not in flagged:
                flagged.append(s)

    if args.fix and flagged:
        print(f"\n=== AUTO-REPAIR MODE: Fixing {len(flagged)} scenes: {flagged} ===")
        from vieneu import Vieneu
        from universal_studio.tts_generator import synthesize_with_intact_onset

        tts = Vieneu(mode="v3turbo", backbone_repo=args.backbone) if args.backbone else Vieneu()
        scene_map = {sc["id"]: sc for sc in scenes}

        for sid in flagged:
            sc = scene_map[sid]
            text = sc["narration"]
            mp3_path = audio_dir / f"{sid}.mp3"
            best_res = report.get(sid)
            best_tmp = None

            for att in range(1, args.attempts + 1):
                raw_wav = audio_dir / f"_qc_{sid}_att{att}_raw.wav"
                cand_mp3 = audio_dir / f"_qc_{sid}_att{att}.mp3"
                arr = synthesize_with_intact_onset(tts, text, args.voice)
                tts.save(arr, str(raw_wav))
                subprocess.run(
                    ["ffmpeg", "-y", "-i", str(raw_wav), "-af", BROADCAST_FILTER, "-c:a", "libmp3lame", "-b:a", "192k", str(cand_mp3)],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
                )
                raw_wav.unlink(missing_ok=True)
                cand_res = evaluate_audio(wmodel, cand_mp3, text)
                cand_score = cand_res["sim"] - 0.5 * cand_res["wer"] + (0.2 if cand_res["passed"] else 0.0)
                cur_best_score = (best_res["sim"] - 0.5 * best_res["wer"] + (0.2 if best_res["passed"] else 0.0)) if best_res else -9.0
                print(
                    f"  -> {sid} att {att}/{args.attempts}: pass={cand_res['passed']} sim={cand_res['sim']:.3f} "
                    f"wer={cand_res['wer']:.3f} reasons={cand_res['reasons']}"
                )
                if cand_score > cur_best_score:
                    if best_tmp and best_tmp.exists():
                        best_tmp.unlink()
                    best_tmp = cand_mp3
                    best_res = cand_res
                else:
                    cand_mp3.unlink(missing_ok=True)

                if cand_res["passed"] and cand_res["sim"] >= 0.90 and cand_res["wer"] <= 0.14:
                    break

            if best_tmp and best_tmp.exists():
                shutil.move(str(best_tmp), str(mp3_path))
                report[sid] = best_res
                print(f"  [SAVED] Best audio for {sid}: sim={best_res['sim']:.3f}, wer={best_res['wer']:.3f}, pass={best_res['passed']}")

        # Update audio_metadata.json
        meta_path = audio_dir / "audio_metadata.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.exists() else {"voice": args.voice, "scenes": {}}
        tot_s = 0.0
        for sc in scenes:
            sid = sc["id"]
            info = sf.info(str(audio_dir / f"{sid}.mp3"))
            d = round(info.frames / float(info.samplerate), 3)
            meta.setdefault("scenes", {})[sid] = {"duration": d, "gen_time": meta.get("scenes", {}).get(sid, {}).get("gen_time", 0.0)}
            tot_s += d
        meta["total_duration_s"] = round(tot_s, 2)
        meta["total_duration_m"] = round(tot_s / 60.0, 2)
        meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")

    rep_path = audio_dir / "whisper_qc_report.json"
    rep_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    sims = [v["sim"] for v in report.values()]
    wers = [v["wer"] for v in report.values()]
    fails = [k for k, v in report.items() if not v["passed"]]
    print("\n=== WHISPER AUDIO QC SUMMARY ===")
    print(f"Total: {len(report)} | Passed: {len(report)-len(fails)} | Flagged: {len(fails)} -> {fails}")
    if sims:
        print(f"Mean sim: {np.mean(sims):.4f} (min={np.min(sims):.4f}) | Mean WER: {np.mean(wers):.4f} (max={np.max(wers):.4f})")
    print(f"Report saved: {rep_path}")


if __name__ == "__main__":
    main()
