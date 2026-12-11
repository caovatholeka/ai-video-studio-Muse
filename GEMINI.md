# HỆ THỐNG QUY TẮC STUDIO SẢN XUẤT VIDEO TÀI LIỆU KHOA HỌC (ALWAYS ACTIVE)

> **MỤC TIÊU CỐT LÕI:** 
> Workspace này là một **Studio Tự Động Hóa Sản Xuất Video Tài Liệu Khoa Học Chuẩn Studio**.
> Khi người dùng gửi một đề tài mới hoặc danh sách nhiều đề tài, Agent **KHÔNG ĐƯỢC chỉ trả lời văn bản thông thường**, mà phải **TỰ ĐỘNG KHỞI ĐỘNG VÀ THỰC THI QUY TRÌNH SẢN XUẤT TỰ ĐỘNG HOÀN TOÀN** tuần tự từ A-Z cho từng đề tài.

---

## 1. CÁC TÀI LIỆU VÀ CÔNG CỤ CỐT LÕI TRONG WORKSPACE
- `universal_studio/muse_client.py`: Client gọi API Muse2API (cổng 18610) sinh video clip 16:9, trích xuất Last Frame và hỗ trợ First Frame Reference (`reference_image`).
- `tools/muse2api/`: Gateway FastAPI kết nối trực tiếp với Muse.ai, hỗ trợ đa tài khoản xoay tua ngầm không cần mở trình duyệt.
- `universal_studio/pipeline.py`: Pipeline dựng phim Master 1080p Clean (không HUD, không hardcode phụ đề), hỗ trợ phân bổ Multi-Shot thông minh, audio ducking (-16dB), xuất kèm phụ đề rời `.SRT` và tự động trích xuất video **YouTube Short 9:16 (`_short_9x16.mp4`)**.
- `universal_studio/shorts_engine.py`: Engine tự động trích xuất các phân cảnh đỉnh cao (Hook + Twist/Cao trào, 35s – 56s) từ Video Master để dựng thành YouTube Short dọc 1080x1920 (Nền Blurred Motion + Khung chính Cinema + Top Hook Banner `Lato-Black.ttf` + Phụ đề động vùng dưới + CTA dẫn sang video chính, tốn 0 token Muse).
- `universal_studio/thumbnail_engine.py`: Bộ sinh thumbnail YouTube 1080p và 720p (< 250KB) bằng khung hình AI thật và font `Lato-Black.ttf`.
- `universal_studio/tts_generator.py` & `omnivoice_tts_generator.py`: Thu âm thuyết minh GPU CUDA (VieNeu-TTS với kỹ thuật Carrier-Gap Prefix chống mất âm đầu + OmniVoice Zero-Shot), chuẩn hóa Broadcast Voice Chain.
- `universal_studio/audio_qc_whisper.py`: Kiểm định giọng đọc bằng faster-whisper + phân tích sóng âm, tự động thu âm lại các cảnh lỗi (`--fix`).
- `universal_studio/short_did_you_know_pipeline.py`: Pipeline chuyên biệt sản xuất Short 9:16 (< 2 phút), hỗ trợ `native_9x16` / `cinema_box`, Sidechain Compression Ducking, phụ đề động ASS tô màu từ khóa và bảng kiểm định QC 16 khung hình (`2.5s` & `7.5s`).
- `tts/VieNeu-TTS/.venv/Scripts/python.exe`: Môi trường Python GPU CUDA chạy mô hình giọng đọc tài liệu `Thiện Minh`.
- `video-studio/public/music/`: Kho nhạc nền bản quyền 88 track phân loại theo cảm xúc (u ám, căng thẳng, trinh thám, viễn tưởng).

---

## 2. QUY TRÌNH THỰC THI CHUẨN ĐIỆN ẢNH (DYNAMIC MULTI-SHOT CONTINUITY)

### BƯỚC 1: Khởi tạo Cấu trúc Dự án
Tạo thư mục `projects/<project_slug>/` gồm:
- `audio/`: Chứa các file giọng đọc MP3 từng scene.
- `videos/`: Chứa các video clip MP4 sinh từ Muse2API.
- `images/`: Chứa các frame trích xuất và ảnh fallback nếu có.
- `output/`: Chứa video master 1080p, phụ đề .SRT, thumbnail và file SEO.

### BƯỚC 2: Xây dựng Kịch bản Đa Shot theo Thời lượng Mục tiêu (`script.json`)
- **Ma trận Quy mô Phân cảnh (Dynamic Pacing Matrix)**:
  - **3 – 5 phút**: 12 – 16 Scenes (~4.500 – 7.000 ký tự thuyết minh, ~24 – 32 video clips).
  - **6 – 9 phút**: 18 – 24 Scenes (~8.000 – 12.000 ký tự thuyết minh, ~36 – 48 video clips).
  - **10 – 12 phút (Chuẩn Phim Dài - User Target)**: **26 – 32 Scenes** (~13.000 – 16.000 ký tự thuyết minh, **52 – 64 video clips**).
  - **12 – 15 phút (Đại tài liệu vĩ mô)**: **32 – 38 Scenes** (~16.000 – 20.000 ký tự thuyết minh, **64 – 76 video clips**).
- **Quy tắc N-Shot Continuity theo Thời lượng Phân cảnh (Bội số 10s)**:
  - Số video clips cần sinh cho 1 scene: $N = \lceil \text{Thời lượng Scene} / 10 \rceil$.
    - Audio $\le 10$s: **1 Video** (`shot_0.mp4`).
    - Audio $10.1$s – $20$s: **2 Videos** (`shot_0.mp4`, `shot_1.mp4`).
    - Audio $20.1$s – $30$s: **3 Videos** (`shot_0.mp4`, `shot_1.mp4`, `shot_2.mp4`).
    - Audio $30.1$s – $40$s: **4 Videos** (`shot_0.mp4`, `shot_1.mp4`, `shot_2.mp4`, `shot_3.mp4`).
  - **TUYỆT ĐỐI KHÔNG GIỚI HẠN Ở 2 VIDEO RỒI LẶP LẠI**: Cứ thuyết minh dài quá 10s, 20s, 30s... thì BẮT BUỘC sinh số video bằng đúng số lần 10s tương ứng để phủ kín toàn bộ câu chuyện mà không bị lặp lại bất kỳ khung hình nào.
  - **Chuỗi Tiếp nối Khung hình (Chained Continuity)**:
    - `shot_0` (10s): Góc đại cảnh / Thiết lập bối cảnh tổng thể (Establishing Shot). Tên asset bắt buộc: `scene_XX_shot_0.mp4`.
    - `shot_1` (10s): Lấy Last Frame của `shot_0` làm First Frame (`reference_image`). Tên asset: `scene_XX_shot_1.mp4`.
    - `shot_2` (10s): Lấy Last Frame của `shot_1` làm First Frame (`reference_image`). Tên asset: `scene_XX_shot_2.mp4`.
    - `shot_k` (10s): Lấy Last Frame của `shot_{k-1}` làm First Frame (`reference_image`). Tên asset: `scene_XX_shot_k.mp4`.
  - **TUYỆT ĐỐI KHÔNG** đặt đuôi `.jpg` cho shot trong `script.json`. 100% asset định danh là `.mp4`.
- **QUY TẮC BẮT BUỘC VỀ THỜI LƯỢNG**: Khi người dùng yêu cầu thời lượng (ví dụ: "thời lượng 10 - 12 phút" hoặc "12 phút"), Agent **TUYỆT ĐỐI KHÔNG ĐƯỢC chỉ tạo 10 – 12 phân cảnh** (vì 12 phân cảnh chỉ dài 3 – 4 phút). Agent **BẮT BUỘC phải tạo đủ 26 – 32 Phân cảnh** (13.000 – 16.000 ký tự) để thời lượng giọng đọc VieNeu-TTS đạt trọn vẹn 10 – 12 phút!

### BƯỚC 3: Thu âm Thuyết minh bằng VieNeu-TTS (CUDA GPU) & Chuẩn hóa Giọng đọc YouTube
- Chạy qua: `& "c:\Users\Admin\Documents\New folder\tts\VieNeu-TTS\.venv\Scripts\python.exe" -X utf8 <script_tts>.py`.
- Giọng đọc: `Thiện Minh` (Nam · Bắc · Giọng đọc phim tài liệu khoa học).
- **Chuẩn Mastering Giọng đọc (Broadcast Voice Chain)**:
  - Áp dụng chuỗi filter FFmpeg: `highpass=f=65` (lọc ù trầm), `lowpass=f=12500` (khử chói rít), `equalizer=f=220:t=q:w=1.2:g=2.5` (làm ấm giọng nam trầm), `equalizer=f=3400:t=q:w=1.5:g=-1.5` (giảm gắt dải trung cao), `acompressor=threshold=-18dB:ratio=2.8`, lưu vào `audio/scene_XX.mp3`.
  - **Nhịp nghỉ tự nhiên giữa các phân cảnh (`scene_pause_s = 1.25s`)**: Giữa mỗi phân cảnh, giọng thuyết minh tự động nghỉ `1.25s` (`apad=pad_dur=1.250`) trong khi hình ảnh video và nhạc nền vẫn tiếp diễn mượt mà.

### BƯỚC 4: Tuyển chọn Nhạc nền Đa tầng Theo Chủ đề (Topic-Aware Curated Soundtrack)
- Tự động phân tích chủ đề kịch bản (`detect_project_topic_profile` trong `universal_studio/mixer.py`: *Cổ sinh vật/Sinh học, Tâm lý/Triết học, Vũ trụ/Đa vũ trụ, Bí ẩn/Điều tra, Lịch sử/Văn hóa Á Đông*) để tuyển chọn 4 track thực tế từ kho 88 bản nhạc `video-studio/public/music` theo 4 hồi cảm xúc (Hồi 1: Mở đầu $\to$ Hồi 2: Khám phá $\to$ Hồi 3: Cao trào/Twist $\to$ Hồi 4: Vĩ thanh).
- Nối crossfade `3500ms` bằng `pydub` (48kHz, Stereo 2 kênh) và xuất ra `projects/<project_slug>/bgm_ambient.wav`.

### BƯỚC 5: Tự động Sinh Video Clip AI (Multi-Shot Continuity & Retry Until Complete)
- ⛔ **ĐIỀU CẤM SỐ 1**: **TUYỆT ĐỐI KHÔNG ĐƯỢC tự ý phân loại "hero shot" hay đi đường tắt để sinh ảnh tĩnh (`generate_image`) thay cho video**. 100% tất cả các Shot bắt buộc phải gọi `client.generate_video()` (hoặc `client.generate_video_reliable()`) để tạo clip MP4 chuyển động thực tế.
- ⛔ **ĐIỀU CẤM SỐ 2**: **TUYỆT ĐỐI KHÔNG ĐƯỢC CHÈN ẢNH GIẢI THÍCH / SƠ ĐỒ 2K VÀO VIDEO**.
  - Nghiêm cấm tạo hoặc chèn bất kỳ slide/ảnh sơ đồ tĩnh 2K nào (như diagram, infographic, flowchart, anatomy slide, PIL/Matplotlib drawing).
  - 100% tất cả các phân cảnh trong video từ đầu đến cuối bắt buộc phải là **Video Clip AI chuyển động thực tế (1080p MP4)**.
  - Khi phân cảnh cần minh họa cơ chế khoa học, giải phẫu sinh học, dữ liệu hay nguyên lý kỹ thuật: Bắt buộc mô tả prompt cho Muse sinh **video animation 3D điện ảnh (Cinematic 3D scientific visualization / anatomical CGI motion video)**, tuyệt đối không được dùng ảnh sơ đồ 2K tĩnh!
- 🔁 **CƠ CHẾ RETRY BẮT BUỘC ĐẾN KHI ĐỦ 100% VIDEO CHO MỖI SCENE & QUY TẮC VIẾT PROMPT AN TOÀN**:
  - **Được phép dùng thoải mái các từ giao chiến điện ảnh (Cinematic Action/Battle)**: `fight, battle, clash, duel, war, combat, epic battle, cinematic fight, dramatic clash, two warriors clashing swords, two armies facing off, dust, sparks, explosion, dramatic lighting, 8k`. Không cần tự kiểm duyệt quá khắt khe các cảnh chiến trận lịch sử hay va chạm vũ trụ.
  - **Chỉ tránh nhóm từ máu me cực đoan / nhạy cảm tuyệt đối (Extreme Gore / NSFW / Self-harm)**: `beheading, decapitation, dismemberment, evisceration, gore, gory, gruesome, blood-soaked, blood splatter, entrails, intestines, mutilation, torture, impaled, ripped apart, corpse close-up, suicide, self-harm, nude, pornographic` và tránh ghép tên người thật đang sống vào cảnh đánh nhau/làm nhục.
  - Nếu bất kỳ video nào bị lỗi hoặc từ chối: Hệ thống tự động chọn phương án đề xuất của Muse trên trình duyệt hoặc tự động Retry đến khi sinh thành công file `.mp4` hợp lệ (> 30KB).
  - **TUYỆT ĐỐI KHÔNG ĐƯỢC BỎ QUA**: Không được bỏ qua video bị lỗi rồi render thiếu hoặc cho lặp lại video cũ. Bắt buộc làm lại liên tục cho đến khi **ĐỦ 100% SỐ LƯỢNG VIDEO CỦA PHÂN CẢNH ĐÓ** mới được chuyển sang phân cảnh tiếp theo!
- **Chuỗi Tiếp nối N-Shot & Chạy Song Song Đa Tài Khoản (Multi-Account Parallel Continuity)**:
  - **BẮT BUỘC TỰ ĐỘNG CO GIÃN SỐ LUỒNG THEO SỐ TÀI KHOẢN (`ThreadPoolExecutor`)**: Khi sinh video, Agent **BẮT BUỘC** phải dùng `ThreadPoolExecutor(max_workers=max(1, client.get_active_accounts_count()))` (hoặc gọi `universal_studio/n_shot_video_generator.py`) để tự động chạy song song theo đúng số lượng tài khoản Muse đang hoạt động (1 acc chạy 1 luồng tuần tự, 2 acc chạy 2 luồng song song, N acc chạy N luồng song song). **TUYỆT ĐỐI KHÔNG** dùng vòng lặp `for` cứng khiến có nhiều tài khoản mà chỉ gọi 1 tài khoản!
  - Trong nội bộ mỗi Scene, các shot vẫn chạy tuần tự nối tiếp nhau:
    - `shot_0`: Gọi `client.generate_video(prompt_0, duration=10, aspect_ratio="16:9")`.
    - `shot_k` ($k \ge 1$): Dùng FFmpeg trích xuất khung hình cuối cùng của `shot_{k-1}` (`MuseClient.extract_last_frame`), gửi làm `reference_image` cho `shot_k` để Muse lấy làm **Khung hình khởi đầu (First Frame)**.
    - Video tiếp nối mượt mà từ video trước, **100% không bị lặp lại một khung hình nào**.

### BƯỚC 6: Dựng Phim Master & Tự động Xuất YouTube Short 9:16 (Universal Master Pipeline)
- Chạy `python -X utf8 universal_studio/pipeline.py --project projects/<project_slug>`.
- Phân bổ thời lượng thông minh Multi-Shot: Các shot từ `0` đến `N-2` chơi trọn 10.0s, Shot cuối cùng chơi đúng phần dư (`audio_dur - (N-1)*10.0s`).
- **Tiêu chuẩn Âm thanh Master Chuẩn YouTube Broadcast (`-14 LUFS`)**:
  - Tách bỏ hoàn toàn âm thanh gốc của video Muse (`-an`).
  - Hòa âm nhạc nền BGM ducking ở mức `-16dB` (`bgm_volume = 0.30`), Fade-in `3.0s` đầu phim và Fade-out `4.0s` cuối phim, giữ nguyên âm lượng giọng đọc gốc (`amix=normalize=0`).
  - Chuẩn hóa độ lớn âm thanh tổng thể theo tiêu chuẩn phát sóng YouTube: **Integrated Loudness `-14 LUFS`**, **True Peak `-1.0 dBTP`**, **LRA `11 LU`** (`loudnorm=I=-14:TP=-1.0:LRA=11`), định dạng xuất **AAC-LC, 48.000 Hz, Stereo 2.0, Bitrate 256 kbps**.
- Xuất video master 1080p Clean 100% không HUD, kèm file phụ đề rời `.SRT`.
- **Tự động xuất YouTube Short 9:16 (`<slug>_short_9x16.mp4` + `<slug>_short_subtitles.srt`)**: Pipeline tự động gọi `shorts_engine.generate_short_from_master()` để trích xuất phân cảnh Mở đầu (Hook) + Cao trào (Twist) dài 35s – 56s, dựng khung dọc 1080x1920 với nền Blurred Motion, Top Hook Banner, phụ đề động ở vùng mờ bên dưới và CTA dẫn người xem sang video chính.
- Tự động dọn dẹp sạch toàn bộ thư mục tạm `temp_render`, `temp_short` và các frame trích xuất `*_last_frame.jpg`.

### BƯỚC 7: Thiết kế Thumbnail Chuẩn Font Tiếng Việt & Viết Mô tả SEO
- Chạy `universal_studio/thumbnail_engine.py` trích xuất frame AI đẹp nhất.
- Dùng font `Lato-Black.ttf` (Unicode tiếng Việt có dấu đầy đủ), viền đen 9px + bóng đổ 3D.
- Xuất Thumbnail A & B chuẩn 1080p và 720p (< 250KB).
- Cung cấp mô tả YouTube chuẩn SEO kèm Timestamps (Mục lục thời gian) khớp từng giây.

---

## 3. QUY TRÌNH HÀNG ĐỢI NHIỀU VIDEO (BATCH PRODUCTION QUEUE)
Khi người dùng yêu cầu làm nhiều video cùng lúc (ví dụ: 3 video trong 1 phiên):
- Agent tự động nạp danh sách vào vòng lặp sản xuất tự động.
- Sản xuất tuần tự: Video 1 hoàn tất $\to$ Tự động chuyển Video 2 $\to$ Tự động chuyển Video 3.
- Không dừng lại hỏi xác nhận giữa chừng, không dừng lại khi màn hình tắt.
- Báo cáo kết quả tổng kết sau khi toàn bộ danh sách đã được xuất bản hoàn tất.


---

## 4. QUY TRÌNH NHÁNH 2: SẢN XUẤT HOẠT HÌNH 3D YOUTUBE KIDS QUỐC TẾ (`universal_studio/kids_pipeline.py`)
Khi người dùng yêu cầu làm video cho **kênh YouTube Kids / Hoạt hình thiếu nhi hướng tới view ngoại (Global 3D Kids Animation with Character Dialogue)**:

1. **PHÂN BIỆT RÕ 2 CHẾ ĐỘ THAM CHIẾU HÌNH ẢNH (TRÁNH LỖI DÍNH STARTFRAME)**:
   - **Chế độ 1: Tham chiếu tạo hình nhân vật (`char_ref` tại `shot_0` hoặc shot đổi cảnh)**:
     + Khi gắn `"char_ref": "images/char_*.jpg"` cho `shot_0`, hệ thống tự động gán tag `[Character Reference]`. Muse sẽ hiểu đây là ảnh hồ sơ thiết kế nhân vật (Character Sheet) và **TUYỆT ĐỐI KHÔNG dùng làm khung hình tĩnh đầu tiên (DO NOT use as static first frame)**, mà tự do khởi tạo góc máy, tư thế và bố cục mới sinh động theo prompt!
   - **Chế độ 2: Tiếp nối chuyển động điện ảnh (`shot_k` với $k \ge 1$)**:
     + Hệ thống tự động trích xuất Last Frame của `shot_{k-1}` làm First Frame Start Frame chuẩn để video tiếp nối liền mạch 100%.

2. **KỊCH BẢN CÓ THOẠI NHÂN VẬT ĐÁNG YÊU (CHARACTER DIALOGUES)**:
   - Hoạt hình thiếu nhi quốc tế cần có **thoại ngắn của nhân vật (Catchy Short English Phrases)** kết hợp biểu cảm cơ thể và hiệu ứng âm thanh hoạt hình ngộ nghĩnh (ví dụ: *"Wow, look at that giant apple!", "Oh no! Watch out!", "Yay, we did it!", "Yummy yummy!", "Hello my friend!"*).
   - Trong mỗi prompt video gửi Muse, mô tả rõ khẩu hình nói và giọng điệu của nhân vật (`Character Bobo cheerfully moving lips and shouting: "Wow, look!" in a cute high-pitched baby voice, matching cartoon mouth movement, accompanied by playful boing sound effects and giggles`).
   - Nếu có file audio thoại nhân vật bổ sung trong `audio/`, `kids_pipeline.py` sẽ tự động hòa âm (`amix`) mượt mà đè lên âm thanh nền của video Muse.

3. **QUYỀN TỰ CHỦ CỦA ĐẠO DIỄN BIÊN KỊCH VỀ BỐ CỤC PHÂN CẢNH (DIRECTOR AUTONOMY & DYNAMIC SPATIAL ACTS)**:
   - **Tuyệt đối KHÔNG fix cứng máy móc con số 5 cảnh**: Đạo diễn kiêm Biên kịch của tập phim toàn quyền quyết định bố cục tập phim (gồm những diễn biến gì, xảy ra trong bao lâu, nhịp phim nhanh hay chậm) để từ đó tự đưa ra quyết định số lượng phân cảnh tối ưu (có thể là 3, 4, 5 hoặc 6 phân cảnh tùy theo cốt truyện).
   - **Nguyên tắc cốt lõi: Độ sâu không gian (Spatial Depth & Non-fragmentation)**:
     + Dù là bao nhiêu cảnh, mỗi phân cảnh tại một địa điểm xác định phải kéo dài đủ lâu (thường từ **30s – 70s, tương đương 3 – 7 shots liên hoàn**) để nhân vật tương tác sâu sắc, giải quyết tình huống trọn vẹn, tuyệt đối không nhảy cảnh vụn vặt 10s đổi một phông nền.
     + Đạo diễn tự quyết định khi nào camera chỉ chuyển góc máy nội bộ bên trong cùng 1 cảnh (Close-up, POV, Over-the-shoulder) và khi nào nhân vật thực sự di chuyển sang không gian mới.

4. **DỰNG PHIM MASTER 1080P & SHORT 9:16 QUỐC TẾ (`kids_pipeline.py`)**:
   - Chạy `python -X utf8 universal_studio/kids_pipeline.py --project projects/<project_slug>`.
   - Giữ nguyên 100% âm thanh gốc của video Muse kết hợp thoại nhân vật (Micro-Fade 0.15s chống bụp khi chuyển cảnh), chuẩn hóa `-14 LUFS`, `48kHz Stereo 256kbps`.
   - Tự động xuất Video Master 1080p (`<slug>_kids_master_1080p.mp4`), YouTube Short 9:16 (`<slug>_kids_short_9x16.mp4`), Thumbnail 1080p/720p (< 250KB) rực rỡ không chữ và file `seo_metadata.md` 100% Tiếng Anh chuẩn SEO Quốc tế.

5. **NGHỆ THUẬT QUAY PHIM ĐIỆN ẢNH LINH HOẠT THEO KỊCH BẢN (CINEMATIC CAMERA DIRECTION)**:
   - Khi viết prompt video cho từng shot, Agent đóng vai trò như một **Đạo diễn Hình ảnh (Cinematographer / DOP)** tài ba: **TỰ DO LỰA CHỌN VÀ LỒNG GHÉP CÁC THÔNG SỐ GÓC MÁY, CHUYỂN ĐỘNG VÀ HIỆU ỨNG CAMERA PHÙ HỢP VỚI NỘI DUNG, HÀNH ĐỘNG VÀ CẢM XÚC CỦA TỪNG PHÂN CẢNH**.
   - **TUYỆT ĐỐI KHÔNG ÉP CỨNG GÓC MÁY CHO TỪNG SHOT**: Không gán cứng máy móc shot 0 phải là góc này, shot 1 phải là góc kia. Toàn bộ góc máy và chuyển động camera do Agent tự do tư duy theo diễn biến kịch bản:
     + *Cảnh trò chuyện, ngạc nhiên, phản ứng đáng yêu*: Chọn góc cận (`Eye-level Close-up`, `Slow Push-in Dolly-in`, `Shallow depth of field 85mm creamy bokeh`).
     + *Cảnh chạy nhảy, trượt băng, bay lượn, giải cứu sôi động*: Chọn camera bám sát chuyển động (`Dynamic Lateral Tracking Shot`, `Low-angle FPV Follow-cam`, `Smooth Dolly`).
     + *Cảnh nhân vật quyết tâm, dũng cảm*: Chọn góc thấp ngước lên (`Low-angle hero shot, camera tilted slightly up`).
     + *Cảnh mở ra vùng đất mới, đại kỳ quan thiên nhiên*: Chọn góc rộng kỳ vĩ (`Cinematic 24mm Wide-angle`, `Aerial Drone Bird's-eye view`, `Tilt-up Reveal Shot`).
     + *Cảnh giải đố thành công, ăn mừng, tình bạn vỡ òa*: Chọn góc lượn vòng cung hoặc nâng cao (`360-degree Orbit Cam`, `Jib Crane Boom-up`).
   - Việc chỉ định góc máy và chuyển động ống kính linh hoạt theo kịch bản giúp kích hoạt trọng số chuyển động tối ưu của mô hình AI, triệt tiêu méo hình và tối đa hóa tỷ lệ giữ chân khán giả nhí quốc tế.


6. **QUY TRÌNH PHÂN BỔ NHÂN VẬT & TẠO CHARACTER THEO TẬP TRONG TEAMWORK (EPISODE-SCOPED CHARACTER ROSTER)**:
   - Khi vận hành quy trình Teamwork:
     + **Screenwriter Agent (Biên kịch)**: Bắt buộc phải xác định ngay từ đầu tập phim:
       * Tổng số lượng nhân vật xuất hiện trong tập phim đó.
       * Danh tính & vai trò từng nhân vật: Bộ đôi nhân vật chính cố định toàn kênh (**Bobo** - Baby T-Rex & **Lulu** - Bunny) + các nhân vật phụ / khách mời theo tập (**Guest Characters**: ví dụ chú rùa con Titi, chim cánh cụt Pipi, gấu hiền Barnaby...).
       * Lập bảng mô tả ngoại hình chi tiết (Character Spec Sheet) bàn giao cho bên tạo ảnh.
     + **Character Artist / Image Generator**:
       * Cặp đôi chính toàn kênh: Dùng ảnh gốc sẵn có trong thư mục series.
       * Nhân vật phụ (Guest Character): Bắt buộc **CHỈ LƯU VÀO THƯ MỤC CỦA TẬP ĐÓ** (`projects/<episode_slug>/images/char_<name>.jpg`).
       * **TUYỆT ĐỐI KHÔNG thêm nhân vật phụ vào hàng nhân vật chính toàn kênh/toàn series**: Nhân vật phụ chỉ xuất hiện trong tập đó, hoàn thành nhiệm vụ và cốt truyện của tập đó để tránh làm loãng thương hiệu cốt lõi Bobo & Lulu.

7. **BẢO TOÀN DNA NHÂN VẬT & CƠ CHẾ DUAL-REFERENCE CHỐNG BIẾN HÌNH (ANTI-MORPHING CONTINUITY & EXPLICIT PROMPTING)**:
   - **Hiện tượng & Nguyên nhân**: Khi shot trước quay cận cảnh (Close-up) chỉ thấy cái đầu xanh của Bobo, ảnh `last_frame.jpg` chỉ có mảng đầu xanh trên mặt đất. Sang shot sau máy quay lùi xa lộ toàn thân, nếu chỉ gửi một mình `last_frame` mà thiếu ảnh toàn thân, AI Muse sẽ "đoán mò" và vẽ thành mai rùa/chân rùa thay vì khủng long T-Rex!
   - **Giải pháp 3 lớp chống biến hình bắt buộc (Anti-Morphing Triple Shield)**:
     + **Lớp 1: Cơ chế Dual-Reference cho shot $k \ge 1$**: Khi sinh video cho shot tiếp nối, hệ thống gửi đồng thời danh sách ảnh tham chiếu:
       * Ảnh 1 (`prev_last_frame`): Làm Khung hình tiếp nối đầu tiên (First Frame) đảm bảo mượt mà không khựng giật.
       * Ảnh 2+ (`char_ref`): Làm hồ sơ giải phẫu toàn thân (Character Reference Sheet) để AI luôn biết rõ hình thể chuẩn (Bobo đứng 2 chân, bụng vàng, đuôi nhỏ, mũ đỏ).
     + **Lớp 2: Prompting chỉ định thoại & nhân vật chính xác từ ảnh tham chiếu**:
       * Trong prompt video, nếu có thoại nhân vật: **BẮT BUỘC NÓI RÕ THOẠI CỦA NHÂN VẬT NÀO TRONG ẢNH THAM CHIẾU** và khóa giải phẫu loài:
         `Character Bobo (from reference image, the cute emerald baby T-Rex standing upright on two feet with pale yellow belly, tiny arms, and small red cap - distinct dinosaur anatomy, NOT a turtle) cheerfully hops, moving lips to say: "Wow, look!" in a cute high-pitched baby voice...`
       * Với nhân vật phụ:
         `Character Titi (from guest reference image char_titi_turtle.jpg, the tiny baby sea turtle with glowing green shell and innocent dark eyes) blinks and squeaks: "Thank you!"...`
     + **Lớp 3: Cắt cảnh thông minh (Smart Angle Cut vs Motion Continuity)**:
       * Nếu shot trước kết thúc ở góc cận cảnh nhân vật A (ví dụ mặt chú rùa con), và shot sau muốn chuyển sang nhân vật B (Bobo): Đây là **Cắt cảnh / Đổi góc máy (Camera Cut)** chứ không phải tiếp nối zoom!
       * Ở shot chuyển góc này: Không lấy cận cảnh mặt rùa làm startframe cho khủng long, mà khởi tạo góc máy mới độc lập bằng `char_ref` của Bobo.


8. **NGUYÊN TẮC NEO KHÔNG GIAN ĐẠO CỤ & ĐIỂM NHÌN TRÁNH VÔ LÝ THỊ GIÁC (SPATIAL PROP ANCHORING & POV CONTINUITY)**:
   - **Hiện tượng lỗi điển hình**: Nhân vật nhìn thấy quả dâu khổng lồ trên đỉnh núi tuyết xa xôi $\to$ camera quay cận cảnh mắt 2 bạn nhỏ kinh ngạc $\to$ shot tiếp theo tiếp tục nhưng quả dâu lại xuất hiện ngay trên ngọn cây gần đầu 2 bạn nhỏ, gây ra sự vô lý thị giác nghiêm trọng!
   - **Bản chất nguyên nhân**: Khi camera quay cận cảnh phản ứng (Reaction Shot), khung hình Last Frame chỉ có khuôn mặt nhân vật, ngọn núi và quả dâu đã biến mất khỏi khung hình. Nếu prompt shot sau chỉ viết chung chung "chỉ vào quả dâu", AI Muse không biết quả dâu đang ở đỉnh núi xa nên tự ý vẽ quả dâu ở cự ly gần sát bên cạnh!
   - **Giải pháp 3 lớp chống lỗi không gian triệt để (Spatial Anchoring Protocol)**:
     + **Lớp 1: Khai báo Đạo cụ / Cột mốc trọng tâm (`prop_ref`)**:
       Khi tập phim có vật phẩm hoặc cột mốc lớn (ví dụ: Quả dâu thần kỳ, Lâu đài băng, Ngôi sao rơi), bên tạo ảnh tạo thêm file ảnh tham chiếu `images/prop_<name>.jpg` và khai báo vào danh sách tham chiếu cùng với nhân vật.
     + **Lớp 2: Prompt định vị không gian tuyệt đối (Explicit Spatial Anchoring)**:
       Trong prompt của shot chỉ tay/nhìn, **BẮT BUỘC KHÓA VỊ TRÍ KHÔNG GIAN CỦA ĐẠO CỤ**:
       `Bobo points his little paw towards the distant snowy mountain peak on the far background horizon where the giant glowing strawberry rests on the summit (the strawberry remains FAR AWAY on the mountain peak in the deep background, NOT nearby, maintaining spatial distance)...`
     + **Lớp 3: Cú máy điện ảnh Qua Vai (Over-the-Shoulder / Reverse POV Shot)**:
       Khi chuyển từ cận cảnh khuôn mặt sang cảnh chỉ tay vào mục tiêu xa, Đạo diễn DOP **BẮT BUỘC CHỈ ĐỊNH GÓC QUAY OVER-THE-SHOULDER HOẶC REVERSE POV**:
       `Cinematic over-the-shoulder shot from behind Bobo and Lulu looking forward toward the distant horizon: in the foreground Bobo and Lulu stand side-by-side with Bobo's arm raised pointing; in the far background deep on the snowy mountain summit, the giant magic strawberry sparkles...`
       $\to$ Góc máy này ép buộc AI Muse phải đặt nhân vật ở tiền cảnh (Foreground) và quả dâu ở đỉnh núi xa xôi (Deep Horizon Background), bảo toàn 100% logic không gian thị giác!

---

## 5. QUY TRÌNH NHÁNH 3: SẢN XUẤT SHORT VIDEO DƯỚI 2 PHÚT — SERIES "CÓ THỂ BẠN CHƯA BIẾT" (`universal_studio/short_did_you_know_pipeline.py`)
Khi người dùng yêu cầu làm **Short video / Video ngắn dưới 2 phút / Series "Có thể bạn chưa biết"**:
1. **Câu mở đầu thương hiệu bắt buộc**: Lời bình của `scene_01` **BẮT BUỘC mở đầu bằng cụm từ: `"Có thể bạn chưa biết..."`** rồi đi thẳng vào nghịch lý/sự thật gây sốc trong 3 giây đầu.
2. **Quy mô kịch bản (`script.json`) chuẩn Short (60s – 115s)**:
   - Tạo **4 phân cảnh** (tổng ~1.340 – 1.600 ký tự thuyết minh cho mục tiêu 66s–80s, tương đương **8 video clips** 10s nối tiếp nhau theo Chained Continuity):
     + `scene_01` (Shock Hook): Mở đầu *"Có thể bạn chưa biết..."* + Sự thật gây sốc.
     + `scene_02` (Hidden Mechanism): Giải mã cơ chế ẩn giấu / kể chuyện trực quan.
     + `scene_03` (Mind-Blowing Twist): Cú bẻ lái nhận thức hoặc quy mô vượt tưởng tượng.
     + `scene_04` (Seamless Loop Question): Câu hỏi mở kết nối mượt về đầu video.
3. **Chế độ hiển thị 9:16**:
   - `native_9x16` (Khuyên dùng cho thiên nhiên/động vật/kỳ quan): Sinh video dọc tràn viền 9:16 trực tiếp từ Muse rồi render 1080x1920 toàn màn hình.
   - `cinema_box`: Khung hình điện ảnh 16:9 trung tâm đặt trên nền chuyển động mờ 1080x1920.
   - Không chèn ký tự emoji (`💡`, `🔔`) vào Badge/CTA vì `Lato-Black.ttf` không hỗ trợ glyph emoji.
4. **Quy tắc Prompt sạch & Kiểm định Thị giác 16 khung hình (`qc/contact_sheet.jpg`)**:
   - Khi làm chủ đề động vật/sinh học, tuyệt đối tránh các từ dễ kích hoạt giải phẫu người hoặc watermark kênh TV (`anatomical`, `X-ray`, `cutaway`, `ribcage`, `BBC Earth`, `National Geographic`).
   - Sau mỗi video hoặc lô 4 video, bắt buộc mở `qc/contact_sheet.jpg` (chụp cả mốc `2.5s` và `7.5s` cho mỗi clip) và `output/cover_9x16_1080p.jpg` để kiểm tra: nếu phát hiện clip sai loài, có chữ tiếng Anh hoặc logo thì xóa đúng clip đó và gen lại.
5. **Lệnh chạy Pipeline tự động A-Z**:
   - Chạy `python -X utf8 universal_studio/short_did_you_know_pipeline.py --project projects/<short_slug> --layout native_9x16 --hook "<TIÊU ĐỀ HOOK NGẮN GỌN>"`.
   - Hệ thống tự thu âm `Thiện Minh` (chống mất âm đầu, nghỉ `0.45s`), tự tính N-Shot, chạy đa luồng `ThreadPoolExecutor` trên các tài khoản Muse, hòa âm Dynamic Sidechain Ducking `-14 LUFS`, xuất đồng thời bản Clean 9:16 + bản Captioned 9:16 (ASS Pop-in Highlight từ khóa) + Cover 9:16 (< 250KB) + `qc/contact_sheet.jpg` + `seo_short_metadata.md`.
