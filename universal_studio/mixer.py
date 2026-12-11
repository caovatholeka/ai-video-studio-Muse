# -*- coding: utf-8 -*-
"""
universal_studio/mixer.py
Engine tuyển chọn nhạc nền thông minh theo chủ đề (Topic-Aware Multi-Act Soundtrack Curator)
& Hòa âm Mastering phim tài liệu chuẩn Studio:
- Tự động phân tích chủ đề kịch bản (Vũ trụ, Cổ sinh vật/Sinh học, Tâm lý/Triết học, Trinh thám/Bí ẩn, Lịch sử/Á Đông, Thảm họa/Hùng tráng...)
  để tuyển chọn 4-5 track nhạc thật từ kho 88 bản nhạc `video-studio/public/music/` theo cấu trúc 4 Hồi cảm xúc.
- Nối chuyển cảnh mượt mà (Crossfade 3.5s), đảm bảo nhạc nền (-16dB) hòa quyện rõ nét mà không át giọng đọc.
- Fade in 3.0s lúc mở đầu, Fade out 4.0s lúc kết thúc.
"""

import os
import json
import hashlib
import subprocess
import numpy as np
import soundfile as sf

_WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_MUSIC_DIR = os.path.join(_WORKSPACE_ROOT, "video-studio", "public", "music")

# Danh mục hồ sơ âm nhạc 4 Hồi (Hồi 1: Mở đầu -> Hồi 2: Giải thích/Phân tích -> Hồi 3: Cao trào/Twist -> Hồi 4: Vĩ thanh/Chiêm nghiệm)
TOPIC_SOUNDTRACK_PROFILES = {
    "psychology_philosophy": {
        "name": "Tâm lý học · Triết học · Định mệnh",
        "keywords": ["tâm lý", "triết học", "tương lai", "số phận", "định mệnh", "tiên tri", "giấc mơ", "ý thức", "não bộ", "ký ức", "nhân quả", "karma", "cảm xúc", "tự kỷ", "linh hồn", "future", "destiny", "dream", "mind"],
        "act1_hook": ["bi-an-mysterious-ambience-song21.mp3", "bi-an-a-path-which-leads-to-somewh.mp3", "u-am-haunting-piano.mp3"],
        "act2_explore": ["trinh-tham-chills.mp3", "giai-thich-chill-lofi-inspired.mp3", "bi-an-unsolved-investigation.mp3", "trinh-tham-moil.mp3"],
        "act3_climax": ["cang-thang-tension.mp3", "u-am-insistent-background-loop.mp3", "cang-thang-tension-theme.mp3", "bi-trang-sad-orchestral-theme.mp3"],
        "act4_outro": ["vien-tuong-through-the-universe.mp3", "yen-binh-balance.mp3", "bi-trang-sad-walk-with-sad-melodica.mp3"]
    },
    "paleontology_nature": {
        "name": "Cổ sinh vật học · Tiến hóa · Sinh học Tự nhiên",
        "keywords": ["khủng long", "tuyệt chủng", "tiến hóa", "cổ sinh", "sinh vật", "động vật", "cá voi", "kiến", "nấm", "rừng", "đại dương", "sinh học", "gene", "di truyền", "hóa thạch", "kỷ phấn trắng", "kỷ jura", "dinosaur", "whale", "ant", "fungi", "animal", "hibernation"],
        "act1_hook": ["bi-an-shrine.mp3", "bi-an-mysterious-ambience-song21.mp3", "vien-tuong-pondering-the-cosmos.mp3"],
        "act2_explore": ["yen-binh-down-the-river.mp3", "yen-binh-champ-de-tournesol.mp3", "bi-an-unsolved-investigation.mp3"],
        "act3_climax": ["hung-trang-determined-pursuit-epic-orch.mp3", "cang-thang-tension.mp3", "hung-trang-battle-theme-a.mp3"],
        "act4_outro": ["chien-thang-fantasy-orchestral-theme.mp3", "chien-thang-new-sunrise-v2.mp3", "yen-binh-balance.mp3"]
    },
    "cosmos_scifi": {
        "name": "Vũ trụ · Vật lý Thiên văn · Đa vũ trụ",
        "keywords": ["vũ trụ", "đa vũ trụ", "song song", "hố đen", "mặt trời", "sao lùn đỏ", "hành tinh", "thiên hà", "không gian", "ánh sáng", "lượng tử", "thuyết tương đối", "du hành", "ngôi sao", "trái đất", "ngoài hành tinh", "thiên văn", "quỹ đạo", "bức xạ", "khí quyển", "universe", "parallel", "sun", "earth", "cosmos", "space", "planet"],
        "act1_hook": ["vien-tuong-space-graveyard-ambient-trac.mp3", "vien-tuong-another-space-background-tra.mp3", "bi-an-a-path-which-leads-to-somewh.mp3"],
        "act2_explore": ["vien-tuong-pondering-the-cosmos.mp3", "bi-an-unsolved-investigation.mp3", "giai-thich-chill-out-theme.mp3"],
        "act3_climax": ["cang-thang-tension.mp3", "hung-trang-epic-boss-battle-seamlessly-.mp3", "u-am-lost-in-a-bad-place-horror-a.mp3"],
        "act4_outro": ["vien-tuong-through-the-universe.mp3", "chien-thang-new-sunrise-v2.mp3", "chien-thang-a-legend-will-rise-orchestra.mp3"]
    },
    "mystery_investigation": {
        "name": "Bí ẩn · Điều tra Khoa học · Giải mã",
        "keywords": ["bí ẩn", "điều tra", "giải mã", "vụ án", "mất tích", "thí nghiệm", "cấm kỵ", "bóng tối", "ẩn giấu", "sự thật", "ngầm", "mystery", "secret", "dark"],
        "act1_hook": ["u-am-lost-in-a-bad-place-horror-a.mp3", "bi-an-unsolved-investigation.mp3", "u-am-haunting-piano.mp3"],
        "act2_explore": ["trinh-tham-spy-glass.mp3", "trinh-tham-night-on-the-docks-sax.mp3", "trinh-tham-moil.mp3"],
        "act3_climax": ["u-am-insistent-background-loop.mp3", "cang-thang-tension.mp3", "cang-thang-suspense.mp3"],
        "act4_outro": ["bi-trang-sad-orchestral-theme.mp3", "vien-tuong-space-graveyard-ambient-trac.mp3", "yen-binh-balance.mp3"]
    },
    "oriental_history": {
        "name": "Lịch sử · Văn hóa Á Đông · Cổ đại & Cận đại",
        "keywords": ["lịch sử", "cổ đại", "hoàng đế", "triều đại", "á đông", "phương đông", "trung hoa", "việt nam", "đại việt", "âu lạc", "văn lang", "bắc thuộc", "quang trung", "tây sơn", "nguyễn ánh", "nhà thanh", "thực dân", "đô hộ", "nhật bản", "samurai", "vương quốc", "di tích", "history", "ancient", "oriental", "dynasty", "vietnam", "quang_trung"],
        "act1_hook": ["a-dong-solemn-asian-string-melody-l.mp3", "a-dong-karst-mountains.mp3", "a-dong-oriental-somber.mp3"],
        "act2_explore": ["a-dong-views-from-atop-the-jade-kin.mp3", "a-dong-shenyang.mp3", "a-dong-ripples.mp3"],
        "act3_climax": ["a-dong-samurai-nights.mp3", "hung-trang-swordfight.mp3", "hung-trang-battle-theme-a.mp3"],
        "act4_outro": ["a-dong-kingdom-of-a-million-elephan.mp3", "a-dong-guzheng-solo.mp3", "chien-thang-victory.mp3"]
    }
}


def detect_project_topic_profile(project_dir):
    """
    Đọc script.json của dự án để tự động nhận diện Chủ đề âm nhạc phù hợp nhất.
    """
    slug_text = os.path.basename(project_dir.rstrip("\\/")).lower().replace("_", " ")
    text_corpus = (slug_text + " ") * 5  # Ưu tiên trọng số từ khóa trong tên dự án

    for rel_path in ["script.json", os.path.join("audio", "scenes_narration.json")]:
        script_path = os.path.join(project_dir, rel_path)
        if os.path.exists(script_path):
            try:
                with open(script_path, "r", encoding="utf-8") as f:
                    scenes = json.load(f)
                for sc in scenes:
                    text_corpus += " " + sc.get("title", "").lower() + " " + sc.get("narration", "").lower()
                break
            except Exception:
                pass

    best_key = "cosmos_scifi"
    best_score = 0
    for key, profile in TOPIC_SOUNDTRACK_PROFILES.items():
        score = sum(text_corpus.count(kw) for kw in profile["keywords"])
        if score > best_score:
            best_score = score
            best_key = key

    return best_key, TOPIC_SOUNDTRACK_PROFILES[best_key]


def build_curated_bgm_for_project(project_dir, output_path, target_duration_s=600, music_dir=DEFAULT_MUSIC_DIR):
    """
    Tự động ghép nối 4-5 track nhạc nền từ kho `video-studio/public/music/` theo đúng chủ đề dự án
    với hiệu ứng chuyển cảnh mượt mà (crossfade 3.5s).
    """
    from pydub import AudioSegment

    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    profile_key, profile = detect_project_topic_profile(project_dir)

    # Dùng hash của tên project để chọn biến thể track đa dạng mà vẫn nhất quán
    slug = os.path.basename(project_dir.rstrip("\\/"))
    seed = int(hashlib.md5(slug.encode("utf-8")).hexdigest()[:8], 16)

    acts = ["act1_hook", "act2_explore", "act3_climax", "act4_outro"]
    selected_files = []
    for idx, act_key in enumerate(acts):
        candidates = [
            f for f in profile[act_key]
            if os.path.exists(os.path.join(music_dir, f))
        ]
        if candidates:
            chosen = candidates[(seed + idx) % len(candidates)]
            selected_files.append(chosen)

    if not selected_files:
        print("⚠️ Không tìm thấy file nhạc trong video-studio/public/music, dùng synthesizer dự phòng...")
        return generate_ambient_bgm(output_path, duration_s=target_duration_s), "Synthetic Ambient", []

    print(f"🎼 Chủ đề âm nhạc nhận diện: [{profile['name']}]")
    print(f"🎵 Tuyển chọn 4 Hồi nhạc nền cho dự án '{slug}':")
    act_labels = ["Hồi 1 (Mở đầu)", "Hồi 2 (Khám phá)", "Hồi 3 (Cao trào/Twist)", "Hồi 4 (Vĩ thanh)"]
    segments = []
    for label, fname in zip(act_labels, selected_files):
        fpath = os.path.join(music_dir, fname)
        seg = AudioSegment.from_file(fpath)
        segments.append(seg)
        print(f"    • {label}: {fname} ({len(seg)/1000.0:.1f}s)")

    combined = segments[0]
    for seg in segments[1:]:
        combined = combined.append(seg, crossfade=3500)

    # Nếu tổng thời lượng nhạc ngắn hơn thời lượng video, nối thêm các track khám phá/vĩ thanh với crossfade
    target_ms = int((target_duration_s + 25) * 1000)
    extra_idx = 0
    while len(combined) < target_ms and len(segments) > 0:
        next_seg = segments[(extra_idx % len(segments))]
        combined = combined.append(next_seg, crossfade=3500)
        extra_idx += 1

    combined = combined.fade_in(3000).fade_out(4000)
    combined = combined.set_frame_rate(48000).set_channels(2)
    combined.export(output_path, format="wav")
    return output_path, profile["name"], selected_files


def generate_ambient_bgm(output_path, duration_s=180, sr=44100):
    """
    Tạo track nhạc nền Ambient không gian vũ trụ/khoa học sâu lắng bằng sóng sin đa âm (dự phòng khi không có kho nhạc).
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
    t = np.linspace(0, duration_s, int(sr * duration_s), endpoint=False)
    
    # 5 tầng tần số siêu trầm và hòa âm huyền bí
    layer1 = 0.40 * np.sin(2 * np.pi * 55.0 * t)   # A1 (Bass nền 55Hz)
    layer2 = 0.25 * np.sin(2 * np.pi * 110.0 * t)  # A2 (110Hz)
    layer3 = 0.18 * np.sin(2 * np.pi * 164.81 * t) # E3 (165Hz)
    layer4 = 0.12 * np.sin(2 * np.pi * 220.0 * t)  # A3 (220Hz)
    layer5 = 0.08 * np.sin(2 * np.pi * 329.63 * t) # E4 (330Hz)
    
    # Điều chế biên độ chậm rãi (nhịp thở vũ trụ)
    mod = 0.75 + 0.25 * np.sin(2 * np.pi * 0.05 * t)
    audio = (layer1 + layer2 + layer3 + layer4 + layer5) * mod
    
    # Chuẩn hóa biên độ
    audio = audio / np.max(np.abs(audio)) * 0.70
    sf.write(output_path, audio, sr)
    return output_path


def mix_master_video(unmixed_video_mp4, bgm_path, final_output_mp4, bgm_volume=0.30, project_dir=None, fade_in_s=3.0, fade_out_s=4.0):
    """
    Hòa âm track video với nhạc nền đa tầng theo chủ đề, sử dụng Dynamic Sidechain Audio Ducking:
    - Khi có giọng thuyết minh: Nhạc nền tự động hạ mượt xuống ~ -17dB..-18dB để giọng đọc rõ nét tuyệt đối.
    - Khi giọng thuyết minh ngắt nghỉ giữa câu hoặc chuyển cảnh (1.25s / 0.45s): Nhạc nền tự động nâng nhẹ lên (~ -10dB) tạo chiều sâu điện ảnh.
    - Chuẩn hóa âm lượng phát sóng YouTube Broadcast: -14 LUFS, True Peak -1.0 dBTP, LRA 11 LU.
    """
    os.makedirs(os.path.dirname(os.path.abspath(final_output_mp4)), exist_ok=True)

    # Đo thời lượng video thực tế
    dur_cmd = f'ffprobe -i "{unmixed_video_mp4}" -show_entries format=duration -v quiet -of csv=p=0'
    res = subprocess.check_output(dur_cmd, shell=True)
    video_dur = float(res.decode().strip())

    if project_dir is None:
        project_dir = os.path.dirname(os.path.abspath(bgm_path))

    if not os.path.exists(bgm_path):
        print(f"🎵 Tự động tuyển chọn và hòa âm Soundtrack 4 Hồi theo chủ đề dự án...")
        build_curated_bgm_for_project(project_dir, bgm_path, target_duration_s=video_dur)
    else:
        profile_key, profile = detect_project_topic_profile(project_dir)
        print(f"🎵 Sử dụng Soundtrack 4 Hồi đã tuyển chọn tại: {bgm_path} (Chủ đề: {profile['name']})")

    # Mức âm lượng nền khi không có giọng đọc (swell nhẹ ở các khoảng nghỉ chuyển cảnh)
    swell_vol = round(min(0.50, max(0.32, bgm_volume * 1.45)), 3)
    fade_out_st = max(0.0, video_dur - fade_out_s)

    # Chuỗi filter Dynamic Sidechain Ducking:
    # [0:a] tách làm 2 nhánh: [vo_sc] điều khiển sidechain compressor, [vo_mix] trộn chính
    sidechain_filter = (
        f"[0:a]asplit=2[vo_sc][vo_mix];"
        f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{video_dur:.3f},"
        f"volume={swell_vol},"
        f"afade=t=in:ss=0:d={fade_in_s:.2f},afade=t=out:st={fade_out_st:.3f}:d={fade_out_s:.2f}[bgm_raw];"
        f"[bgm_raw][vo_sc]sidechaincompress=threshold=0.015:ratio=4.5:attack=45:release=620:makeup=1.0[bgm_ducked];"
        f"[vo_mix][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
        f"loudnorm=I=-14:TP=-1.0:LRA=11[aout]"
    )

    mux_cmd = [
        "ffmpeg", "-y",
        "-i", unmixed_video_mp4,
        "-i", bgm_path,
        "-filter_complex", sidechain_filter,
        "-map", "0:v",
        "-map", "[aout]",
        "-c:v", "copy",
        "-c:a", "aac",
        "-ar", "48000",
        "-ac", "2",
        "-b:a", "256k",
        "-movflags", "+faststart",
        final_output_mp4
    ]
    res_run = subprocess.run(mux_cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    if res_run.returncode != 0:
        # Fallback an toàn nếu phiên bản FFmpeg thiếu filter sidechaincompress
        fallback_filter = (
            f"[1:a]aloop=loop=-1:size=2e+09,atrim=0:{video_dur:.3f},"
            f"volume={bgm_volume},"
            f"afade=t=in:ss=0:d={fade_in_s:.2f},afade=t=out:st={fade_out_st:.3f}:d={fade_out_s:.2f}[bgm];"
            f"[0:a][bgm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
            f"loudnorm=I=-14:TP=-1.0:LRA=11[aout]"
        )
        mux_cmd[mux_cmd.index("-filter_complex") + 1] = fallback_filter
        subprocess.run(mux_cmd, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    return final_output_mp4, video_dur
