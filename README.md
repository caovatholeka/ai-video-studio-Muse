# Universal AI Video Studio (Muse2API Flows)

Hệ thống tự động hóa sản xuất video bằng AI từ A–Z: **Kịch bản JSON $\to$ Thu âm giọng đọc GPU (VieNeu-TTS / OmniVoice) $\to$ Kiểm định âm thanh Whisper $\to$ Sinh video nối tiếp khung hình (Muse2API N-Shot Continuity) $\to$ Nhạc nền 4 hồi theo chủ đề + Sidechain Ducking (`-14 LUFS`) $\to$ Dựng Master 1080p / Short 9:16 + Phụ đề động ASS + Cover + SEO**.

---

## 1. Các Quy Trình (Flows) Có Trong Bộ Công Cụ

| Flow | File điều phối | Tỷ lệ & Định dạng | Đặc điểm nổi bật |
| :--- | :--- | :--- | :--- |
| **1. Phim tài liệu khoa học (10–15 phút)** | `universal_studio/pipeline.py` | `16:9` (`1920x1080`) + tự trích Short `9:16` | N-Shot Continuity ($N = \lceil \text{dur}/10 \rceil$), Clean Video 100% không chữ, `.SRT` rời, BGM 4 hồi theo chủ đề (`-14 LUFS`), tự động cắt trích Short (`shorts_engine.py`), tạo Thumbnail A/B (`thumbnail_engine.py`). |
| **2. Short Khoa học (< 2 phút)** | `universal_studio/short_did_you_know_pipeline.py` | `9:16` (`1080x1920`) `native_9x16` hoặc `cinema_box` | Kể chuyện 4 nhịp (*Hook $\to$ Cơ chế $\to$ Twist $\to$ Loop*), Dynamic Sidechain Ducking, phụ đề ASS Pop-in tự tô màu từ khóa/số liệu, bảng kiểm định thị giác **QC 16 khung hình (`2.5s` & `7.5s`)**, Cover `< 250KB`, SEO. |
| **3. Hoạt hình 3D YouTube Kids** | `universal_studio/kids_pipeline.py` | `16:9` (`1920x1080`) + Short `9:16` | Giữ nguyên âm thanh & thoại nhân vật gốc từ Muse, Micro-Fade `0.15s`, Dual-Reference chống biến hình nhân vật (`char_ref` + `last_frame`), Thumbnail không chữ + SEO tiếng Anh quốc tế. |
| **4. Giọng đọc GPU & Audio QC** | `universal_studio/tts_generator.py`, `omnivoice_tts_generator.py`, `audio_qc_whisper.py` | MP3 `48kHz` Broadcast Chain | **VieNeu-TTS** (kỹ thuật *Carrier-Gap Prefix* chống nuốt chữ cái đầu, hỗ trợ LoRA `--backbone`), **OmniVoice Zero-Shot** nhái giọng, và **Whisper QC** tự chấm WER/Similarity + thu lại cảnh lỗi (`--fix`). |
| **5. Giao diện Desktop Studio** | `studio_app/desktop_app.py` | Windows WebView2 + Local API | Điều khiển dự án, quản lý tiến trình và xem kết quả trực quan. |

---

## 2. Cấu Trúc Gói Mã Nguồn

```text
ai-video-studio-Muse/
├── AGENTS.md                         # Quy tắc vận hành tự động cho AI Agent
├── GEMINI.md                         # Bản sao quy tắc cho Gemini / Antigravity
├── README.md                         # Tổng quan hệ thống (file này)
├── HUONG_DAN_CAI_DAT_VA_VAN_HANH.md  # Hướng dẫn cài đặt & chạy chi tiết từ A-Z
├── requirements.txt                  # Thư viện Python lõi
├── universal_studio/                 # Toàn bộ 29 module xử lý lõi + font Lato-Black.ttf
│   ├── pipeline.py                   # Flow Phim tài liệu dài 16:9
│   ├── short_did_you_know_pipeline.py# Flow Short 9:16 (< 2 phút) + QC 16 khung hình
│   ├── kids_pipeline.py              # Flow Hoạt hình 3D Kids Quốc tế
│   ├── muse_client.py                # Client gọi Muse2API + Auto-Standby khi hết quota
│   ├── n_shot_video_generator.py     # N-Shot Continuity + Dual-Reference + Multi-thread
│   ├── tts_generator.py              # VieNeu-TTS GPU + Carrier-Gap chống mất âm đầu
│   ├── omnivoice_tts_generator.py    # OmniVoice Zero-Shot Voice Cloning GPU
│   ├── audio_qc_whisper.py           # Kiểm định & tự sửa giọng đọc bằng faster-whisper
│   ├── mixer.py                      # Tuyển nhạc nền 4 hồi theo chủ đề kịch bản
│   ├── renderer.py                   # Cân bằng thời lượng shot & nối scene FFmpeg
│   ├── shorts_engine.py              # Trích xuất Short 9:16 từ Video Master dài
│   ├── subtitle_engine.py            # Căn chỉnh phụ đề theo sóng âm Waveform VAD -> .SRT
│   ├── thumbnail_engine.py           # Tạo Thumbnail 1080p/720p < 250KB font Lato-Black
│   ├── kids_bouncy_subtitles.py      # Phụ đề nhún nhảy cho kênh Kids
│   └── fonts/Lato-Black.ttf          # Font tiếng Việt có dấu đầy đủ
├── tools/muse2api/                   # Gateway FastAPI điều khiển Muse.ai (bản sạch, không kèm cookie)
├── studio_app/                       # Desktop Launcher (pywebview + backend)
├── examples/                         # Kịch bản mẫu & script chạy hàng loạt (batch)
├── projects/                         # Nơi chứa các dự án tạo mới: projects/<slug>/
└── video-studio/public/music/        # Thư mục đặt kho nhạc nền MP3 (.mp3) của bạn
```

---

## 3. Khởi Chạy Nhanh (Quick Start)

Xem hướng dẫn chi tiết từng bước tại **[HUONG_DAN_CAI_DAT_VA_VAN_HANH.md](HUONG_DAN_CAI_DAT_VA_VAN_HANH.md)**. Tóm tắt 4 bước:

```bash
# 1. Cài Python packages & FFmpeg (có ffmpeg/ffprobe trong PATH)
pip install -r requirements.txt
pip install -r tools/muse2api/requirements.txt

# 2. Cấu hình & chạy Muse2API Gateway
cd tools/muse2api
cp .env.example .env          # Đặt MUSE2API_KEY=m2a_bi_mat_cua_ban
python -X utf8 -m uvicorn app:app --host 127.0.0.1 --port 18610
# Mở http://127.0.0.1:18610/ để nạp tài khoản/cookie Muse.ai của bạn

# 3. Đặt biến môi trường cùng API Key ở terminal chạy pipeline
set MUSE2API_KEY=m2a_bi_mat_cua_ban    # (Windows CMD) hoặc $env:MUSE2API_KEY="..." (PowerShell)

# 4. Chạy 1 dự án Short 9:16 mẫu
python -X utf8 universal_studio/short_did_you_know_pipeline.py --project projects/short_demo --layout native_9x16 --hook "CÁ MẬP SỐNG 400 NĂM?"
```

---

## 4. Lưu Ý Bảo Mật & Giấy Phép
- Bộ mã nguồn này **không đính kèm** file `.env`, tài khoản/cookie Muse.ai (`tools/muse2api/data/accounts.json`), bộ trọng số model TTS (`tts/`) hay kho nhạc nền (`video-studio/public/music/`).
- Tuân thủ điều khoản sử dụng dịch vụ Muse.ai và giấy phép của các mô hình TTS mã nguồn mở (VieNeu-TTS / OmniVoice).
