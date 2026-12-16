# Mốc 1 — Server video và hàng đợi MOCK

Ngày: 17/12/2026. Nhánh: `feature/scan-pipeline`. Nền: `a6ddf59` (báo cáo Mốc 0).

**Đạt Mốc 1 trong phạm vi backend MOCK trên Windows. Chưa dựng 3D từ video thật.** GLB trả về là Box có sẵn của Cesium, CC BY 4.0, để thử truyền nhận. Video không được dùng tạo hình học trong chế độ này.

## 1. Đã triển khai

- Tái sử dụng `backend.main:app` và `backend.worker`; không tạo backend hoặc hàng đợi thứ hai.
- Mặc định **video-only + mock**. Dữ liệu mặc định mới: `local_data/video_scan_mock/`, không trỏ vào `local_data/backend/` lịch sử.
- Không đăng ký endpoint upload ảnh/Meshy trong runtime mới. Không gọi cloud/API trả phí, kể cả khi môi trường có cấu hình Meshy cũ. Các bài hồi quy legacy dùng cấu hình riêng tường minh và HTTP giả lập.
- Nhận đúng một video MP4/MOV/M4V/WebM/MKV, kiểm tra đuôi, signature container, dung lượng, metadata và giải mã thử một frame bằng FFmpeg trong subprocess có timeout. Chỉ enqueue sau kiểm tra hợp lệ.
- Giữ nguyên bytes video ở tên server sinh `source.video`, SHA-256, UUID thư mục. Tên file người dùng không được ghép vào command hay đường dẫn lưu.
- Hàng đợi SQLite/WAL bền vững. Transaction chỉ claim một job processing; khóa OS ngăn worker thứ hai cùng data directory. Mặc định tối đa 3 job **queued + processing**.
- `Idempotency-Key` giúp retry cùng upload nhận cùng job; khác dữ liệu/tên với cùng key bị từ chối. Không nhân đôi job khi mất phản hồi POST.
- Worker mock sao chép sample đã có trong repo, kiểm tra geometry GLB rồi công bố file qua endpoint download. Không trích frame dựng hình, không chạy COLMAP/OpenMVS ở chế độ mock.
- Trạng thái job, metadata và header download ghi nhãn mock. File tải xuống có tên `MOCK_<uuid>.glb`. Lỗi/timeout không trả GLB thành công và không có fallback.
- Lưu log theo job, giữ video gốc khi worker lỗi/dừng. Sau restart, job processing bị gián đoạn thành failed, các job queued còn nguyên.
- Không sửa Flutter, Android, viewer, asset hay thư viện phụ thuộc ở Mốc 1.

## 2. API sử dụng

Giữ endpoint cũ theo quyết định Mốc 0, không thêm `/jobs` trùng chức năng:

| Request | Ý nghĩa |
| --- | --- |
| `GET /health` | Health, workerOnline, pipelineMode/mock/notice, capability và limits |
| `POST /scans/video` | multipart `file`: đúng một video; `name`: nhãn 1–80 ký tự; header `Idempotency-Key`: UUID tùy chọn; trả 202 + scanId |
| `GET /scans/{scan_id}` | Trạng thái, stage, progress hoặc null, error và metadata kết quả |
| `GET /scans/by-request/{request_id}` | Phục hồi scanId theo mã upload để không POST job mới |
| `GET /scans/{scan_id}/model` | Chỉ trả GLB khi completed; kiểm tra bytes/SHA-256 trước trả |

`scanId` tương đương job_id, `completed` tương đương done trong yêu cầu. Các trạng thái: **queued → processing → completed**, hoặc **failed**. API không tự chạy worker trong tiến trình web.

Các trường chính của job mock:

```json
{
  "scanId": "<uuid>",
  "status": "queued",
  "source": "video",
  "imageCount": 0,
  "pipelineMode": "mock",
  "mock": true,
  "notice": "MOCK — mô hình mẫu kiểm thử truyền nhận, không phải kết quả scan 3D.",
  "progress": null,
  "model": null
}
```

Không hiển thị phần trăm xử lý giả; mock chỉ báo bước. Khi completed, model có bytes, sha256, triangles, URL tương đối và nhãn mock. Download trả `Content-Type: model/gltf-binary`, `X-Scan-Pipeline: mock`, `X-Scan-Result: mock-sample-not-a-scan`.

| Trường hợp | HTTP/code |
| --- | --- |
| Video rỗng/hỏng/sai container/đuôi | 422, INVALID_VIDEO hoặc VIDEO_FORMAT |
| Thời lượng ngoài giới hạn | 422, VIDEO_DURATION |
| Độ phân giải ngoài giới hạn | 422, VIDEO_RESOLUTION |
| Video vượt dung lượng | 413, VIDEO_TOO_LARGE |
| Kiểm tra video quá lâu | 422, VIDEO_PROBE_TIMEOUT |
| Decoder/probe không chạy được | 503, VIDEO_PROBE_UNAVAILABLE |
| Đang nhận/kiểm tra upload khác | 503, UPLOAD_BUSY, Retry-After: 5 |
| Hàng đợi đầy | 503, QUEUE_FULL, Retry-After: 30 |
| Cùng key với nội dung khác | 409, REQUEST_CONFLICT |
| Chưa completed nhưng tải model | 409, MODEL_NOT_READY |
| Model mất/bị đổi sau khi hoàn tất | 410, MODEL_MISSING hoặc MODEL_DAMAGED |
| Job không tồn tại / UUID sai | 404 / 422 |

Nhiều file hoặc thiếu trường file bị parser/schema từ chối 400/422. Giới hạn body có thêm 2 MiB cho multipart envelope. Trong runtime video-only, POST `/scans` không tồn tại; POST `/scans/meshy` bị từ chối 404/405 do route GET UUID tổng quát, không gọi Meshy.

## 3. Cấu hình và cách chạy Windows

Phiên bản dùng lại: Python 3.12.10, FastAPI 0.167.0, Uvicorn 0.56.0, python-multipart 0.0.34, imageio-ffmpeg 0.8.2/FFmpeg 9.0.2, Pillow 13.0.0, psutil 7.2.2. Bộ test dùng pytest 9.2.0/httpx2 2.18.1. Không thêm dependency hay cài lại công cụ.

Mở hai PowerShell tại root project. **Đặt cùng cấu hình trong cả hai terminal**:

```powershell
$env:SCAN_PIPELINE_MODE = 'mock'
$env:SCAN_DATA_DIR = 'local_data/video_scan_mock'
$env:PYTHONUTF8 = '1'
```

Terminal 1 — API nghe trên các interface LAN, một API process:

```powershell
& .\.venv3d\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8001 --workers 1
```

Terminal 2 — một worker:

```powershell
& .\.venv3d\Scripts\python.exe -m backend.worker
```

Nhấn Ctrl+C ở từng terminal để dừng. Không mở nhiều worker/data directory trên cùng máy để chạy song song. Nếu cổng 8001 bận, chọn cổng khác cho API và dùng đúng cổng đó khi kiểm tra; không tự tắt dịch vụ khác.

`.env.example` là tài liệu biến môi trường, **không tự được nạp** bởi các lệnh trên. Không cần API key. Giữ `SCAN_PIPELINE_MODE=mock` ở mốc này; cấu hình real thuộc các mốc sau, chưa nghiệm thu video thật.

Các mặc định tập trung trong `backend/config.py`:

| Biến | Mặc định |
| --- | --- |
| SCAN_PIPELINE_MODE | mock |
| SCAN_DATA_DIR | local_data/video_scan_mock |
| SCAN_MAX_PENDING | 3 tổng queued + processing |
| SCAN_MAX_VIDEO_BYTES | 262144000 (250 MiB) |
| SCAN_MAX_VIDEO_SECONDS | 60 |
| SCAN_VIDEO_PROBE_TIMEOUT_SECONDS | 20 |
| SCAN_MAX_VIDEO_FRAMES | 40, trần 80; mock chưa trích frame dựng hình |
| SCAN_MAX_SIDE | 1280, runtime video giới hạn ≤1600 |
| SCAN_THREADS | 2 |
| SCAN_TIMEOUT_SECONDS | 7200 |

Đầu vào cần thời lượng khai báo 1–60 giây, cạnh ngắn ≥320 px, tổng pixel ≤3840×2160; nên dùng MP4 1080p. MP4/MOV/M4V cần container ISO-BMFF có ftyp, WebM/MKV cần header EBML. Không hỗ trợ playlist/URL hoặc mọi biến thể MOV cũ. Kiểm tra một frame không đảm bảo toàn bộ video hay góc nhìn đạt; phần chọn frame/đánh giá dữ liệu thuộc Mốc 3.

### Kiểm tra PC và điện thoại cùng LAN

1. Trên PC chạy `Invoke-RestMethod http://127.0.0.1:8001/health`. Kỳ vọng `status: ok`, `mock: true`, `pipelineMode: mock`. `workerOnline: true` khi worker đang chạy; nếu false, API vẫn nhận job vào queue.
2. Dùng `ipconfig`, tìm IPv4 của card Wi-Fi đang kết nối. Điện thoại và PC cùng mạng, tránh Wi-Fi khách/cách ly thiết bị.
3. Trên Chrome của điện thoại mở **`http://<IP_LAN_PC>:8001/health`**. Kỳ vọng JSON giống PC. Không nhập 0.0.0.0 hoặc localhost trên điện thoại.
4. Nếu PC truy cập được nhưng điện thoại không được, kiểm tra firewall mạng riêng và Wi-Fi isolation. Nếu cần, người dùng có thể mở PowerShell quản trị và thêm rule giới hạn LAN:

```powershell
New-NetFirewallRule -DisplayName 'CMP177 Video Mock TCP 8001' -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8001 -Profile Private -RemoteAddress LocalSubnet
```

Không tắt firewall toàn hệ thống. Chỉ mở cổng trên mạng riêng tin cậy; server hiện chưa có xác thực/TLS, không port-forward ra Internet. Tôi chưa tạo rule firewall hoặc xác nhận Chrome điện thoại ở lượt kiểm thử này.

App hiện vẫn là thư viện GLB; **chưa có điều hướng scan video mới ở Mốc 1**. HTTP LAN trong app sẽ được xử lý ở Mốc 2; việc mở health bằng Chrome không thay thế nghiệm thu app.

### Upload/tải bằng curl hoặc Postman

PowerShell terminal thứ ba, thay đường dẫn clip bằng video gốc của bạn:

```powershell
$reply = & curl.exe --fail-with-body --silent --show-error -F 'file=@C:/path/to/clip.mp4' -F 'name=MOCK video test' http://127.0.0.1:8001/scans/video
$job = $reply | ConvertFrom-Json
$job.scanId
Invoke-RestMethod "http://127.0.0.1:8001/scans/$($job.scanId)"
```

Gọi GET trạng thái khoảng mỗi 3 giây cho tới completed/failed. Chỉ khi completed:

```powershell
& curl.exe --fail --output "local_data/MOCK_$($job.scanId).glb" "http://127.0.0.1:8001/scans/$($job.scanId)/model"
```

Postman: **POST** `/scans/video` → Body → form-data → key `file`, đổi loại Text thành **File**, chọn đúng một video; thêm key Text `name` nếu muốn. Không đặt Content-Type multipart thủ công. Lấy `scanId`, tạo GET trạng thái và GET model; GET model có thể dùng Save Response để lưu `MOCK_<id>.glb`. Không gửi request tới tên file `.py`.

## 4. Dữ liệu và log theo job

```text
local_data/video_scan_mock/
  jobs.sqlite3
  worker.lock
  worker.log
  incoming/<uuid>/              # staging, dọn khi từ chối upload
  scans/<uuid>/
    source.video                # nguyên bytes upload
    inputs.json                 # hash/bytes/metadata an toàn
    video_metadata.json         # duration/size/fps/check, không chứng minh đủ góc
    job.log                     # upload_validated, processing, bước, completed/failed
    pipeline.log                # stdout/stderr của subprocess MOCK
    work/report.json            # mock=true, videoUsedForReconstruction=false
    work/model.glb              # mẫu được sao chép trong subprocess
    model.glb                   # mẫu được kiểm tra và công bố khi completed
```

Toàn bộ job/output dùng tên ASCII, không có khoảng trắng; đường dẫn cha `new pc` hiện hữu được truyền bằng argv list, không qua shell. Log không chứa bytes video, tên upload gốc hay API key. Dữ liệu thử dùng thư mục mới riêng trong `local_data/test_runs/scan_pipeline_m1/`, không xử lý các job/ảnh/model cũ. `local_data/` bị loại khỏi Git.

## 5. Kết quả kiểm thử thật

### Lệnh đã chạy

```powershell
& .\.venv3d\Scripts\python.exe -m pytest backend/tests -q --basetemp local_data/test_runs/scan_pipeline_m1/pytest_final_verified
& .\.venv3d\Scripts\python.exe tools/backend/video_mock_smoke.py --output-dir local_data/test_runs/scan_pipeline_m1/wire_smoke
node tools/photogrammetry/check_gltf.cjs local_data/test_runs/scan_pipeline_m1/wire_smoke/MOCK_model_0.glb
& .\.venv3d\Scripts\python.exe -m pip check
```

Smoke script yêu cầu output directory chưa tồn tại để không ghi đè bằng chứng; khi chạy lại, dùng tên ASCII mới hoặc bỏ `--output-dir` để sinh thư mục theo thời gian. `pytest --basetemp` là thư mục dành riêng cho test, pytest có thể dọn nó khi chạy lại; không trỏ tùy chọn này vào dữ liệu người dùng.

| Kiểm tra | Kết quả |
| --- | --- |
| Toàn bộ backend tests | **PASS 89/89** trong 77,71 giây; 21 ca mock mới, 68 ca hồi quy |
| Runtime default video-only/mock, cloud bị vô hiệu hóa | PASS, endpoint ảnh/Meshy không đăng ký |
| Upload video hợp lệ qua HTTP, lưu bytes/hash, chống dùng tên làm path | PASS |
| Rỗng, giả đuôi/container, corrupt video, thiếu/nhiều file | PASS, không để lại job/staging |
| Giới hạn dung lượng/thời lượng/probe timeout, thiếu disk | PASS, từ chối nguyên tử |
| Thiếu FFmpeg phía PC | PASS, 503/VIDEO_PROBE_UNAVAILABLE, không báo nhầm video hỏng |
| Upload bận, health vẫn phản hồi | PASS, 503/Retry-After |
| Idempotency, key xung đột, queue đầy | PASS |
| Chỉ một processing, worker lock, queued còn chờ | PASS bằng tests và API/worker Windows process riêng |
| Trạng thái còn qua API restart | PASS bằng TestClient tái mở cùng SQLite |
| MOCK download, metadata/header/filename/hash | PASS, đúng Box Cesium, 1664 byte, 12 tam giác |
| Tải trước completed, file model bị sửa/mất | PASS, bị chặn 409/410 |
| Worker mock exit lỗi/timeout hoặc gián đoạn | PASS, failed, không công bố model, giữ source.video |
| Worker sai mode không biến mock thành scan thật | PASS, PIPELINE_MODE_MISMATCH |
| HTTP socket end-to-end trên Windows loopback | PASS, hai job, quan sát queued/processing/completed, xử lý tuần tự; các process thử đã dừng |
| Khronos GLB validator 2.0.0-dev.3.10 | PASS, **0 errors, 0 warnings** |
| pip check / cú pháp Python | PASS, không dependency hỏng / parse được source |
| Viewer/Flutter/Android/package lock | Không sửa; chưa build/test lại ở mốc backend này |

Lượt đầu có một assertion kỳ vọng 404 quá chặt khi router trả 405 cho POST `/scans/meshy`; đã sửa kỳ vọng theo HTTP router, đồng thời vẫn kiểm tra route không có trong OpenAPI và không nhận job. Sau lượt 88/88, bổ sung kiểm thử và xử lý lỗi thiếu FFmpeg; lượt cuối **89/89** đạt. Log các lượt trước được giữ để đối chiếu.

Bằng chứng local: `backend-tests-verified.log`, `video-tests.log`, `wire_smoke/smoke_report.json`, `wire_smoke/khronos_validation.json`, log API/worker và dữ liệu job. Không commit các log/video/GLB này.

## 6. File thay đổi và giới hạn bàn giao

- Sửa: `.env.example`, `backend/config.py`, `main.py`, `store.py`, `uploads.py`, `worker.py`.
- Thêm: `backend/joblog.py`, `video_probe.py`, `mock_pipeline.py`.
- Sửa `tools/photogrammetry/validate_glb.py`: thêm tùy chọn cho mẫu không có texture. Mặc định real vẫn yêu cầu textured mesh; mock Box dùng kiểm tra geometry/embedded buffer.
- Thêm `backend/tests/test_video_mock.py`; cập nhật fixture legacy trong `test_backend.py`, `test_meshy.py`, `test_video.py` để chạy profile lịch sử tường minh. Video không giải mã được nay fail ngay khi upload, thay vì đợi worker.
- Thêm `tools/backend/video_mock_smoke.py`, tài liệu này và link từ README.

Chưa xác nhận Wi-Fi từ TECNO, chưa nghiệm thu video quay vật thể thật, chưa nối app tới server và chưa dựng geometry từ video. Kiểm tra decoder chỉ đọc thử một frame; không chứng minh phần còn lại của clip hợp lệ hay đủ chuyển động/chồng lấp. GLB mock giống nhau cho mọi video hợp lệ là chủ ý thử truyền nhận, **không được coi là scan thành công**.

**Dừng sau commit Mốc 1. Mốc 2 dự kiến: cấu hình IP/cổng, quay/chọn video, upload/poll/download/resume và nối GLB mock vào thư viện/viewer hiện có. Chỉ tiếp tục khi người dùng duyệt.**
