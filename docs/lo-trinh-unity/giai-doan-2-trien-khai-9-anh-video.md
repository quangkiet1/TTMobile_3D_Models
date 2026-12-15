# Giai đoạn 2: triển khai 9 ảnh thủ công và một video

Cập nhật 13/12/2026, Asia/Saigon. Đã triển khai sau [báo cáo phân tích 8 ảnh](phan-tich-8-anh-va-phuong-an-9-anh-video.md) và yêu cầu tiếp tục của người dùng. **Phần giới hạn ảnh và luồng video đã có mã/kiểm thử. Chưa đạt tiêu chí dựng vật thể thật của người dùng.** Người dùng chưa có video và yêu cầu tiếp tục kiểm thử bằng dữ liệu hiện có.

## Thay đổi đã thực hiện

- Camera, thêm ảnh thư viện, xác nhận và gửi ảnh thủ công giới hạn **8–9 ảnh**. Server `/scans` kiểm tra lại, không tin loại nguồn do client tự khai. Thêm ảnh cuối khi đang có 8 ảnh dùng bộ chọn một ảnh, tránh lỗi limit=1 của chọn nhiều ảnh.
- Draft/lịch sử cũ vẫn đọc được đến giới hạn 150 cũ, không tự xóa/cắt ảnh khi nâng cấp. Bộ cũ hơn 9 ảnh không được tạo yêu cầu thủ công mới cho đến khi người dùng chỉnh bộ ảnh. Luồng video có mô hình dữ liệu riêng.
- Bỏ hướng dẫn 50–70 trong màn hình camera, kiểm tra ảnh và trợ giúp thất bại. Hướng dẫn thủ công giữ một vòng 9 góc cách khoảng 40°, vật đứng yên, không bảo đảm kín mặt đáy.
- Trang chủ thêm **Tạo 3D từ một video** → quay một lần hoặc chọn một clip. Hiện rõ **1 video, 12–60 khung hình**; không coi đây là 9 ảnh thủ công. Giới hạn video 60 giây, 250 MiB, tối đa 4K; khuyến nghị 1080p/30 fps khoảng 30–45 giây.
- Sao chép video đã chọn vào vùng app, lưu draft và hash; khôi phục draft sau mở lại. `retrieveLostData` nhận video sau Android process death sẽ lưu vào video draft, không đưa video vào bộ ảnh hoặc bỏ qua âm thầm. Bản sao của yêu cầu được giữ để retry cùng requestId, không phụ thuộc file cache của camera.
- API Python/FastAPI thêm `POST /scans/video`, form-data **file** (đúng một tệp), **name**, hỗ trợ `Idempotency-Key`. Video được xếp hàng với `source=video`, `imageCount=0`; worker cập nhật imageCount sau chọn khung. SQLite thêm cột source, dữ liệu cũ mặc định photos.
- Decoder/chọn khung chạy trong subprocess thuộc cây process được quản lý của worker. Có heartbeat, timeout, dừng cây process và giữ video gốc nếu thất bại. Không giải mã trong request API.
- Khôi phục/kết nối/lịch sử/nhãn giai đoạn hiểu nguồn video; ảnh và video dùng chung các bước COLMAP → OpenMVS → GLB sau chuẩn bị đầu vào. Chỉ trả mô hình nếu pipeline và kiểm tra cấu trúc hoàn tất; không có đường tạo GLB dự phòng giả.

## Cách chọn khung và giới hạn kỹ thuật

FFmpeg từ wheel `imageio-ffmpeg==0.8.2` giải mã cục bộ; không cần FFmpeg/FFprobe toàn hệ thống. Thực tế dùng metadata header của FFmpeg thay FFprobe trong đề xuất ban đầu. `opencv-python-headless==4.13.0.92`, `numpy==2.5.5` được pin trong requirements/lock của backend; `pip check` đạt.

Lấy 3 khung/giây, resize cạnh dài theo cấu hình (mặc định 1280), tối đa khoảng 180 ứng viên. Chấm độ nét sau giảm nhiễu, phơi sáng và keypoints trên hình chữ nhật trung tâm 80%; chia các khoảng thời gian, ưu tiên ứng viên rõ có SIFT/RANSAC nối được với khung đã chọn, có phân bố điểm và chuyển động đủ để loại góc gần trùng. Giữ 12–60 frames. Đoạn mất cầu nối dài hoặc quá ít góc dùng được sẽ thất bại trước SfM. Lưu candidate, lý do chọn/bỏ, timeline lấy mẫu, hash và kết quả tương ứng tại `video_report.json`, `inputs.json`.

**Vùng trung tâm không phải tách nền tự động.** Điểm ghép có thể vẫn thuộc nền/tay; homography dùng sàng lọc không chứng minh parallax/camera đúng. Số giây không cho biết góc phương vị thật. First/last matching chỉ là chẩn đoán, không bảo đảm vòng quay 360°. Camera/mesh thật vẫn do SfM/OpenMVS kiểm tra. Chưa triển khai sequential matcher/vocabulary-tree loop detection; dùng exhaustive matcher hiện có cho tập tối đa 60 frames. Mức 12 là chính sách chọn khung của bản thử, không phải định luật photogrammetry.

Chưa có video vật thể thật của người dùng để đo tỉ lệ thành công hoặc chất lượng 3D. Video test chuyển động là ảnh 2D dịch chuyển được mã hóa thành MP4, chỉ kiểm tra codec/chọn khung/luồng lỗi; không được gọi là video quét hoặc bằng chứng dựng vật thể thành công.

## Bằng chứng kiểm thử

- Backend và công cụ SfM: **44 tests đạt trong 46,54 giây**, gồm đọc codec thật, chọn 20/30 ứng viên trên fixture 2D, hash/timestamp, video đứng yên, thời lượng, video thay đổi, timeout, idempotency và không chạy SfM khi đầu vào không dùng được. XML: `local_data/test_runs/manual9_video_full_20261213.xml`.
- Flutter: kiểm tra giới hạn ảnh thứ 9/10, đọc draft cũ >9 mà không gửi, snapshot video, mất phản hồi POST, retry không tạo tác vụ thứ hai, imageCount thay đổi sau chọn khung, lưu/khôi phục draft video, hash hỏng và bố cục màn hình nhỏ/chữ lớn. Kết quả cuối ghi tại [verification](../verification/giai-doan-2-9-anh-video.json).
- HTTP thật qua API/worker: `local_data/user_checks/manual9_video_live_20261213.json`. Đúng 8 ảnh người dùng tạo phiên `8911c9fd-5f90-4ed6-85e3-6f2b05d41aed`, thất bại ở `03_sparse`, mã `INSUFFICIENT_OVERLAP`, model=null, tải model HTTP 409. Không tuyên bố đã sửa được hình học của bộ đó.
- Video đứng yên tổng hợp là đối chứng âm: phiên `592e46ac-511b-4db9-8aae-73764b119f0f`, `VIDEO_INSUFFICIENT_VIEWS`, model=null, tải HTTP 409. Không xuất GLB.
- `tools/testing/manual9_video_smoke.py` tái lập hai kiểm tra HTTP trên, không truyền mesh dựng sẵn. Collection Postman cập nhật 8–9 ảnh và request riêng nhận một video, baseUrl mặc định cổng 8001.

## Đối chứng OpenMVS với đúng 9 ảnh thật công khai

Lấy 9 JPG đầu theo tên từ 11 ảnh thật công khai Sceaux đã có, giữ nguyên file/hash. Tái dựng mới độc lập tại `local_data/runs/control_9_real_photos_20261213/`, không nhập camera hoặc mesh có sẵn:

- 9/9 camera trong một model; 4.594 sparse points.
- OpenMVS dense, mesh và texture đều exit 0; tổng 263,39 giây.
- GLB mới 5.416.876 byte, 99.880 tam giác, texture PNG nhúng 2048×2048.
- SHA-256 `e86466c5d0d3db754c8a771a899522d387fe10210bad59ebf0c85c61fa2d85c2`.
- Khronos validator: **0 errors, 0 warnings**, report `khronos_validation.json` trong run.

Đây là **mặt tiền Sceaux công khai**, không phải vật thể người dùng, không phải thử chụp đủ quanh một vật và không chứng minh model kín 360°. Kiểm tra cấu trúc GLB không thay thế đánh giá thị giác. Trình điều khiển browser preview không sẵn sàng trong lượt này; không tuyên bố đã xoay kiểm tra chất lượng hình học của GLB mới qua browser. File GLB do chính pipeline mới tạo; không dùng kết quả Sceaux để thay phiên 8 ảnh của người dùng.

## Cài và kiểm tra TECNO

Đã sao lưu `app_flutter` trước cài: `local_data/device_backups/20261213T095307781649Z/app_flutter.tar`, 177.416.704 byte, kiểm tra archive hợp lệ. Cập nhật bằng `adb install -r`, không uninstall/clear data. Hash 8 ảnh trước/sau cài khớp manifest; batch vẫn `batch_1797089102088221`.

Đã quan sát trang chủ có nút video và bộ 8 ảnh, màn hình hướng dẫn video phân biệt 1 video/12–60 frames. Trong cấu hình, nhấn kiểm tra với `http://127.0.0.1:8001` qua `adb reverse tcp:8001 tcp:8001` và nhận **Đã kết nối và lưu địa chỉ. Worker đang hoạt động.** Ảnh bằng chứng: `local_data/user_checks/manual9_video_device_20261213/`. APK cuối và kiểm tra cài ghi trong verification/install report; không dùng raw integration test có thể gỡ app.

## Cách chạy và thử tiếp

Tại root project, hai terminal riêng:

```powershell
& .\.venv3d\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8001 --workers 1
```

```powershell
& .\.venv3d\Scripts\python.exe -m backend.worker
```

USB: `adb reverse tcp:8001 tcp:8001`. Trong app giữ địa chỉ `http://127.0.0.1:8001`. API/worker cần tiếp tục chạy trên máy tính; cáp hoặc reverse mất thì loopback trên điện thoại không tới máy tính. Không mở thêm API cùng cổng.

Luồng ảnh: camera/thư viện → bộ 8–9 ảnh → kiểm tra → tải. Luồng video: Tạo 3D từ một video → quay/chọn một clip → kiểm tra tên → tải một video → theo dõi trích/chọn khung và dựng. Postman dùng `/scans` với `files` hoặc `/scans/video` với `file`; sau HTTP 202 chỉ GET `/scans/{scanId}`, tải GLB khi completed. Mỗi POST không có cùng Idempotency-Key là tác vụ mới.

**Phần mềm sẵn sàng cho phép thử tiếp; Giai đoạn 2 chưa đạt chất lượng vật thể thật của người dùng.** Bộ 8 ảnh vẫn không đủ tương ứng ổn định; không có video người dùng để kiểm chứng. Không thể hoàn thành dữ liệu hình học còn thiếu bằng đổi thông báo hoặc tạo mesh giả. Chưa chuyển Unity/Giai đoạn 3.
