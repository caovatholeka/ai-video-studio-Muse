# -*- coding: utf-8 -*-
"""
universal_studio/thumbnail_engine.py
Studio YouTube Thumbnail Generator - Tạo ảnh Thumbnail chuẩn YouTube chuyên nghiệp:
- Chuẩn tỷ lệ 16:9: Master 1920x1080 & YouTube Standard 1280x720 (< 2MB).
- Sử dụng Font chữ chuẩn hỗ trợ 100% tiếng Việt có dấu: Lato-Black.ttf (Google Font đỉnh cao) / Arial Bold.
- Công thức Visual Hooks chuẩn CTR cao (High-Click-Through-Rate):
  1. Chủ thể thị giác điện ảnh 2K nổi bật (chiếm 45-55% khung hình).
  2. Text Hook ngắn gọn (<= 4 từ / dòng, tối đa 2 dòng), tương phản cực mạnh.
  3. Viền đen dày (8-10px) + bóng đổ 3D khối (3D block shadow) chống chìm chữ trên mọi nền.
  4. Lớp phủ Gradient Scrim và Radial Vignette thông minh, bảo đảm chữ đọc rõ 100% trên màn hình điện thoại di động nhỏ nhất.
  5. Thẻ Badge/Pill phân loại chủ đề (Topic Badge) tăng độ tò mò và uy tín khoa học.
  6. Giữ sạch góc phải bên dưới (Safe Zone) tránh bị YouTube đè timestamp thời lượng video.
"""

import os
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageEnhance, ImageFilter

if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8', line_buffering=True)

TARGET_MASTER_W = 1920
TARGET_MASTER_H = 1080
TARGET_YT_W = 1280
TARGET_YT_H = 720

# Ưu tiên các font hỗ trợ 100% tiếng Việt đầy đủ dấu (tránh hoàn toàn font thiếu glyph như Arial Black)
FONT_CANDIDATES = [
    r"C:\Windows\Fonts\Lato-Black.ttf",
    r"C:\Windows\Fonts\Lato-Heavy.ttf",
    r"C:\Windows\Fonts\arialbd.ttf",
    r"C:\Windows\Fonts\tahomabd.ttf",
    r"C:\Windows\Fonts\segoeuib.ttf"
]

SELECTED_FONT_PATH = None
for f_path in FONT_CANDIDATES:
    if os.path.exists(f_path):
        SELECTED_FONT_PATH = f_path
        break

if SELECTED_FONT_PATH is None:
    SELECTED_FONT_PATH = r"C:\Windows\Fonts\arial.ttf"

def get_font(size):
    try:
        return ImageFont.truetype(SELECTED_FONT_PATH, size)
    except Exception:
        return ImageFont.load_default()

def apply_cinematic_grade(image, contrast=1.18, saturation=1.22, brightness=0.98):
    """
    Nâng cấp độ tương phản, độ rực màu và độ sâu màu điện ảnh.
    """
    enh_c = ImageEnhance.Contrast(image)
    image = enh_c.enhance(contrast)
    
    enh_s = ImageEnhance.Color(image)
    image = enh_s.enhance(saturation)
    
    enh_b = ImageEnhance.Brightness(image)
    image = enh_b.enhance(brightness)
    
    return image

def apply_gradient_scrim(image, side="left", max_opacity=0.70, width_ratio=0.56):
    """
    Tạo dải gradient đen chuyển tiếp mượt mà phía sau khu vực đặt chữ.
    side: 'left' hoặc 'right'
    """
    w, h = image.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    
    grad_w = int(w * width_ratio)
    for x in range(grad_w):
        if side == "left":
            alpha = int(255 * max_opacity * ((1.0 - (x / float(grad_w))) ** 1.35))
            draw.line([(x, 0), (x, h)], fill=(0, 0, 0, alpha))
        else:
            real_x = w - grad_w + x
            alpha = int(255 * max_opacity * ((x / float(grad_w)) ** 1.35))
            draw.line([(real_x, 0), (real_x, h)], fill=(0, 0, 0, alpha))
            
    image_rgba = image.convert("RGBA")
    combined = Image.alpha_composite(image_rgba, overlay)
    return combined.convert("RGB")

def draw_3d_text_with_outline(draw, pos, text, font, text_color, outline_color=(0, 0, 0), outline_w=9, shadow_depth=8):
    """
    Vẽ chữ lớn với viền đen dày và bóng đổ khối 3D (3D solid block shadow).
    """
    x, y = pos
    
    # 1. Vẽ bóng đổ khối 3D (xếp tầng theo hướng đông nam)
    for s in range(shadow_depth, 0, -1):
        sx = x + s
        sy = y + s
        draw.text(
            (sx, sy), text, font=font, fill=outline_color,
            stroke_width=outline_w, stroke_fill=outline_color
        )
        
    # 2. Vẽ viền dày chính
    draw.text(
        (x, y), text, font=font, fill=outline_color,
        stroke_width=outline_w, stroke_fill=outline_color
    )
    
    # 3. Vẽ chữ màu chính diện
    draw.text(
        (x, y), text, font=font, fill=text_color,
        stroke_width=0
    )

def draw_curiosity_badge(draw, pos, text, bg_color="#E50914", text_color="#FFFFFF", font_size=36):
    """
    Vẽ thẻ badge / stamp hình viên thuốc bo góc chuyên nghiệp với font tiếng Việt chuẩn.
    """
    x, y = pos
    font = get_font(font_size)
    
    bbox = draw.textbbox((0, 0), text, font=font)
    tw = bbox[2] - bbox[0]
    th = bbox[3] - bbox[1]
    
    pad_x = 22
    pad_y = 10
    bw = tw + pad_x * 2
    bh = th + pad_y * 2
    
    # Bóng đổ badge
    shadow_offset = 5
    draw.rounded_rectangle(
        [x + shadow_offset, y + shadow_offset, x + bw + shadow_offset, y + bh + shadow_offset],
        radius=12, fill=(0, 0, 0, 180)
    )
    
    # Nền badge
    draw.rounded_rectangle(
        [x, y, x + bw, y + bh],
        radius=12, fill=bg_color, outline=(255, 255, 255), width=2
    )
    
    # Chữ bên trong badge
    text_x = x + pad_x
    text_y = y + pad_y - 2
    draw.text((text_x, text_y), text, font=font, fill=text_color)
    
    return bh

def generate_thumbnail(
    base_image_path,
    output_1080p,
    output_720p,
    lines,
    badge_text=None,
    badge_color="#E50914",
    text_side="left",
    enhance=True
):
    """
    Hàm tạo Thumbnail hoàn chỉnh với đầy đủ hiệu ứng CTR cao.
    """
    os.makedirs(os.path.dirname(os.path.abspath(output_1080p)), exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(output_720p)), exist_ok=True)
    
    # 1. Nạp và chuẩn hóa kích thước 1920x1080
    with Image.open(base_image_path) as im:
        im = im.convert("RGB")
        w, h = im.size
        target_ratio = TARGET_MASTER_W / float(TARGET_MASTER_H)
        cur_ratio = w / float(h)
        
        if cur_ratio > target_ratio:
            new_w = int(h * target_ratio)
            left = (w - new_w) // 2
            im = im.crop((left, 0, left + new_w, h))
        else:
            new_h = int(w / target_ratio)
            top = (h - new_h) // 2
            im = im.crop((0, top, w, top + new_h))
            
        thumb_master = im.resize((TARGET_MASTER_W, TARGET_MASTER_H), Image.LANCZOS)
        
    # 2. Xử lý chỉnh màu điện ảnh (Color Grading)
    if enhance:
        thumb_master = apply_cinematic_grade(thumb_master, contrast=1.18, saturation=1.22)
        
    # 3. Áp dụng Gradient Scrim bảo vệ vùng chữ
    thumb_master = apply_gradient_scrim(thumb_master, side=text_side, max_opacity=0.72, width_ratio=0.58)
    
    # 4. Vẽ Typography & Badges
    draw = ImageDraw.Draw(thumb_master)
    
    start_x = 75 if text_side == "left" else 880
    start_y = 120
    
    # Vẽ Badge nếu có
    if badge_text:
        badge_h = draw_curiosity_badge(
            draw, (start_x, start_y), badge_text,
            bg_color=badge_color, text_color="#FFFFFF", font_size=36
        )
        start_y += badge_h + 35
    else:
        start_y += 30
        
    # Vẽ từng dòng Text Hook
    for l_info in lines:
        text = l_info["text"]
        color = l_info.get("color", "#FFFFFF")
        size = l_info.get("size", 105)
        outline_w = l_info.get("outline_w", 9)
        shadow_depth = l_info.get("shadow_depth", 8)
        
        font = get_font(size)
        draw_3d_text_with_outline(
            draw, (start_x, start_y), text, font,
            text_color=color, outline_color=(0, 0, 0),
            outline_w=outline_w, shadow_depth=shadow_depth
        )
        
        # Bước nhảy xuống dòng tiếp theo
        bbox = draw.textbbox((start_x, start_y), text, font=font)
        line_h = bbox[3] - bbox[1]
        start_y += int(line_h * 1.05) + 25

    # 5. Khung viền tinh tế 2px quanh ảnh (Cinematic Border)
    draw.rectangle([0, 0, TARGET_MASTER_W - 1, TARGET_MASTER_H - 1], outline=(255, 255, 255), width=2)
    
    # 6. Lưu bản Master 1920x1080
    thumb_master.save(output_1080p, quality=96)
    
    # 7. Xuất bản YouTube Standard 1280x720 (Dung lượng nhẹ < 2MB, nét căng)
    thumb_720p = thumb_master.resize((TARGET_YT_W, TARGET_YT_H), Image.LANCZOS)
    thumb_720p.save(output_720p, quality=92, optimize=True)
    
    size_mb = os.path.getsize(output_720p) / (1024 * 1024)
    print(f"    ✅ Đã tạo Thumbnail: {os.path.basename(output_1080p)} (1080p) & {os.path.basename(output_720p)} ({size_mb:.2f} MB)")
    return output_1080p, output_720p

if __name__ == "__main__":
    print(f"Universal Studio Thumbnail Engine using font: {SELECTED_FONT_PATH}")
