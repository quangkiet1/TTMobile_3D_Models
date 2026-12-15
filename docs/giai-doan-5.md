# Giai đoạn 5 — Backend Python/FastAPI và hàng đợi dựng 3D

Thực hiện ngày 11/12/2026 theo yêu cầu dùng **Python/FastAPI**. Backend gọi đúng pipeline COLMAP CPU → OpenMVS CPU → GLB của Giai đoạn 2. Chưa kết nối Flutter trong giai đoạn này.

## Thiết kế và API

FastAPI nhận và kiểm tra ảnh, sao chép nguyên bytes vào thư mục phiên, rồi ghi tác vụ vào **SQLite**. Một tiến trình worker riêng lấy tác vụ theo thứ tự, chạy pipeline bằng subprocess và cập nhật kết quả. Không giữ HTTP request suốt quá trình dựng, không chạy photogrammetry trong event loop hoặc FastAPI `BackgroundTasks`. Một máy Windows, một hàng đợi SQLite, một worker là phạm vi triển khai của đồ án; chưa cần Redis/Celery.

| API | Kết quả |
| --- | --- |
| `GET /health` | API hoạt động, `workerOnline`, số tác vụ theo trạng thái và giới hạn đầu vào |
| `POST /scans` | Multipart: lặp trường `files`, trường `name` tùy chọn; trả **202** và `scanId` sau khi ảnh hợp lệ đã lưu và tác vụ đã ghi vào SQLite |
| `GET /scans/{scanId}` | `queued`, `processing`, `completed` hoặc `failed`; thời gian UTC, số ảnh, bước hiện tại, lỗi hoặc metadata mô hình |
| `GET /scans/{scanId}/model` | GLB có texture nhúng khi hoàn tất; hỗ trợ HTTP Range, tên file UUID, ETag SHA-256 |
| `GET /docs`, `/openapi.json` | Swagger UI và schema OpenAPI |

POST có thể đã được worker lấy ngay khi response đến client; client nên xử lý mọi trạng thái trong schema. `workerOnline: false` không ngăn nhận ảnh: tác vụ sẽ ở `queued` cho tới khi chạy worker. GET trạng thái đọc SQLite, không cần worker còn chạy sau khi tác vụ đã hoàn tất.

Các trường chính trong response: `scanId`, `name`, `status`, `imageCount`, `createdAt`, `startedAt`, `finishedAt`, `stage`, `error`, `model`. Khi thành công, `model` gồm `url` tương đối, `bytes`, `sha256`, `vertices`, `triangles` và thông tin texture. Khi thất bại, `error` gồm `code` và `message`; không trả đường dẫn tuyệt đối hoặc dump log nội bộ qua API.

## Kiểm tra đầu vào và lưu dữ liệu

- **8–150 ảnh khác nhau**, JPG/PNG theo nội dung thật, không tin MIME hoặc phần mở rộng do client gửi. HEIC cần chuyển sang JPG trước.
- Mỗi ảnh ≤50 MiB; tổng bytes ảnh ≤500 MiB; HTTP body ≤502 MiB để có chỗ cho multipart. Giới hạn HTTP cũng áp dụng request gửi từng chunk không có Content-Length.
- Cạnh ngắn ≥320 px, tối đa **60 megapixel** mỗi ảnh ở backend để giới hạn bộ nhớ giải mã. Flutter cho tới 120 MP, vì vậy ảnh trên 60 MP sẽ bị backend từ chối; cần giảm kích thước trước khi gửi.
- Kiểm tra cấu trúc và giải mã ảnh; SHA-256 phát hiện file trùng hoàn toàn. Nhận cả bộ hoặc từ chối cả bộ; một ảnh hỏng/trùng làm POST trả 422 và dọn các bản sao vừa tạo, không tạo tác vụ thiếu ảnh.
- Tên lưu do server sinh (`0001.jpg`...), không dùng tên upload làm đường dẫn. Tên gốc chỉ lưu trong manifest; ảnh gốc client không bị thay đổi. Không nhận ZIP, URL hoặc đường dẫn file của client.
- Mỗi tiến trình API chỉ kiểm tra một bộ ảnh cùng lúc; POST khác nhận 503/Retry-After khi bộ kiểm tra đang bận. SQLite kiểm tra sức chứa và enqueue trong cùng transaction.
- Mặc định tối đa **3 tác vụ queued + processing**. Kiểm tra dung lượng trước nhận ảnh, yêu cầu dự phòng 2 GiB ngoài ngân sách upload; đây là mức tối thiểu, không đảm bảo mọi bộ ảnh lớn đều dựng được.

Dữ liệu mặc định, tất cả nằm trong `local_data/` đã bị loại khỏi Git:

```text
local_data/backend/
  jobs.sqlite3                 # Hàng đợi, trạng thái, cấu hình, heartbeat
  worker.lock                  # Khóa OS: ngăn worker thứ hai
  worker.log                   # Log điều phối, gồm scanId và lỗi
  incoming/<uuid>/             # Thư mục nhận ảnh chưa enqueue
  scans/<uuid>/
    inputs.json                # Metadata/hash ảnh upload
    images/0001.jpg ...        # Bản sao nguyên bytes ảnh upload
    pipeline.log               # stdout/stderr pipeline
    work/                      # Chỉ được tạo mới; không dùng kết quả phiên cũ
      report.json              # Bước chạy, lệnh, thời gian/RAM và lỗi thật
      images/                  # Bản sao đã resize cho tính toán
      *.log, ...
      model.glb                # GLB mới do phiên này dựng
    model.glb                  # Bản đã kiểm tra để API tải xuống
```

Worker kiểm tra GLB có mesh tam giác, UV và texture nhúng trước khi ghi `completed`. File kết quả chỉ được công bố sau khi copy thành công; không thay bằng GLB có sẵn khi pipeline thất bại. Một tác vụ bị lỗi không chặn tác vụ kế tiếp.

API khởi động lại không sửa các trạng thái đang xử lý. Worker dùng khóa OS, lấy tác vụ bằng transaction SQLite và chỉ chạy một phiên cùng lúc. Ctrl+C worker sẽ dừng cây tiến trình đang chạy, đánh dấu `failed`; các tác vụ `queued` vẫn còn. Trên Windows, subprocess còn được gắn Job Object với `KILL_ON_JOB_CLOSE` để dọn các tiến trình native khi worker thoát. Khi worker khởi động lại, tác vụ `processing` bị gián đoạn được đánh dấu `WORKER_INTERRUPTED`, không âm thầm báo thành công hoặc tự dựng lại. Muốn thử lại, gửi ảnh tạo `scanId` mới. Thông tin PID được đối chiếu thời điểm tạo để tránh giết nhầm PID đã được tái sử dụng.

## Cài và chạy trên Windows/VS Code

Mở đúng thư mục project bằng **File → Open Folder**. Các lệnh dưới đây chạy từ thư mục gốc project, PowerShell trong **Terminal → New Terminal**. Môi trường đã có Python **3.12.10**, `.venv3d` và công cụ CPU portable từ Giai đoạn 2. Không cần activate venv.

```powershell
& .\.venv3d\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
& .\.venv3d\Scripts\python.exe -m pip check
```

Để cài đúng cả dependency gián tiếp của môi trường đã kiểm chứng, thay lệnh cài bằng `& .\.venv3d\Scripts\python.exe -m pip install -r backend\requirements-dev.lock.txt`. Bản runtime trực tiếp ghim FastAPI 0.167.0, Uvicorn 0.56.0, python-multipart 0.0.34, Pillow 13.0.0 và psutil 7.2.2. Bộ test/CLI dùng httpx2 2.18.1 theo TestClient hiện tại của Starlette 1.10.0, pytest 9.2.0; không cần cài Redis hoặc ORM.

Máy mới chưa có môi trường/công cụ: làm phần cài đặt Giai đoạn 2 trước; tối thiểu tạo venv bằng Python 3.12, cài requirements, rồi chạy bootstrap tải/kiểm tra checksum công cụ:

```powershell
py -3.12 -m venv .venv3d
& .\.venv3d\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
& .\.venv3d\Scripts\python.exe tools\photogrammetry\bootstrap.py
```

**Terminal 1 — API:**

```powershell
& .\.venv3d\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --workers 1
```

**Terminal 2 — worker:**

```powershell
& .\.venv3d\Scripts\python.exe -m backend.worker
```

**Terminal 3 — kiểm tra:**

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
& .\.venv3d\Scripts\python.exe -m pytest backend\tests -q
```

Kết quả `/health` phải có `workerOnline: true` khi worker đang chạy. Mở **http://127.0.0.1:8000/docs**, chọn **POST /scans → Try it out**, thêm ít nhất 8 file vào trường `files`, điền tên rồi Execute. Dùng `scanId` trả về để gọi GET trạng thái; khi `completed`, dùng GET model hoặc URL tương đối trả về để tải `.glb`. Trang Swagger cần tải tài nguyên giao diện từ CDN; API và pipeline sau cài công cụ hoạt động cục bộ.

Hoặc chọn thư mục ảnh và gửi bằng `curl.exe` trong PowerShell (đổi thư mục khi dùng ảnh của bạn):

```powershell
$photoFolder = Resolve-Path local_data\photos\demo_sceaux
$uploadArgs = @('--fail-with-body', '-sS', '-X', 'POST', 'http://127.0.0.1:8000/scans', '-F', 'name=Sceaux test')
$photos = Get-ChildItem -LiteralPath $photoFolder -File | Where-Object { $_.Extension -match '^\.(jpg|jpeg|png)$' }
foreach ($photo in $photos) {
  $uploadArgs += @('-F', "files=@$($photo.FullName)")
}
$scan = (& curl.exe @uploadArgs) | ConvertFrom-Json
$scan
Invoke-RestMethod "http://127.0.0.1:8000/scans/$($scan.scanId)"
# Chỉ tải sau khi GET trạng thái trả completed:
& curl.exe --fail -o local_data\downloaded_model.glb "http://127.0.0.1:8000/scans/$($scan.scanId)/model"
```

Ctrl+C từng terminal để dừng API hoặc worker. Dừng API không dừng worker riêng. Dừng worker giữa tác vụ khiến tác vụ đó thất bại có lý do; tác vụ đang chờ vẫn được lưu. Không dùng `--reload` trong lúc đo kiểm; không chạy thêm worker để tăng tốc trên máy hiện tại.

## Thử bằng Postman

Chạy API và worker trong hai terminal như trên. Trong Postman desktop, dùng **Import** và chọn [Object3DScanner.postman_collection.json](../backend/postman/Object3DScanner.postman_collection.json). Collection có sẵn biến `baseUrl=http://127.0.0.1:8000` và tự lưu `scanId` sau khi POST thành công.

1. Gửi **01 — Health**: phải nhận HTTP 200, `workerOnline: true`.
2. Mở **02 — Upload images → Body → form-data**. Dòng `name` là Text; dòng `files` là **File**. Chọn 8–150 JPG/PNG cùng vật thể, hoặc toàn bộ 11 JPG trong `local_data/photos/demo_sceaux` để thử bộ công khai đã kiểm chứng. Giữ nguyên tên trường `files`; không thêm dấu `[]`. Nếu giao diện chỉ cho chọn từng file, thêm nhiều dòng cùng key `files`, mỗi dòng một file.
3. Bấm Send một lần: HTTP 202 trả về `scanId`, collection tự lưu biến. Để Postman tự đặt Content-Type/boundary; không đặt thủ công `application/json` hoặc multipart thiếu boundary.
4. Gửi lặp **03 — Scan status** để xem `queued/processing/completed/failed`. Không gửi lại POST để xem tiến độ vì mỗi POST tạo một tác vụ mới.
5. Khi `completed`, gửi **04 — Download GLB**, lưu response thành file `.glb`. Nếu `failed`, xem `error` và log worker; không tiếp tục gọi tải model. Nếu nhận 409, phiên chưa hoàn tất thành công.

Không cần Authorization cho bản backend cục bộ này. Collection để trống đường dẫn ảnh; bạn chọn ảnh trên máy mình, không có ảnh được nhúng trong file collection.

## Cấu hình môi trường

Đặt cùng giá trị trong **cả terminal API lẫn worker**, trước khi chạy lệnh. Không hardcode IP hay đường dẫn cá nhân trong source.

| Biến môi trường | Mặc định | Ý nghĩa |
| --- | --- | --- |
| `SCAN_DATA_DIR` | `local_data/backend` trong project | Thư mục SQLite, upload, log và mô hình; đường dẫn tương đối tính theo thư mục đang chạy |
| `SCAN_MAX_PENDING` | `3` | Tổng tác vụ chờ + đang chạy |
| `SCAN_TIMEOUT_SECONDS` | `7200` | Giới hạn tổng thời gian pipeline một phiên |
| `SCAN_MAX_SIDE` | `1280` | Cạnh dài ảnh tính toán, 640–2560 |
| `SCAN_THREADS` | `2` | Luồng CPU cho công cụ native, 1–8 |

Cấu hình resize/threads được chụp lại lúc enqueue, nên tác vụ chờ giữ cấu hình đã nhận. Ví dụ giảm tải CPU, chạy trước API và worker trong từng terminal:

```powershell
$env:SCAN_MAX_SIDE = '1280'
$env:SCAN_THREADS = '2'
$env:SCAN_TIMEOUT_SECONDS = '7200'
```

## Lỗi có thể xử lý từ client

| HTTP/code | Hành động |
| --- | --- |
| 400 | Sửa multipart hỏng hoặc vượt giới hạn parser về số trường/file |
| 413 | Giảm kích thước ảnh/tổng upload |
| 422 | Sửa số lượng, bỏ file trùng/hỏng/không hỗ trợ hoặc sửa UUID/name không hợp lệ |
| 503 `QUEUE_FULL`, `UPLOAD_BUSY`, `QUEUE_UNAVAILABLE` | Xem Retry-After; chờ hoặc kiểm tra log/dung lượng/quyền ghi |
| 507 `LOW_DISK`, `STORAGE_ERROR` | Giải phóng dung lượng hoặc sửa quyền thư mục trên server |
| 404 `SCAN_NOT_FOUND` | Kiểm tra scanId |
| 409 `MODEL_NOT_READY` | Xem trạng thái; chỉ tải khi completed, không lặp tải nếu failed |
| 410 `MODEL_MISSING`, `MODEL_DAMAGED` | File đã mất/thay đổi kích thước; tạo phiên mới |
| Trạng thái failed | Đọc `error.code/message`; lỗi ghép ảnh cần chụp lại, lỗi worker cần kiểm tra log rồi gửi phiên mới |

## Kiểm chứng

Kiểm thử tự động bao gồm nhận nguyên bytes ảnh, tên file không thoát thư mục, lưu/khôi phục trạng thái, ảnh rỗng/hỏng/nhỏ/không hỗ trợ/trùng, số lượng/kích thước/chunked upload, queue đầy, thiếu dung lượng/lỗi SQLite, atomic claim, khóa worker, recovery, subprocess thất bại, GLB không hợp lệ, timeout dọn tiến trình con và model mất/hỏng.

Script kiểm chứng HTTP thật (đã có API ở Terminal 1; **dừng worker Terminal 2 và chờ hàng đợi rỗng trước**). Script tự chạy worker `--once` cho từng tác vụ:

```powershell
& .\.venv3d\Scripts\python.exe tools\backend\smoke.py --images local_data\photos\demo_sceaux
```

Script gửi ảnh gốc, nhận 202, theo dõi trạng thái, tải GLB mới và đối chiếu hash/mesh/texture, thử tải Range, rồi gửi riêng 8 ảnh phẳng sinh cho **kiểm thử thất bại**. Các ảnh sinh không dùng làm bằng chứng dựng mô hình thành công. Báo cáo và bản tải nằm trong `local_data/backend_smoke/<timestamp>/`.

Số đo lượt kiểm chứng và giới hạn được ghi trong [verification/giai-doan-5.json](verification/giai-doan-5.json).

Lượt chạy thật trên máy Ryzen 7 7735HS/Radeon, không CUDA:

| Hạng mục | Kết quả |
| --- | --- |
| Backend tự động | **24 tests passed**, 10,89 giây, không cảnh báo; `pip check` và `compileall` đạt |
| Hồi quy pipeline | 7 kiểm tra `self_check.py` đạt với GLB mới và bản export raw của chính phiên |
| POST bộ 11 ảnh công khai | **HTTP 202**, 0,609 giây; SHA-256 bản upload khớp 11 ảnh gốc |
| Trạng thái thật | `queued → processing → completed`; POST không chờ dựng mô hình |
| ID thành công | `c3b36a5c-ad80-428c-aa22-bdc4d0eef198` |
| Pipeline CPU | **259,078 giây**, 2 luồng, ảnh tính toán cạnh dài 1280; 11/11 camera được ghép |
| RAM | Đỉnh RSS cây tiến trình của một bước đo được **757,18 MiB**, lấy mẫu 0,25 giây; không phải tổng RAM toàn máy |
| File tải qua API | **6.095.228 bytes**, 56.414 vertex, **99.941 tam giác**, PNG 2048×2048 nhúng |
| SHA-256 GLB | `d48305d449c285ac90d788eec61d42ee4dc70a68ab5590554aa35cfcb4995172` |
| Kiểm tra GLB | Mesh/UV/texture hợp lệ; Khronos 2.0.0-dev.3.10: **0 errors, 0 warnings** |
| Tải file | GET 200 khớp hash; Range 0–63 trả 206 đúng 64 bytes; model chưa sẵn sàng trả 409; scan không tồn tại trả 404 |
| API trong lúc dựng | GET status/health vẫn hoạt động; thời gian GET status tại các mốc chuyển bước đã ghi khoảng 0–31 ms |
| Khởi động lại API | Dừng và chạy lại Uvicorn; GET phiên đã hoàn tất và tải model vẫn đúng trạng thái/hash |
| Thử thất bại thật | 8 ảnh màu phẳng sinh riêng: `queued → processing → failed` ở bước sparse, không có model; GET model trả 409 |

File mới nằm tại `local_data/backend/scans/c3b36a5c-ad80-428c-aa22-bdc4d0eef198/model.glb`; bản tải qua HTTP nằm tại `local_data/backend_smoke/20261211T055953494253Z/downloaded.glb`. Không lấy `model.glb` của Giai đoạn 2 làm đầu ra. GLB mới đã kiểm tra cấu trúc/Khronos, **chưa đánh giá lại trực quan bề mặt hoặc độ phủ** trong lượt backend này.

## Tệp chính và giới hạn

| Tệp | Vai trò |
| --- | --- |
| `backend/main.py` | FastAPI, OpenAPI, response và tải model |
| `backend/config.py`, `store.py` | Cấu hình, SQLite, hàng đợi và heartbeat |
| `backend/uploads.py` | Kiểm tra và lưu cả bộ ảnh, giới hạn, dọn bản sao lỗi |
| `backend/worker.py`, `processes.py` | Worker, subprocess, timeout, khóa và dọn tiến trình |
| `backend/requirements*.txt`, `backend/tests/test_backend.py` | Dependency và kiểm thử |
| `tools/backend/smoke.py` | Kiểm chứng HTTP thật và dựng GLB mới |
| `tools/photogrammetry/run_pipeline.py` | Thêm `--output-dir` mới cho mỗi phiên; CLI cũ vẫn giữ thư mục mặc định |
| `README.md`, `.gitignore`, tài liệu và số đo | Hướng dẫn, loại dữ liệu/cache khỏi Git |

Backend này chạy cục bộ trên Windows, chưa có tài khoản/xác thực, triển khai Internet hay worker nhiều máy. Ảnh và kết quả được giữ trên đĩa, chưa tự hết hạn hoặc có API xóa phiên. Khi cần dọn dữ liệu, dừng API/worker và sao lưu trước; không xóa thủ công một phiên đang chạy. Upload bị ngắt hoặc máy mất điện có thể để lại thư mục chưa enqueue trong `incoming`; chưa tự dọn thư mục này. Lỗi phần cứng/force kill đúng thời điểm tạo subprocess vẫn cần kiểm tra log trước khi chạy lại.

Pipeline chưa tách nền tự động, không đảm bảo mesh kín hoặc đúng tỷ lệ thật. Chưa đánh giá tự động ảnh mờ/thiếu góc; JPG/PNG hợp lệ vẫn có thể dựng thất bại. Chất lượng vật thể riêng/ảnh điện thoại cần người dùng kiểm thử, như đã thống nhất ở Giai đoạn 2.

**Dừng tại Giai đoạn 5.** Chưa sửa Flutter để upload, polling hay hiển thị tiến độ/backend URL; đó là Giai đoạn 6.

Tài liệu đã đối chiếu: [FastAPI UploadFile](https://fastapi.tiangolo.com/tutorial/request-files/), [giới hạn body/form](https://fastapi.tiangolo.com/advanced/request-body-limits/), [lưu ý tác vụ nền nặng](https://fastapi.tiangolo.com/tutorial/background-tasks/), [Uvicorn settings](https://uvicorn.dev/settings/), [Starlette TestClient/httpx2](https://starlette.dev/testclient/).
