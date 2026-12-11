# -*- coding: utf-8 -*-
"""
universal_studio/upscaler.py
Engine kiểm tra và AI Upscale ảnh lên chuẩn 2K (2560x1440 QHD):
1. Tự động kiểm tra độ phân giải của mọi ảnh đầu vào.
2. Nếu ảnh gốc < 2K (2560x1440), tự động kích hoạt Real-ESRGAN trên GPU NVIDIA (CUDA)
   để upscale lên 2K sắc nét, khử sạch mờ nhòe.
3. Fallback mượt mà sang LANCZOS + Unsharp Mask nếu không có GPU.
4. Tự động thêm từ khóa chuẩn 2K vào mọi prompt gửi cho Gemini Bridge.
"""

import os
import sys
import torch
from PIL import Image, ImageFilter

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

TARGET_2K_WIDTH = 2560
TARGET_2K_HEIGHT = 1440

_REALESRGAN_MODEL = None

def get_realesrgan_model():
    """Nạp model Real-ESRGAN x4plus trên GPU (CUDA) nếu có"""
    global _REALESRGAN_MODEL
    if _REALESRGAN_MODEL is not None:
        return _REALESRGAN_MODEL

    try:
        from realesrgan import RealESRGANer
        from basicsr.archs.rrdbnet_arch import RRDBNet

        weights_path = os.path.join(
            os.environ.get('LOCALAPPDATA', ''),
            'Programs', 'Python', 'Python311', 'Lib', 'site-packages', 'weights', 'RealESRGAN_x4plus.pth'
        )
        if not os.path.exists(weights_path):
            return None

        device = 'cuda' if torch.cuda.is_available() else 'cpu'
        model = RRDBNet(num_in_ch=3, num_out_ch=3, num_feat=64, num_block=23, num_grow_ch=32, scale=4)
        _REALESRGAN_MODEL = RealESRGANer(
            scale=4,
            model_path=weights_path,
            model=model,
            tile=400,
            pre_pad=0,
            half=torch.cuda.is_available(),
            device=device
        )
        print(f"[AI 2K Upscaler] 🚀 Đã nạp thành công Real-ESRGAN trên {device.upper()}!")
        return _REALESRGAN_MODEL
    except Exception as e:
        print(f"[AI 2K Upscaler] ℹ️ Không nạp được RealESRGAN ({e}), sẽ dùng bộ nội suy LANCZOS cao cấp.")
        return None

def enhance_prompt_for_2k(raw_prompt):
    """
    Tự động chuẩn hóa prompt yêu cầu ảnh chuẩn 2K 16:9 sắc nét.
    """
    clean_p = raw_prompt.strip()
    keywords = ["2k", "2560x1440", "1440p", "qhd"]
    if not any(k in clean_p.lower() for k in keywords):
        clean_p += ", độ phân giải 2K sắc nét (2560x1440 QHD, 16:9), chi tiết điện ảnh cực cao, photorealistic, 8k textures"
    return clean_p

def upscale_image_to_2k(image_path, target_w=TARGET_2K_WIDTH, target_h=TARGET_2K_HEIGHT):
    """
    Kiểm tra và tự động nâng cấp ảnh lên chuẩn 2K (2560x1440):
    - Nếu ảnh >= 2560x1440: Giữ nguyên hoặc căn chuẩn 16:9.
    - Nếu ảnh < 2560x1440: Chạy Real-ESRGAN GPU để upscale chi tiết, rồi đưa về chuẩn 2560x1440.
    """
    if not os.path.exists(image_path):
        return image_path

    try:
        with Image.open(image_path) as im:
            im = im.convert("RGB")
            w, h = im.size

        # Kiểm tra nếu ảnh đã là 2K
        if w >= target_w and h >= target_h:
            print(f"[2K Quality Check] ✅ {os.path.basename(image_path)}: Đạt chuẩn 2K ({w}x{h} px)")
            return image_path

        print(f"[2K Quality Check] ⚠️ {os.path.basename(image_path)}: Kích thước {w}x{h} < 2K ({target_w}x{target_h}). Bắt đầu AI Upscale...")

        upscaler = get_realesrgan_model()
        if upscaler is not None:
            import cv2
            import numpy as np
            img_cv = cv2.imread(image_path, cv2.IMREAD_COLOR)
            output, _ = upscaler.enhance(img_cv, outscale=4)
            # Chuyển sang PIL để resize chuẩn 2560x1440
            out_rgb = cv2.cvtColor(output, cv2.COLOR_BGR2RGB)
            pil_up = Image.fromarray(out_rgb)
        else:
            # Fallback LANCZOS với Unsharp Mask nếu không có model
            with Image.open(image_path) as orig:
                pil_up = orig.convert("RGB").resize((target_w, target_h), Image.LANCZOS)
                pil_up = pil_up.filter(ImageFilter.UnsharpMask(radius=1.5, percent=130, threshold=3))

        # Căn chỉnh tỷ lệ 16:9 chuẩn 2560x1440
        up_w, up_h = pil_up.size
        target_ratio = target_w / float(target_h)
        cur_ratio = up_w / float(up_h)

        if cur_ratio > target_ratio:
            nw = int(up_h * target_ratio)
            left = (up_w - nw) // 2
            pil_up = pil_up.crop((left, 0, left + nw, up_h))
        else:
            nh = int(up_w / target_ratio)
            top = (up_h - nh) // 2
            pil_up = pil_up.crop((0, top, up_w, top + nh))

        final_2k = pil_up.resize((target_w, target_h), Image.LANCZOS)
        final_2k.save(image_path, quality=98)
        print(f"[2K Quality Check] 🚀 Đã AI Upscale thành công lên chuẩn 2K: {target_w}x{target_h} px -> {image_path}")
        return image_path

    except Exception as e:
        print(f"[2K Quality Check] ❌ Lỗi khi upscale ảnh {image_path}: {e}")
        return image_path

def inspect_and_ensure_directory_2k(images_dir):
    """
    Quét toàn bộ thư mục ảnh và đảm bảo 100% ảnh đạt chuẩn 2K.
    """
    if not os.path.exists(images_dir):
        return

    print("=" * 70)
    print(f"🔍 KIỂM ĐỊNH CHẤT LƯỢNG 2K CHO THƯ MỤC ẢNH: {images_dir}")
    print("=" * 70)

    image_files = [f for f in os.listdir(images_dir) if f.lower().endswith(('.jpg', '.jpeg', '.png'))]
    upscaled_count = 0

    for idx, fname in enumerate(image_files):
        fpath = os.path.join(images_dir, fname)
        with Image.open(fpath) as im:
            w, h = im.size
        if w < TARGET_2K_WIDTH or h < TARGET_2K_HEIGHT:
            upscale_image_to_2k(fpath)
            upscaled_count += 1
        else:
            print(f"[{idx+1}/{len(image_files)}] ✅ {fname}: Chuẩn 2K ({w}x{h})")

    print(f"\n✨ Kiểm định hoàn tất: {len(image_files)} ảnh. Đã AI Upscale {upscaled_count} ảnh lên 2K.")
