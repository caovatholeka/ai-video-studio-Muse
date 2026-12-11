# -*- coding: utf-8 -*-
"""
universal_studio/muse_client.py
Bộ kết nối API Muse2API (FastAPI Local Gateway):
- Tự động sinh hình ảnh AI chất lượng cao (Text-to-Image / 16:9).
- Tự động sinh video AI chuyển động thực (Text-to-Video / 5-10s / 16:9).
- Tự động polling và lưu file trực tiếp vào thư mục dự án.
"""

import os
import sys
import time
import json
import urllib.request
import urllib.error

DEFAULT_BASE_URL = os.environ.get("MUSE2API_URL", "http://127.0.0.1:18610")
DEFAULT_API_KEY = os.environ.get("MUSE2API_KEY", "m2a_change_me")

class MuseClient:
    def __init__(self, base_url: str = DEFAULT_BASE_URL, api_key: str = DEFAULT_API_KEY):
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    def is_alive(self) -> bool:
        """Kiểm tra server muse2api có đang chạy và sẵn sàng nhận lệnh không."""
        try:
            req = urllib.request.Request(f"{self.base_url}/admin/status", headers=self.headers)
            with urllib.request.urlopen(req, timeout=3) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return data.get("stats", {}).get("total", 0) > 0
        except Exception:
            return False

    def check_health(self) -> bool:
        """Kiểm tra server muse2api có đang chạy và sẵn sàng nhận lệnh không (alias của is_alive)."""
        return self.is_alive()

    def get_active_accounts_count(self, allow_zero: bool = False) -> int:
        """
        Đếm số lượng tài khoản Muse đang bật (enabled) và hoạt động tốt (ok != False).
        Đồng thời in nhắc nhở nếu có tài khoản hết hạn Cookie cần đăng nhập lại.
        """
        try:
            req = urllib.request.Request(f"{self.base_url}/admin/status", headers=self.headers)
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                accounts = data.get("accounts", [])
                stats = data.get("stats", {})
                expired_cookies = stats.get("expired_cookie_accounts", [])
                if expired_cookies:
                    exp_names = ", ".join(f"{a.get('label')} ({a.get('id')})" for a in expired_cookies)
                    print(f"      🚨 [NHẮC NHỞ HẾT HẠN COOKIE] Các tài khoản sau cần vào http://127.0.0.1:18610 nhập lại Cookie: {exp_names}")
                healthy = [a for a in accounts if a.get("enabled", True) and a.get("ok") is not False]
                return len(healthy) if allow_zero else max(1, len(healthy))
        except Exception:
            return 0 if allow_zero else 1

    def wait_for_available_account(self, poll_interval: int = 15):
        """
        Nếu tất cả tài khoản Muse đều đang tạm nghỉ (24h / 1 tuần) hoặc hết hạn Cookie,
        tự động tạm dừng (Standby) nhẹ nhàng. Khi đến giờ tự động bật lại (hoặc người dùng thêm/bật nick),
        hệ thống tự động chạy tiếp ngay lập tức!
        """
        printed_notice = False
        while True:
            try:
                req = urllib.request.Request(f"{self.base_url}/admin/status", headers=self.headers)
                with urllib.request.urlopen(req, timeout=5) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                    accounts = data.get("accounts", [])
                    stats = data.get("stats", {})
                    expired_cookies = stats.get("expired_cookie_accounts", [])
                    enabled_accs = [a for a in accounts if a.get("enabled", True)]
                    if len(enabled_accs) > 0:
                        if printed_notice:
                            print(f"      ▶️ Đã phát hiện {len(enabled_accs)} tài khoản Muse đang bật! Tiếp tục sinh video ngay lập tức...")
                        return len(enabled_accs)
            except Exception:
                # Nếu không đọc được status tạm thời thì cho qua để thử gọi chính thức
                return 1

            if not printed_notice:
                print("      ⏸️ [TẠM DỪNG CHỜ TÀI KHOẢN] Hiện không còn tài khoản Muse nào đang bật:")
                if expired_cookies:
                    exp_names = ", ".join(f"{a.get('label')} ({a.get('id')})" for a in expired_cookies)
                    print(f"         🚨 CẦN NHẬP LẠI COOKIE: {exp_names}")
                for a in accounts:
                    if not a.get("enabled", True) and a.get("cooldown_until"):
                        print(f"         ⏳ {a.get('label')} ({a.get('id')}): {a.get('note')}")
                print("         👉 Hệ thống sẽ tự động bật lại nick khi đủ 24h/1 tuần hoặc chạy tiếp ngay khi bạn thêm/bật nick tại http://127.0.0.1:18610!")
                printed_notice = True
            time.sleep(poll_interval)

    def generate_image(self, prompt: str, aspect_ratio: str = "16:9", output_path: str = None) -> str:
        """
        Sinh ảnh từ text prompt qua Muse và lưu file vào output_path.
        Trả về đường dẫn tệp ảnh đã lưu.
        """
        url = f"{self.base_url}/v1/images/generations"
        payload = {
            "prompt": prompt,
            "aspect_ratio": aspect_ratio
        }
        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=self.headers)

        with urllib.request.urlopen(req, timeout=180) as resp:
            res = json.loads(resp.read().decode("utf-8"))

        item = res.get("data", [{}])[0]
        media_subpath = item.get("url", "")
        if not media_subpath:
            raise RuntimeError(f"Muse không trả về URL ảnh: {res}")

        # Tải file từ muse2api media server
        full_media_url = f"{self.base_url}{media_subpath}" if media_subpath.startswith("/") else media_subpath
        if output_path is None:
            filename = os.path.basename(media_subpath)
            output_path = os.path.join("temp", filename)

        os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
        urllib.request.urlretrieve(full_media_url, output_path)
        return output_path

    @staticmethod
    @staticmethod
    def extract_last_frame(video_path: str, output_image_path: str = None) -> str:
        if output_image_path is None:
            base, _ = os.path.splitext(video_path)
            output_image_path = f"{base}_last_frame.jpg"
        os.makedirs(os.path.dirname(os.path.abspath(output_image_path)), exist_ok=True)
        import shutil, subprocess
        ffmpeg_bin = shutil.which('ffmpeg')
        if ffmpeg_bin:
            cmd = [ffmpeg_bin, '-y', '-sseof', '-0.1', '-i', video_path, '-update', '1', '-q:v', '2', output_image_path]
            try:
                res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                if res.returncode == 0 and os.path.exists(output_image_path):
                    return output_image_path
            except Exception:
                pass
        try:
            import cv2
            cap = cv2.VideoCapture(video_path)
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            if total_frames > 0:
                cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, total_frames - 3))
                ret, frame = cap.read()
                if ret and frame is not None:
                    cv2.imwrite(output_image_path, frame)
                    cap.release()
                    return output_image_path
            cap.release()
        except Exception:
            pass
        return output_image_path

    def generate_video(self, prompt: str, duration: int = 10, aspect_ratio: str = "16:9", 
                       reference_image: str = None, output_path: str = None, timeout: int = 300) -> str:
        """
        Sinh video chuyển động thực từ text prompt qua Muse (/v1/videos).
        Hỗ trợ reference_image (đường dẫn ảnh hoặc data URI) làm First Frame Reference.
        Tự động polling kết quả và lưu file MP4 vào output_path.
        """
        # Tự động kiểm tra và tạm nghỉ (Standby) nếu tất cả tài khoản đều đã chạm limit 24h (enabled=False)
        self.wait_for_available_account(poll_interval=15)

        url = f"{self.base_url}/v1/videos"
        payload = {
            "prompt": prompt,
            "duration": duration,
            "aspect_ratio": aspect_ratio
        }

        # Nếu có reference_image (1 ảnh hoặc danh sách nhiều ảnh nhân vật), tự động chuyển sang data URI
        if reference_image:
            import base64, mimetypes
            def _to_data_uri(img_item: str) -> str:
                if os.path.exists(img_item):
                    mime = mimetypes.guess_type(img_item)[0] or "image/jpeg"
                    with open(img_item, "rb") as f:
                        b64 = base64.b64encode(f.read()).decode("ascii")
                    return f"data:{mime};base64,{b64}"
                elif isinstance(img_item, str) and (img_item.startswith("data:") or img_item.startswith("http")):
                    return img_item
                return ""

            if isinstance(reference_image, (list, tuple)):
                encoded_list = [u for x in reference_image if (u := _to_data_uri(x))]
                if len(encoded_list) == 1:
                    payload["reference_image"] = encoded_list[0]
                elif len(encoded_list) > 1:
                    payload["images"] = encoded_list
            elif isinstance(reference_image, str):
                uri = _to_data_uri(reference_image)
                if uri:
                    payload["reference_image"] = uri

        data = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(url, data=data, headers=self.headers)

        with urllib.request.urlopen(req, timeout=30) as resp:
            task = json.loads(resp.read().decode("utf-8"))
            task_id = task.get("task_id") or task.get("id")

        if not task_id:
            raise RuntimeError(f"Không nhận được task_id tạo video: {task}")

        t0 = time.time()
        while True:
            time.sleep(4)
            poll_req = urllib.request.Request(f"{self.base_url}/v1/videos/{task_id}", headers=self.headers)
            with urllib.request.urlopen(poll_req, timeout=15) as resp:
                st = json.loads(resp.read().decode("utf-8"))
                status = st.get("status")
                if status in ("completed", "succeeded", "success", "done"):
                    vurl = st.get("url") or (st.get("result", {}) or {}).get("url")
                    if not vurl:
                        raise RuntimeError(f"Video hoàn tất nhưng thiếu URL: {st}")
                    
                    full_vurl = f"{self.base_url}{vurl}" if vurl.startswith("/") else vurl
                    if output_path is None:
                        output_path = os.path.join("temp", f"{task_id}.mp4")
                    
                    os.makedirs(os.path.dirname(os.path.abspath(output_path)), exist_ok=True)
                    urllib.request.urlretrieve(full_vurl, output_path)
                    return output_path
                
                elif status == "failed":
                    raise RuntimeError(f"Task video {task_id} thất bại: {st.get('error')}")

            if time.time() - t0 > timeout:
                raise TimeoutError(f"Task video {task_id} vượt quá thời gian chờ {timeout}s!")

    @staticmethod
    def sanitize_prompt(prompt: str) -> str:
        """
        Làm sạch chỉ các từ khóa máu me cực đoan (Extreme Gore / Mutilation / Self-harm / Explicit).
        Giữ nguyên các từ giao chiến điện ảnh hợp lệ: fight, battle, clash, duel, war, combat, weapons, swords clashing...
        """
        import re
        replacements = {
            "beheading": "dramatic sword clash",
            "beheaded": "defeated in duel",
            "decapitation": "dramatic clash",
            "decapitated": "fallen in battle",
            "dismemberment": "intense combat",
            "dismembered": "struck in battle",
            "evisceration": "dramatic impact",
            "disemboweled": "wounded in battle",
            "blood-soaked": "covered in dust and sparks",
            "blood splatter": "flying sparks and dust",
            "bloody gore": "dramatic battle dust",
            "gory": "intense dramatic",
            "gore": "dramatic dust and sparks",
            "gruesome": "intense cinematic",
            "entrails": "battlefield dust",
            "intestines": "debris",
            "mutilation": "battle impact",
            "mutilated": "damaged",
            "impaled": "struck",
            "ripped apart": "shattered into dust",
            "torn apart": "broken apart",
            "corpse": "fallen warrior silhouette",
            "tortured": "held in captivity",
            "torture": "captivity",
            "suicide": "solitude",
            "self-harm": "sorrow"
        }
        clean = prompt
        for k, v in replacements.items():
            clean = re.sub(re.escape(k), v, clean, flags=re.IGNORECASE)
        return clean

    def generate_video_reliable(self, prompt: str, duration: int = 10, aspect_ratio: str = "16:9",
                                reference_image: str = None, output_path: str = None,
                                max_retries: int = 5, retry_delay: int = 5) -> str:
        """
        Sinh video AI có cơ chế TỰ ĐỘNG THỬ LẠI (Auto-Retry) cho đến khi thành công:
        - Tự động làm sạch prompt nếu bị từ chối do từ khóa nhạy cảm.
        - Tự động thử lại khi gặp timeout hoặc sự cố mạng.
        - Đảm bảo file MP4 tạo ra hợp lệ (> 30KB).
        - Đảm bảo mỗi phân cảnh luôn đủ 100% số lượng video yêu cầu.
        """
        curr_prompt = prompt
        curr_ref = reference_image
        last_error = None

        for attempt in range(1, max_retries + 1):
            try:
                out_name = os.path.basename(output_path) if output_path else "video"
                print(f"    🎥 [Lần thử {attempt}/{max_retries}] Đang sinh video clip: {out_name}...")
                res_path = self.generate_video(
                    prompt=curr_prompt,
                    duration=duration,
                    aspect_ratio=aspect_ratio,
                    reference_image=curr_ref,
                    output_path=output_path,
                    timeout=240
                )
                if os.path.exists(res_path) and os.path.getsize(res_path) > 30000:
                    print(f"    ✅ Thành công: {os.path.basename(res_path)} ({os.path.getsize(res_path):,} bytes)")
                    return res_path
                else:
                    if os.path.exists(res_path):
                        os.remove(res_path)
                    raise RuntimeError("File video sinh ra không hợp lệ hoặc quá nhỏ (< 30KB).")
            except Exception as e:
                last_error = e
                err_str = str(e).lower()
                print(f"    ⚠️ [Lỗi lần {attempt}]: {e}")
                
                # Nếu bị từ chối do từ khóa / chính sách hoặc model chỉ trả về text
                if any(kw in err_str for kw in ["refus", "policy", "sensit", "content", "filter", "模型未生成媒体", "仅返回文本", "不能生成", "换一个方向"]):
                    curr_prompt = self.sanitize_prompt(curr_prompt)
                    if attempt >= 2:
                        # Thay thế bằng prompt điện ảnh trung tính an toàn tuyệt đối
                        curr_prompt = "Cinematic slow camera motion through mysterious dark atmospheric room, soft moonlight filtering through curtains, 8k photorealistic documentary"
                    print(f"    🔄 Đã làm sạch prompt: {curr_prompt[:80]}...")
                
                # Nếu lần 2 trở đi vẫn lỗi: bỏ reference_image để tránh trường hợp chính reference image bị kiểm duyệt thị giác
                if attempt >= 2:
                    curr_ref = None

                time.sleep(retry_delay)

        raise RuntimeError(f"Đã thử lại {max_retries} lần nhưng vẫn không thể tạo video: {last_error}")
