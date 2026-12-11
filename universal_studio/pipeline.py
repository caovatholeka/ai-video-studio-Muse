# -*- coding: utf-8 -*-
"""
universal_studio/pipeline.py
Universal Master Pipeline Runner - Bộ điều phối sản xuất video tài liệu độc lập chủ đề:
- Nhận thư mục dự án bất kỳ (projects/my_project/).
- Thực hiện toàn bộ quy trình: Chuẩn hóa 16:9, Dựng từng shot, Ghép scene, Concat master, Mix BGM (-16dB), Xuất file SRT YouTube.
- 100% Khung hình sạch (Clean Cinematic Video), không HUD, không hardcode phụ đề.
- Chế độ Giữ chân người xem (Retention Pacing): 1 câu 1 ảnh cho tự sự, 1 ảnh tĩnh cho giải thích/thí nghiệm.
"""

import os
import sys
import json
import time
import argparse
import soundfile as sf

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
if _MODULE_DIR not in sys.path:
    sys.path.insert(0, _MODULE_DIR)

from config import VIDEO_CONFIG, FRAME_RULES, PACING_RULES, AUDIO_CONFIG, TTS_CONFIG
from script_engine import prepare_shots_for_scene, split_vietnamese_sentences
from renderer import prepare_16_9_frame, render_scene_from_shots, concatenate_all_scenes, allocate_balanced_shot_durations
from mixer import mix_master_video
from subtitle_engine import generate_srt
from shorts_engine import generate_short_from_master
from upscaler import upscale_image_to_2k, inspect_and_ensure_directory_2k

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

def run_production(project_dir, high_retention=True):
    print("=" * 80)
    print("🎬 UNIVERSAL STUDIO AI - BỘ ĐIỀU PHỐI SẢN XUẤT PHIM TÀI LIỆU CHUẨN ĐIỆN ẢNH")
    print(f"📁 Thư mục dự án: {project_dir}")
    print("=" * 80)

    # Đọc cấu hình kịch bản
    script_path = os.path.join(project_dir, "script.json")
    if not os.path.exists(script_path):
        # Thử tìm trong audio/scenes_narration.json nếu là project cũ
        alt_path = os.path.join(project_dir, "audio", "scenes_narration.json")
        if os.path.exists(alt_path):
            script_path = alt_path
        else:
            raise FileNotFoundError(f"Không tìm thấy file kịch bản tại {script_path} hoặc {alt_path}")

    with open(script_path, "r", encoding="utf-8") as f:
        scenes = json.load(f)

    # Chuẩn bị các thư mục làm việc
    audio_dir = os.path.join(project_dir, "audio")
    images_dir = os.path.join(project_dir, "images")
    videos_dir = os.path.join(project_dir, "videos")
    output_dir = os.path.join(project_dir, "output")
    temp_dir = os.path.join(output_dir, "temp_render")

    os.makedirs(output_dir, exist_ok=True)
    os.makedirs(temp_dir, exist_ok=True)

    print(f"📋 Đã tải kịch bản: {len(scenes)} phân cảnh.")

    # 1. Tính toán thời lượng audio từng phân cảnh (+ khoảng nghỉ tự nhiên 1.25s giữa các cảnh)
    scene_pause_s = AUDIO_CONFIG.get("scene_pause_s", 1.25)
    audio_durations = {}
    total_audio_dur = 0.0

    for sc in scenes:
        scene_id = sc["id"]
        audio_file = os.path.join(audio_dir, f"{scene_id}.mp3")
        if not os.path.exists(audio_file):
            raise FileNotFoundError(f"Thiếu file âm thanh: {audio_file}")

        info = sf.info(audio_file)
        speech_dur = round(info.frames / float(info.samplerate), 3)
        dur = round(speech_dur + scene_pause_s, 3)
        audio_durations[scene_id] = dur
        total_audio_dur += dur

    print(f"⏱️ Tổng thời lượng âm thanh: {total_audio_dur:.2f}s ({total_audio_dur/60.0:.2f} phút)")
    min_dur = VIDEO_CONFIG["min_duration_s"]
    max_dur = VIDEO_CONFIG["max_duration_s"]
    if not (min_dur <= total_audio_dur <= max_dur):
        print(f"⚠️ Cảnh báo: Thời lượng {total_audio_dur:.1f}s nằm ngoài chuẩn [{min_dur}, {max_dur}] giây ({min_dur/60.0:.0f}-{max_dur/60.0:.0f} phút)!")
    else:
        print(f"🎯 Thời lượng hoàn toàn ĐẠT CHUẨN [{min_dur/60.0:.0f}, {max_dur/60.0:.0f}] phút ({min_dur}-{max_dur}s)!")

    # 2. Dựng từng phân cảnh
    rendered_scene_mp4s = []
    t_start = time.time()

    for idx, sc in enumerate(scenes):
        scene_id = sc["id"]
        title = sc.get("title", f"Phân cảnh {idx+1}")
        scene_type = sc.get("type", "narrative")
        scene_audio = os.path.join(audio_dir, f"{scene_id}.mp3")
        scene_out_mp4 = os.path.join(temp_dir, f"{scene_id}.mp4")
        dur = audio_durations[scene_id]

        print(f"\n[{idx+1}/{len(scenes)}] 🎞️ Dựng phân cảnh: {scene_id} - {title} ({dur:.2f}s) [Loại: {scene_type}]")

        # Chuẩn bị danh sách shots (N-Shot Dynamic Continuity)
        shots_spec = list(sc.get("shots", []))
        
        # Tự động quét bổ sung các shot tiếp nối có sẵn trong thư mục videos/ (shot_2, shot_3...)
        check_idx = len(shots_spec)
        while True:
            extra_mp4 = f"{scene_id}_shot_{check_idx}.mp4"
            if os.path.exists(os.path.join(videos_dir, extra_mp4)):
                shots_spec.append({"img": extra_mp4, "motion": "static"})
                check_idx += 1
            else:
                break

        num_shots = len(shots_spec)
        shot_list = []
        balanced_durs = allocate_balanced_shot_durations(dur, num_shots, min_tail_s=2.6)

        for s_idx, shot_info in enumerate(shots_spec):
            raw_img_name = shot_info["img"]
            motion = shot_info.get("motion", "zoom_in")
            s_dur = balanced_durs[s_idx] if s_idx < len(balanced_durs) else 0.0

            if raw_img_name.lower().endswith(('.mp4', '.mov', '.webm', '.mkv')):
                raw_img_path = os.path.join(videos_dir, raw_img_name)
            else:
                raw_img_path = os.path.join(images_dir, raw_img_name)

            if not os.path.exists(raw_img_path):
                # Thử tìm theo tên gốc hoặc các đuôi mở rộng khác (.mp4, .jpg, .png, .webp)
                base_name = os.path.splitext(raw_img_name)[0]
                found = False
                for search_dir in [videos_dir, images_dir]:
                    for ext in [".mp4", ".mov", ".webm", ".jpg", ".jpeg", ".png", ".webp"]:
                        cand = os.path.join(search_dir, base_name + ext)
                        if os.path.exists(cand) and os.path.getsize(cand) > 1000:
                            raw_img_path = cand
                            found = True
                            break
                    if found:
                        break

                if not found:
                    # Fallback nếu thiếu file
                    fallback_list = [f for f in os.listdir(images_dir) if f.endswith(('.jpg', '.png', '.mp4'))] if os.path.exists(images_dir) else []
                    if not fallback_list and os.path.exists(videos_dir):
                        fallback_list = [f for f in os.listdir(videos_dir) if f.endswith(('.mp4', '.mov', '.jpg'))]
                    raw_img_path = os.path.join(images_dir, fallback_list[0]) if fallback_list else ""
                    print(f"    ⚠️ Cảnh báo: Thiếu asset {raw_img_name}, dùng fallback {fallback_list[0] if fallback_list else 'None'}")

            # Kiểm tra định dạng: Video clip AI hay Ảnh tĩnh
            is_video_clip = raw_img_path.lower().endswith(('.mp4', '.webm', '.mov', '.mkv'))
            if is_video_clip:
                # Nếu là video clip AI, truyền trực tiếp đường dẫn video vào bộ render
                shot_asset = raw_img_path
            else:
                # Nếu là ảnh tĩnh: Kiểm tra & Tự động AI Upscale lên 2K nếu ảnh chưa đạt chuẩn
                if os.path.exists(raw_img_path):
                    upscale_image_to_2k(raw_img_path)

                # Chuẩn hóa 16:9 Full HD / 2K
                bg_16_9 = os.path.join(temp_dir, f"{scene_id}_shot_{s_idx}_169.jpg")
                prepare_16_9_frame(raw_img_path, bg_16_9)
                shot_asset = bg_16_9

            if s_dur > 0.05:
                shot_list.append((shot_asset, motion, s_dur))

        # Dựng scene (kèm khoảng nghỉ tự nhiên 1.25s ở cuối cảnh)
        render_scene_from_shots(shot_list, scene_audio, scene_out_mp4, scene_pause_s=scene_pause_s)
        rendered_scene_mp4s.append(scene_out_mp4)
        print(f"    ✅ Hoàn thành: {scene_id}.mp4 ({dur:.2f}s gồm {scene_pause_s}s nghỉ, {num_shots} shot)")

    print(f"\n🎬 Toàn bộ {len(rendered_scene_mp4s)} phân cảnh đã dựng xong trong {time.time()-t_start:.1f}s!")

    # 3. Ghép nối thành unmixed video
    print("\n" + "=" * 60)
    print("🔗 GHÉP NỐI CÁC PHÂN CẢNH VÀO MASTER TRACK...")
    unmixed_mp4 = os.path.join(temp_dir, "master_unmixed.mp4")
    concatenate_all_scenes(rendered_scene_mp4s, unmixed_mp4)

    # 4. Hòa âm nhạc nền đa tầng theo chủ đề (Multi-Act Topic Soundtrack)
    bgm_path = os.path.join(project_dir, "bgm_ambient.wav")
    final_video_name = os.path.basename(project_dir.rstrip("\\/")) + "_documentary_1080p.mp4"
    final_output_mp4 = os.path.join(output_dir, final_video_name)

    print("\n🎵 TUYỂN CHỌN NHẠC NỀN ĐA TẦNG THEO CHỦ ĐỀ (-16dB) & MASTERING...")
    final_video_path, total_vid_dur = mix_master_video(
        unmixed_video_mp4=unmixed_mp4,
        bgm_path=bgm_path,
        final_output_mp4=final_output_mp4,
        bgm_volume=AUDIO_CONFIG["bgm_volume"],
        project_dir=project_dir
    )

    # 5. Xuất file phụ đề YouTube (.SRT)
    srt_name = os.path.basename(project_dir.rstrip("\\/")) + "_subtitles.srt"
    srt_output_path = os.path.join(output_dir, srt_name)
    generate_srt(scenes, audio_dir, srt_output_path, scene_pause_s=scene_pause_s)

    # 5.5. Tự động sản xuất YouTube Short 9:16 (1080x1920) từ phân cảnh đỉnh cao của Video chính
    short_video_path = None
    try:
        short_video_path, short_srt_path = generate_short_from_master(
            project_dir=project_dir,
            master_video_path=final_video_path,
            scenes=scenes,
            scene_pause_s=scene_pause_s
        )
    except Exception as short_err:
        print(f"    ⚠️ Cảnh báo khi tạo YouTube Short: {short_err}")

    # 6. Tự động dọn dẹp thư mục tạm và file rác trung gian sau khi xuất bản
    print("\n🧹 TỰ ĐỘNG DỌN DẸP CÁC TẬP TIN TRUNG GIAN (POST-PRODUCTION CLEANUP)...")
    if os.path.exists(temp_dir):
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)
        print(f"    ✅ Đã xóa sạch thư mục tạm: {temp_dir}")

    # Dọn dẹp các frame trích xuất tạm trong images_dir
    if os.path.exists(images_dir):
        cleaned_frames = 0
        for f in os.listdir(images_dir):
            if f.endswith(("_last_frame.jpg", "_last_frame.png", "_temp.jpg", ".tmp")):
                try:
                    os.remove(os.path.join(images_dir, f))
                    cleaned_frames += 1
                except Exception:
                    pass
        if cleaned_frames > 0:
            print(f"    ✅ Đã dọn dẹp {cleaned_frames} file frame trích xuất tạm.")

    print("\n" + "=" * 80)
    print("🏆 XUẤT BẢN THÀNH CÔNG TÁC PHẨM PHIM TÀI LIỆU CHUẨN STUDIO!")
    print(f"📁 Video Master 1080p (16:9): {final_video_path}")
    if short_video_path:
        print(f"📱 Video YouTube Short (9:16): {short_video_path}")
    print(f"📝 Phụ đề YouTube (.SRT): {srt_output_path}")
    print(f"⏱️ Thời lượng thực tế: {total_vid_dur:.2f}s ({total_vid_dur/60.0:.2f} phút)")
    print(f"🎯 Chuẩn {min_dur/60.0:.0f}-{max_dur/60.0:.0f} phút ({min_dur}-{max_dur}s): {'✅ ĐẠT HOÀN HẢO' if min_dur <= total_vid_dur <= max_dur else '⚠️ Cần kiểm tra'}")
    print(f"🚫 Khung hình: Sạch 100% (Clean Video, không HUD, không hardcode phụ đề)")
    print(f"🎙️ Giọng thuyết minh: VieNeu-TTS ('{TTS_CONFIG['voice_name']}')")
    print(f"👁️ Giữ chân người xem: Phân bổ shots thông minh theo tính chất cảnh")
    print("=" * 80)

    return final_video_path, srt_output_path

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Universal Studio AI Video Production Runner")
    parser.add_argument("--project", type=str, required=True, help="Đường dẫn thư mục dự án (ví dụ: studio_anh_thuyet_minh)")
    args = parser.parse_args()

    run_production(args.project)
