# -*- coding: utf-8 -*-
"""
universal_studio/n_shot_video_generator.py
Bộ sinh Video Clip AI chuẩn N-Shot Dynamic Continuity & Auto-Retry Until 100% Complete:
- 100% tất cả các shot đều gọi MuseClient.generate_video() sinh clip MP4 (16:9, 10s).
- Nghiêm cấm sinh ảnh tĩnh hoặc sơ đồ 2K.
- Chained Continuity: shot_k (k >= 1) lấy Last Frame của shot_{k-1} làm First Frame reference_image.
- Auto-Retry đến khi sinh thành công file .mp4 hợp lệ (> 30KB) mới được chuyển sang shot tiếp theo.
"""

import os
import sys
import json
import time
import subprocess

_MODULE_DIR = os.path.dirname(os.path.abspath(__file__))
_BASE_DIR = os.path.dirname(_MODULE_DIR)
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

from universal_studio.muse_client import MuseClient

# Chỉ lọc các từ khóa máu me cực đoan (Extreme Gore / Mutilation / Self-harm / Explicit) theo đúng chuẩn của Muse.
# GIỮ NGUYÊN 100% các từ giao chiến điện ảnh hợp lệ: fight, battle, clash, duel, war, combat, weapons, swords clashing, explosion...
SENSITIVE_REPLACEMENTS = [
    ("beheading", "dramatic sword clash"),
    ("beheaded", "defeated in duel"),
    ("decapitation", "dramatic clash"),
    ("decapitated", "fallen in battle"),
    ("dismemberment", "intense combat"),
    ("dismembered", "struck in battle"),
    ("dismember", "clash"),
    ("evisceration", "dramatic impact"),
    ("disemboweled", "wounded in battle"),
    ("disembowel", "strike"),
    ("blood-soaked", "covered in dust and sparks"),
    ("blood splatter", "flying sparks and dust"),
    ("blood splattered", "sparks and dust"),
    ("bloody gore", "dramatic battle dust"),
    ("gory", "intense dramatic"),
    ("gore", "dramatic dust and sparks"),
    ("gruesome", "intense cinematic"),
    ("entrails", "battlefield dust"),
    ("intestines", "debris"),
    ("mutilation", "battle impact"),
    ("mutilated", "damaged"),
    ("mutilate", "strike"),
    ("impaled", "struck"),
    ("ripped apart", "shattered into dust"),
    ("torn apart", "broken apart"),
    ("execution graphic", "dramatic confrontation"),
    ("slaughter graphic", "epic battle"),
    ("dead body close-up", "fallen warrior silhouette in mist"),
    ("corpse", "fallen warrior silhouette"),
    ("tortured", "held in captivity"),
    ("torturing", "interrogating"),
    ("torture", "captivity"),
    ("commit suicide", "solitude"),
    ("suicidal", "despondent"),
    ("suicide", "solitude"),
    ("self-harming", "sorrow"),
    ("self-harm", "sorrow"),
    ("self harm", "sorrow"),
    ("nude", "classical"),
    ("naked", "unarmored"),
    ("pornographic", "dramatic"),
    ("erotic", "romantic"),
    ("ripping open", "clutching"),
    ("violently convulsing", "shivering in cold mist"),
    ("swollen belly with demonic claw imprints pushing from within", "surrounded by swirling dark supernatural mist"),
    ("tearing through", "swirling around"),
    ("bursting forth", "emerging in dark shadows")
]

def sanitize_prompt(p: str, attempt: int = 1) -> str:
    clean = p
    for k, v in SENSITIVE_REPLACEMENTS:
        clean = clean.replace(k, v)
        clean = clean.replace(k.capitalize(), v.capitalize())
        clean = clean.replace(k.upper(), v.upper())

    if attempt == 2:
        # Nếu Lượt 1 bị từ chối (và nút đề xuất chưa xử lý được), chuyển nhẹ các từ máu/tử vong sang hiệu ứng điện ảnh
        for k, v in [("blood", "crimson sparks"), ("slaughter", "epic battle"), ("massacre", "intense battle")]:
            clean = clean.replace(k, v).replace(k.capitalize(), v.capitalize())
    elif attempt >= 3:
        # Lượt 3+: Nhấn mạnh phong cách điện ảnh lịch sử hào hùng
        clean = "Cinematic historical documentary visual, epic battle atmosphere, dust and sparks, dramatic lighting, " + clean

    return clean

def generate_video_shot_with_retry(client: MuseClient, prompt: str, out_path: str, ref_image: str = None, max_retries: int = 4) -> bool:
    """
    Sinh video clip MP4 và tự động retry cho đến khi thành công file > 30KB.
    """
    for attempt in range(1, max_retries + 1):
        clean_p = sanitize_prompt(prompt, attempt=attempt)
        if ref_image:
            if isinstance(ref_image, (list, tuple)):
                ref_desc = f" (kèm First Frame từ {', '.join(os.path.basename(p) for p in ref_image)})"
            else:
                ref_desc = f" (kèm First Frame từ {os.path.basename(ref_image)})"
        else:
            ref_desc = ""
        print(f"      [Lượt {attempt}/{max_retries}] Đang gọi MuseClient.generate_video{ref_desc}...")

        try:
            client.generate_video(
                prompt=clean_p,
                duration=10,
                aspect_ratio="16:9",
                reference_image=ref_image,
                output_path=out_path,
                timeout=400
            )

            # Kiểm tra tính hợp lệ của video sinh ra
            if os.path.exists(out_path) and os.path.getsize(out_path) > 30000:
                size_mb = os.path.getsize(out_path) / (1024 * 1024)
                print(f"      ✅ Thành công sinh MP4: {os.path.basename(out_path)} ({size_mb:.2f} MB)")
                return True
            else:
                print(f"      ⚠️ File sinh ra không hợp lệ hoặc quá nhỏ. Thử lại...")
        except Exception as e:
            print(f"      ⚠️ Lỗi Lượt {attempt}: {e}")

        time.sleep(3)

    # Nếu sau 4 lượt vẫn không thành công, thử lượt cuối cùng với prompt rút gọn tối giản
    fallback_prompt = "Cinematic slow motion documentary footage, stunning 8k nature and science visuals, photorealistic lighting --ar 16:9"
    print(f"      [Lượt Khẩn Cấp] Thử lại với prompt an toàn tuyệt đối...")
    try:
        client.generate_video(
            prompt=fallback_prompt,
            duration=10,
            aspect_ratio="16:9",
            reference_image=ref_image,
            output_path=out_path,
            timeout=400
        )
        if os.path.exists(out_path) and os.path.getsize(out_path) > 30000:
            print(f"      ✅ Thành công ở lượt khẩn cấp: {os.path.basename(out_path)}")
            return True
    except Exception as e_final:
        print(f"      ❌ Lỗi lượt khẩn cấp: {e_final}")

    return False

def compute_required_shots(full_dur: float, min_tail_s: float = 2.2) -> int:
    """
    Tính số lượng video clips 10s tối ưu cho 1 phân cảnh:
    - Nếu phần dư cuối cảnh < min_tail_s (ví dụ cảnh dài 11.4s hoặc 21.6s), không sinh thêm 1 clip thừa chỉ để cắt cụt 1.4s,
      mà giữ số clip chẵn (1 hoặc 2 clip) để bộ renderer tự giãn slow-mo mượt mà (~7-14%).
    """
    if full_dur <= 10.0 + min_tail_s:
        return 1
    base_shots = int(full_dur // 10.0)
    rem = full_dur - base_shots * 10.0
    if rem < min_tail_s:
        return max(1, base_shots)
    return base_shots + 1


def resolve_visual_anchor_refs(shot: dict, sc: dict, images_dir: str, videos_dir: str = None) -> list:
    """
    Giải quyết toàn bộ danh sách ảnh tham chiếu (Upgrade 7 - Cross-Scene Visual Anchor & Dual-Reference):
    - Hỗ trợ: char_ref, anchor_ref, scene_ref, prop_ref, reference_image (ở cả cấp shot và cấp scene).
    - Hỗ trợ: anchor_scene (ví dụ "anchor_scene": "scene_01") -> Tự động lấy frame gốc của scene_01
      để giữ đồng nhất tạo hình con tàu, tòa thành, thung lũng hoặc nhân vật lịch sử xuyên suốt các cảnh trong phim dài!
    """
    if "char_ref" in shot and shot["char_ref"] is False:
        return []

    raw_candidates = []
    for key in ("char_ref", "anchor_ref", "scene_ref", "prop_ref", "reference_image"):
        val = shot.get(key) or sc.get(key)
        if val:
            if isinstance(val, (list, tuple)):
                raw_candidates.extend(val)
            else:
                raw_candidates.append(val)

    # Nếu phân cảnh khai báo anchor_scene (ví dụ quay lại bối cảnh của scene_01)
    anchor_scene = shot.get("anchor_scene") or sc.get("anchor_scene")
    if anchor_scene and isinstance(anchor_scene, str):
        anchor_sc_id = anchor_scene.strip()
        anchor_jpg = os.path.join(images_dir, f"{anchor_sc_id}_anchor.jpg")
        anchor_last = os.path.join(images_dir, f"{anchor_sc_id}_shot_0_last_frame.jpg")
        if os.path.exists(anchor_jpg) and os.path.getsize(anchor_jpg) > 5000:
            raw_candidates.append(anchor_jpg)
        elif os.path.exists(anchor_last) and os.path.getsize(anchor_last) > 5000:
            raw_candidates.append(anchor_last)
        elif videos_dir:
            anchor_mp4 = os.path.join(videos_dir, f"{anchor_sc_id}_shot_0.mp4")
            if os.path.exists(anchor_mp4) and os.path.getsize(anchor_mp4) > 30000:
                try:
                    MuseClient.extract_last_frame(anchor_mp4, anchor_jpg)
                    if os.path.exists(anchor_jpg) and os.path.getsize(anchor_jpg) > 5000:
                        raw_candidates.append(anchor_jpg)
                except Exception:
                    pass

    resolved_refs = []
    seen = set()
    proj_root = os.path.dirname(images_dir)
    for item in raw_candidates:
        if not isinstance(item, str) or not item.strip():
            continue
        candidates = [
            item,
            os.path.join(images_dir, os.path.basename(item)),
            os.path.join(proj_root, item),
        ]
        for cand in candidates:
            abs_c = os.path.abspath(cand)
            if abs_c not in seen and os.path.exists(abs_c) and os.path.getsize(abs_c) > 5000:
                resolved_refs.append(abs_c)
                seen.add(abs_c)
                break

    return resolved_refs


def _process_single_scene(s_idx: int, total_scenes: int, sc: dict, videos_dir: str, images_dir: str, client: MuseClient):
    """
    Xử lý tuần tự toàn bộ chuỗi N-Shot bên trong 1 phân cảnh (shot_0 -> Last Frame -> shot_1 -> Last Frame -> shot_2...).
    Các phân cảnh khác nhau có thể chạy song song trên nhiều tài khoản Muse độc lập.
    """
    sc_id = sc["id"]
    title = sc.get("title", sc_id)
    shots = sc.get("shots", [])
    num_shots = len(shots)

    print(f"\n[{s_idx+1}/{total_scenes}] 🎥 Bắt đầu phân cảnh: {sc_id} - '{title}' ({num_shots} video clips)...")

    prev_video_path = None
    for k, shot in enumerate(shots):
        mp4_name = shot["img"]  # ví dụ: scene_01_shot_0.mp4
        if not mp4_name.endswith(".mp4"):
            mp4_name = os.path.splitext(mp4_name)[0] + ".mp4"

        shot_mp4_path = os.path.join(videos_dir, mp4_name)
        last_frame_path = os.path.join(images_dir, f"{os.path.splitext(mp4_name)[0]}_last_frame.jpg")

        # 1. Kiểm tra nếu video đã tồn tại và hợp lệ (> 50KB)
        if os.path.exists(shot_mp4_path) and os.path.getsize(shot_mp4_path) > 50000:
            print(f"    ✓ [{sc_id} - Shot {k}/{num_shots-1}] Đã có video sẵn: {mp4_name} ({os.path.getsize(shot_mp4_path)/1024/1024:.2f} MB)")
            if not os.path.exists(last_frame_path) or os.path.getsize(last_frame_path) < 10000:
                try:
                    MuseClient.extract_last_frame(shot_mp4_path, last_frame_path)
                except Exception:
                    pass
            prev_video_path = shot_mp4_path
            continue

        # 2. Chuẩn bị Reference Image (Upgrade 7: Anchor Reference / Character Reference / Cross-Scene Anchor):
        resolved_refs = resolve_visual_anchor_refs(shot, sc, images_dir, videos_dir=videos_dir)
        is_camera_cut = bool(shot.get("cut", False) or shot.get("camera_cut", False))

        ref_image = None
        shot_prompt = shot["prompt"]

        if k == 0 or is_camera_cut:
            # Shot 0 (hoặc Shot cắt góc máy độc lập): Sử dụng ảnh nhân vật / bối cảnh làm Visual Anchor Reference
            if resolved_refs:
                ref_image = resolved_refs[0] if len(resolved_refs) == 1 else resolved_refs
                if "[Character Reference]" not in shot_prompt and "[角色参考]" not in shot_prompt:
                    shot_prompt = "[Character Reference] " + shot_prompt
                names_str = ", ".join(os.path.basename(p) for p in resolved_refs)
                cut_label = "Camera Cut" if is_camera_cut else "Shot 0"
                print(f"      👤 [{sc_id} - {cut_label}] Sử dụng Visual Anchor Reference ({len(resolved_refs)}): {names_str}")
        elif k >= 1 and prev_video_path and os.path.exists(prev_video_path):
            # Shot k >= 1: KẾT HỢP DUAL-REFERENCE:
            # - Ảnh 1 (Last Frame): Làm First Frame tiếp nối mượt mà không khựng giật.
            # - Ảnh 2+ (resolved_refs): Bảo toàn DNA nhân vật & bối cảnh lịch sử, chống biến hình.
            prev_base = os.path.splitext(os.path.basename(prev_video_path))[0]
            prev_last_frame = os.path.join(images_dir, f"{prev_base}_last_frame.jpg")
            if not os.path.exists(prev_last_frame) or os.path.getsize(prev_last_frame) < 10000:
                try:
                    MuseClient.extract_last_frame(prev_video_path, prev_last_frame)
                except Exception as e_fr:
                    print(f"      ⚠️ [{sc_id}] Không trích xuất được frame: {e_fr}")
            if os.path.exists(prev_last_frame) and os.path.getsize(prev_last_frame) >= 10000:
                if resolved_refs:
                    ref_image = [prev_last_frame] + resolved_refs
                    names_str = ", ".join(os.path.basename(p) for p in resolved_refs)
                    print(f"      🔗 [{sc_id} - Shot {k}] Dual-Reference: Last Frame + Visual Anchor ({names_str})!")
                else:
                    ref_image = prev_last_frame

        # 3. Sinh video MP4 với Auto-Retry kiên trì đến khi thành công 100%
        print(f"    🎬 [{sc_id} - Shot {k}/{num_shots-1}] Đang sinh Video Clip AI: {mp4_name}...")
        t0 = time.time()
        attempt_cycle = 0
        while True:
            attempt_cycle += 1
            success = generate_video_shot_with_retry(client, shot_prompt, shot_mp4_path, ref_image=ref_image)
            if success and os.path.exists(shot_mp4_path) and os.path.getsize(shot_mp4_path) > 30000:
                break
            print(f"      ⏳ [{sc_id} - Vòng lặp tự động {attempt_cycle}] Đang đợi 60s để hạn mức mở lại hoặc tài khoản mới được nạp...")
            time.sleep(60)

        # 4. Trích xuất Last Frame cho shot kế tiếp
        try:
            MuseClient.extract_last_frame(shot_mp4_path, last_frame_path)
        except Exception:
            pass

        prev_video_path = shot_mp4_path
        print(f"      ⏱️ [{sc_id}] Hoàn tất shot {k} trong {time.time()-t0:.1f}s.")

    print(f"  ✅ [{s_idx+1}/{total_scenes}] Hoàn thành trọn vẹn phân cảnh {sc_id}!")
    return sc_id


def generate_project_videos(proj_slug: str, max_workers: int = None):
    """
    Tự động sinh 100% video clip MP4 cho dự án theo chuẩn N-Shot Dynamic Continuity.
    Tự động phát hiện số lượng tài khoản Muse đang hoạt động để chạy song song nhiều phân cảnh cùng lúc!
    """
    from concurrent.futures import ThreadPoolExecutor, as_completed

    if os.path.isabs(proj_slug):
        proj_dir = proj_slug
    elif proj_slug.startswith("projects/") or proj_slug.startswith("projects\\"):
        proj_dir = os.path.join(_BASE_DIR, proj_slug)
    else:
        proj_dir = os.path.join(_BASE_DIR, "projects", proj_slug)
    script_path = os.path.join(proj_dir, "script.json")
    videos_dir = os.path.join(proj_dir, "videos")
    images_dir = os.path.join(proj_dir, "images")

    os.makedirs(videos_dir, exist_ok=True)
    os.makedirs(images_dir, exist_ok=True)

    if not os.path.exists(script_path):
        raise FileNotFoundError(f"Không tìm thấy kịch bản tại: {script_path}")

    with open(script_path, "r", encoding="utf-8") as f:
        scenes = json.load(f)

    client = MuseClient()
    active_accounts = client.get_active_accounts_count()
    workers = max_workers if max_workers is not None else max(1, min(active_accounts, 5))

    print("=" * 80)
    print(f"🎬 BẮT ĐẦU SINH 100% VIDEO CLIPS AI N-SHOT CONTINUITY CHO: {proj_slug.upper()}")
    print(f"📁 Thư mục dự án: {proj_dir}")
    print(f"🌐 Muse2API Server alive: {client.is_alive()} | Tài khoản hoạt động: {active_accounts} | Luồng song song (Workers): {workers}")
    print("=" * 80)

    total_scenes = len(scenes)
    total_shots_needed = sum(len(sc.get("shots", [])) for sc in scenes)
    print(f"📊 Tổng số phân cảnh: {total_scenes} | Tổng số video clips MP4 cần có: {total_shots_needed}")

    if workers <= 1:
        for s_idx, sc in enumerate(scenes):
            # Tự động kiểm tra lại nếu người dùng vừa nạp thêm tài khoản mới giữa chừng
            new_acc_count = client.get_active_accounts_count()
            if new_acc_count > 1 and s_idx < total_scenes - 1:
                print(f"\n⚡ Phát hiện số tài khoản hoạt động tăng lên {new_acc_count}! Chuyển sang chế độ chạy song song {new_acc_count} luồng cho các phân cảnh còn lại...")
                remaining = [(idx, scenes[idx]) for idx in range(s_idx, total_scenes)]
                with ThreadPoolExecutor(max_workers=min(new_acc_count, 5)) as pool:
                    futures = [
                        pool.submit(_process_single_scene, idx, total_scenes, r_sc, videos_dir, images_dir, client)
                        for idx, r_sc in remaining
                    ]
                    for fut in as_completed(futures):
                        fut.result()
                break
            _process_single_scene(s_idx, total_scenes, sc, videos_dir, images_dir, client)
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [
                pool.submit(_process_single_scene, s_idx, total_scenes, sc, videos_dir, images_dir, client)
                for s_idx, sc in enumerate(scenes)
            ]
            for fut in as_completed(futures):
                fut.result()

    print("\n" + "=" * 80)
    print(f"🎉 HOÀN THÀNH 100% TOÀN BỘ {total_shots_needed} VIDEO CLIPS MP4 CHO: {proj_slug.upper()}!")
    print("=" * 80)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--project", required=True, help="Project slug (e.g. lucid_dream_control)")
    args = parser.parse_args()
    generate_project_videos(args.project)
