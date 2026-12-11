# Hướng Dẫn Cài Đặt & Vận Hành Hệ Thống Universal AI Video Studio (Muse2API)

Tài liệu này hướng dẫn chi tiết từng bước từ lúc cài máy trắng cho đến khi xuất bản hoàn chỉnh các loại video (Phim tài liệu dài 16:9, YouTube Shorts 9:16, Hoạt hình 3D Kids) và chạy hàng loạt tự động với AI Agent.

---

## Phần 1. Yêu Cầu Hệ Thống

| Thành phần | Yêu cầu tối thiểu | Khuyến nghị |
| :--- | :--- | :--- |
| **Hệ điều hành** | Windows 10/11 (64-bit) hoặc Ubuntu Linux | Windows 11 (để chạy `studio_app` WebView2) |
| **Python** | Python `3.10` / `3.11` | Python `3.11` |
| **FFmpeg** | `ffmpeg` & `ffprobe` có trong `PATH` | Bản build đầy đủ `libx264`, `libmp3lame`, `aac`, `libass`, `loudnorm`, `sidechaincompress` |
| **Trình duyệt** | Google Chrome / Chromium (cho Muse2API CDP) | Google Chrome bản mới nhất |
| **GPU** | Không bắt buộc nếu dùng TTS API ngoài | NVIDIA RTX 3060 12GB+ với CUDA (để chạy VieNeu-TTS / OmniVoice cục bộ tốc độ cao) |

Kiểm tra nhanh trong Terminal:
```powershell
python --version
ffmpeg -version
ffprobe -version
```

---

## Phần 2. Cài Đặt Môi Trường & Thành Phần

### Bước 1: Clone repo & cài thư viện lõi
```bash
git clone https://github.com/caovatholeka/ai-video-studio-Muse.git
cd ai-video-studio-Muse

python -m venv .venv
# Windows PowerShell:
.\.venv\Scripts\Activate.ps1
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
pip install -r tools/muse2api/requirements.txt
```

### Bước 2: Cài đặt & khởi động Muse2API Gateway (`127.0.0.1:18610`)
`tools/muse2api/` đóng vai trò cầu nối API cục bộ điều khiển Muse.ai qua Chrome CDP và hỗ trợ xoay tua đa tài khoản song song.

1. Tạo file cấu hình `.env`:
   ```powershell
   cd tools\muse2api
   copy .env.example .env
   ```
2. Mở `tools\muse2api\.env` và chỉnh các dòng quan trọng:
   ```env
   MUSE2API_KEY=m2a_thay_bang_mat_khau_cua_ban
   MUSE2API_HOST=127.0.0.1
   MUSE2API_PORT=18610
   MUSE2API_CONCURRENCY=3
   # Trên Windows, trỏ tới đường dẫn Chrome nếu cần:
   MUSE2API_CHROMIUM=C:\Program Files\Google\Chrome\Application\chrome.exe
   MUSE2API_CDP_PORT=19210
   ```
3. Khởi động Server Muse2API (giữ cửa sổ terminal này chạy ngầm):
   ```powershell
   python -X utf8 -m uvicorn app:app --host 127.0.0.1 --port 18610
   ```
4. **Nạp tài khoản Muse.ai:**
   - Mở trình duyệt vào `http://127.0.0.1:18610/`.
   - Đăng nhập bằng API Key bạn vừa đặt trong `.env`.
   - Thêm 1 hoặc nhiều tài khoản Muse.ai (nhập Cookie phiên đăng nhập hoặc bấm Relogin). Hệ thống sẽ tự động xoay tua và **chạy song song đúng bằng số tài khoản đang hoạt động (`enabled=True`)**.
   - Nếu tất cả tài khoản đều chạm giới hạn ngày (`cooldown`), `MuseClient` sẽ tự động chuyển sang chế độ **Standby chờ** chứ không làm hỏng chuỗi video.

### Bước 3: Cài đặt hệ thống Giọng đọc TTS (GPU CUDA)

#### Tùy chọn A: VieNeu-TTS (Khuyên dùng cho tiếng Việt tài liệu)
Hệ thống mặc định tìm môi trường Python của VieNeu-TTS tại `tts/VieNeu-TTS/.venv/Scripts/python.exe` (có thể chỉnh trong `universal_studio/config.py` mục `TTS_CONFIG["venv_python"]`).
```powershell
mkdir tts
cd tts
git clone https://github.com/pnnbao97/VieNeu-TTS.git
cd VieNeu-TTS
python -m venv .venv
.\.venv\Scripts\Activate.ps1
# Cài đặt theo hướng dẫn của VieNeu-TTS (PyTorch CUDA + package vieneu)
pip install -e .
```
**Tính năng đặc biệt đã tích hợp sẵn trong `universal_studio/tts_generator.py`:**
- **Carrier-Gap Prefix (`synthesize_with_intact_onset`)**: Tự động chèn từ đệm `"Vâng, "` rồi cắt đúng khe lặng `50ms` trước phụ âm đầu, triệt tiêu hoàn toàn lỗi mất chữ cái đầu tiên (`C`, `V`, `N`, `T`...) của VieNeu-TTS v3 Turbo.
- **Broadcast Voice Chain**: Chuẩn hóa giọng đọc qua chuỗi filter FFmpeg (`adelay=40ms`, `highpass=65`, `lowpass=12500`, EQ ấm `220Hz +2.5dB`, giảm chói `3400Hz -1.5dB`, `acompressor`).
- **Hỗ trợ model LoRA riêng (`--backbone`)**:
  ```powershell
  tts\VieNeu-TTS\.venv\Scripts\python.exe -X utf8 universal_studio/tts_generator.py --project projects/<slug> --voice "TruongConLoRA_v2" --backbone my_voice_lora\truong_con_lora_v2\run_lora\merged
  ```

#### Tùy chọn B: OmniVoice Zero-Shot (Nhái giọng từ file mẫu 5–10s)
Nếu muốn clone giọng bất kỳ từ file `.wav` mẫu:
```powershell
tts\OmniVoice\.venv\Scripts\python.exe -X utf8 universal_studio/omnivoice_tts_generator.py `
  --project projects/<slug> `
  --ref-audio "duong_dan_toi_file_mau.wav" `
  --ref-text "Nội dung văn bản chính xác của file mẫu"
```

### Bước 4: Cài đặt Font chữ & Kho Nhạc nền
1. **Font chữ tiếng Việt**:
   - Đã đính kèm sẵn tại `universal_studio/fonts/Lato-Black.ttf`.
   - Khuyên cài thêm vào máy (`chuột phải -> Install` vào `C:\Windows\Fonts`) để Pillow và FFmpeg `libass` nhận diện ổn định nhất.
2. **Kho nhạc nền (`video-studio/public/music/`)**:
   - Chép các file nhạc `.mp3` không bản quyền của bạn vào thư mục `video-studio/public/music/`.
   - Đặt tiền tố tên file theo cảm xúc để `universal_studio/mixer.py` tự phân loại 4 hồi (`u-am-*`, `bi-an-*`, `cang-thang-*`, `trinh-tham-*`, `vien-tuong-*`, `hung-trang-*`, `yen-binh-*`, `chien-thang-*`, `giai-thich-*`, `bi-trang-*`).

---

## Phần 3. Thiết Lập Biến Môi Trường Trước Khi Chạy Pipeline

Mỗi khi mở Terminal mới để chạy bất kỳ Flow nào, hãy set `MUSE2API_KEY` trùng với key trong `tools/muse2api/.env`:
```powershell
$env:MUSE2API_KEY="m2a_thay_bang_mat_khau_cua_ban"
$env:MUSE2API_URL="http://127.0.0.1:18610"
```

---

## Phần 4. Hướng Dẫn Vận Hành Từng Flow

### Flow 1: Sản xuất Short Khoa Học `< 2 Phút` (`short_did_you_know_pipeline.py`)
Đây là pipeline tạo YouTube Shorts / TikTok / Reels chất lượng cao (tự động thu âm, sinh clip 9:16 hoặc 16:9, hòa âm Sidechain Ducking `-14 LUFS`, phụ đề Pop-in ASS tự tô vàng/cyan từ khóa, tạo Cover `< 250KB`, `.SRT`, SEO và **bảng kiểm định QC 16 khung hình**).

1. Tạo thư mục `projects/short_demo/` và đặt file `script.json` theo mẫu [examples/short_script_template.json](examples/short_script_template.json).
   - Lưu ý giữ tỷ lệ: 4 phân cảnh $\times$ ~340–370 ký tự/cảnh $\approx$ **70–78 giây** (mỗi cảnh tương ứng 2 clip 10s nối tiếp nhau).
   - Bắt buộc không dùng từ khóa gore/máu me hay thuật ngữ kích hoạt hình người (`anatomical`, `X-ray`, `ribcage`, `BBC Earth`...) trong prompt động vật.
2. Chạy lệnh dựng hoàn chỉnh A–Z:
   ```powershell
   # Chế độ tràn viền dọc toàn màn hình (Khuyên dùng cho Shorts giữ chân cao):
   python -X utf8 universal_studio/short_did_you_know_pipeline.py `
     --project projects/short_demo `
     --layout native_9x16 `
     --hook "CÁ MẬP SỐNG 400 NĂM?"

   # Hoặc chế độ khung 16:9 trên nền mờ chuyển động:
   python -X utf8 universal_studio/short_did_you_know_pipeline.py `
     --project projects/short_demo `
     --layout cinema_box `
     --hook "CÁ MẬP SỐNG 400 NĂM?"
   ```
3. **Kiểm tra chất lượng (QC) sau khi chạy:**
   - Mở `projects/short_demo/qc/contact_sheet.jpg`: Pipeline tự trích xuất **2 khung hình/clip tại giây `2.5s` và `7.5s`** (tổng 16 khung hình).
   - Nếu phát hiện clip nào bị lỗi hình ảnh (ví dụ có chữ tiếng Anh, watermark hoặc sai đối tượng):
     1. Sửa prompt của shot đó trong `script.json`.
     2. Xóa đúng file `videos/scene_XX_shot_Y.mp4`, `images/scene_XX_shot_Y_last_frame.jpg`, các file `.mp4`/`.jpg` trong `output/` và thư mục `qc/`.
     3. Chạy lại đúng lệnh trên — hệ thống tự bỏ qua các clip đã đạt và **chỉ sinh lại đúng clip vừa xóa**, sau đó dựng lại toàn bộ trong ~2 phút!
4. **Chạy hàng loạt nhiều Shorts:** Xem mẫu [examples/tts_batch_example.py](examples/tts_batch_example.py) (nạp GPU TTS 1 lần duy nhất cho cả 20 dự án), [examples/run_short_batch_example.py](examples/run_short_batch_example.py) (chạy theo lô `--start 1 --end 4`), và [examples/verify_shorts_example.py](examples/verify_shorts_example.py).

---

### Flow 2: Sản xuất Phim Tài Liệu Khoa Học Dài 16:9 (`pipeline.py`)
Dành cho video YouTube dài `3 – 15 phút` (mục tiêu chuẩn `10 – 12 phút`: 26–32 phân cảnh).

1. Tạo thư mục `projects/<slug>/{audio,videos,images,output}` và viết `script.json` theo mẫu [examples/docu_script_template.json](examples/docu_script_template.json).
2. **Bước 1 — Thu âm giọng đọc GPU:**
   ```powershell
   tts\VieNeu-TTS\.venv\Scripts\python.exe -X utf8 universal_studio/tts_generator.py --project projects/<slug> --voice "Thiện Minh"
   ```
3. **Bước 2 — (Tùy chọn) Kiểm định & tự sửa giọng đọc bằng Whisper:**
   ```powershell
   tts\VieNeu-TTS\.venv\Scripts\python.exe -X utf8 universal_studio/audio_qc_whisper.py --project projects/<slug> --voice "Thiện Minh" --fix
   ```
4. **Bước 3 — Tự động đồng bộ số Shot & sinh video AI nối tiếp (`N = ceil(dur/10)`):**
   ```powershell
   python -X utf8 universal_studio/n_shot_video_generator.py --project projects/<slug>
   ```
   *(Hoặc gọi `generate_project_videos('<slug>')` trong Python).*
5. **Bước 4 — Dựng Master 1080p Clean + Nhạc nền 4 hồi + `.SRT` + Tự trích Short 9:16:**
   ```powershell
   python -X utf8 universal_studio/pipeline.py --project projects/<slug>
   ```
6. **Bước 5 — Tạo Thumbnail 1080p & 720p (< 250KB):**
   ```powershell
   python -X utf8 -c "from universal_studio.thumbnail_engine import create_ab_thumbnails; create_ab_thumbnails('projects/<slug>', 'TIÊU ĐỀ A', 'TIÊU ĐỀ B')"
   ```

---

### Flow 3: Hoạt Hình 3D YouTube Kids Quốc Tế (`kids_pipeline.py`)
Dành cho kênh hoạt hình thiếu nhi quốc tế giữ nguyên âm thanh/tiếng cười/thoại tiếng Anh sinh trực tiếp từ video Muse + hỗ trợ `char_ref` & `Dual-Reference` chống biến hình nhân vật.

1. Chuẩn bị `projects/<episode_slug>/images/char_<ten>.jpg` (nhân vật chính/phụ) và `script.json` khai báo `"char_ref": "images/char_bobo.jpg"` ở `shot_0` (hệ thống tự chèn tag `[Character Reference]` để không bị dính khung hình tĩnh, từ `shot_1` trở đi tự động truyền `[prev_last_frame, char_ref]`).
2. Sinh toàn bộ video clip:
   ```powershell
   python -X utf8 universal_studio/n_shot_video_generator.py --project projects/<episode_slug>
   ```
3. Dựng phim Master 1080p + Short 9:16 + Thumbnail Kids không chữ + SEO tiếng Anh:
   ```powershell
   python -X utf8 universal_studio/kids_pipeline.py --project projects/<episode_slug>
   ```
   *(Có thể kết hợp `universal_studio/kids_bouncy_subtitles.py` nếu cần phụ đề nhún nhảy cho trẻ em).*

---

### Flow 4: Chạy Giao Diện Desktop Studio (`studio_app`)
```powershell
pip install pywebview
python -X utf8 studio_app/desktop_app.py
```

---

## Phần 5. Vận Hành Tự Động Với AI Agent

Repo đã tích hợp sẵn bộ quy tắc trong `AGENTS.md` và `GEMINI.md`. Khi làm việc với AI Agent (Antigravity, Claude Code, Codex, Cursor...), bạn chỉ cần đặt đúng đề bài, Agent sẽ tự thực hiện tuần tự từ nghiên cứu, viết kịch bản, thu âm, sinh video, dựng phim đến kiểm định QC.

**Ví dụ prompt cho AI Agent làm hàng loạt Short:**
```text
Dựa theo quy trình AGENTS.md, chạy pipeline short_did_you_know_pipeline.py (chế độ native_9x16, 65-85s/video)
cho danh sách đề tài sau, sau mỗi lô 4 video phải mở qc/contact_sheet.jpg kiểm tra cả mốc 2.5s và 7.5s,
nếu phát hiện cảnh sai giải phẫu/chữ/logo thì gen lại đúng clip đó rồi mới tiếp tục:
1. Cá mập Greenland sống 400 năm
2. Ếch gỗ đóng băng vẫn sống
...
```

---

## Phần 6. Khắc Phục Sự Cố Thường Gặp

| Lỗi gặp phải | Nguyên nhân & Cách xử lý |
| :--- | :--- |
| **`Muse2API Gateway chưa sẵn sàng tại 127.0.0.1:18610`** | Chưa khởi động server `uvicorn` hoặc đặt sai `MUSE2API_KEY`. Hãy chạy server ở `tools/muse2api/` và đặt lại biến môi trường `$env:MUSE2API_KEY`. |
| **Chữ trên Thumbnail/Video Short bị ô vuông `□`** | Font `Lato-Black.ttf` không hỗ trợ các ký tự emoji (`💡`, `🔔`). Luôn dùng text thuần tiếng Việt có dấu trên `--badge` và `--hook` (pipeline mặc định đã bỏ các emoji này). |
| **Cảnh động vật bị vẽ thành lồng ngực/tim người hoặc dính logo `BBC`** | Trong prompt có từ khóa `anatomical`, `X-ray`, `cutaway`, `BBC Earth`, `National Geographic`. Hãy mô tả thuần cảnh quay động vật tự nhiên và thêm hậu tố `no human body, no human organs, no text, no watermark`. |
| **Giọng VieNeu-TTS bị mất chữ cái đầu tiên** | Chưa dùng bản `tts_generator.py` mới hoặc FFmpeg dùng `silenceremove=start_periods=1`. Đảm bảo dùng `synthesize_with_intact_onset()` đã tích hợp sẵn trong `universal_studio/tts_generator.py`. |
| **Lỗi ASS subtitle khi đường dẫn chứa dấu cách/ổ `C:\`** | Đã được xử lý tự động trong `short_did_you_know_pipeline.py` (chạy FFmpeg với `cwd=temp_dir` và đường dẫn tương đối `short_subs.ass`). |
