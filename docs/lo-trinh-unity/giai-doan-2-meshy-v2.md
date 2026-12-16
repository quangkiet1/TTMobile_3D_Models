# CMP177 · Giai đoạn 2 với Meshy Multi-Image to 3D

Đã tích hợp Meshy v2 vào FastAPI hiện có và kiểm thử bằng mock, chưa xác nhận tạo GLB thật. Giai đoạn 2 chưa nghiệm thu. Lượt thử này dùng 0 credits. GLB đối chứng Sceaux dùng để thử tải và hiển thị đã có từ pipeline COLMAP/OpenMVS.

## Khảo sát mã nguồn và lỗi 8 ảnh

Flutter dùng chung bộ ảnh cục bộ cho camera và thư viện. Trước thay đổi, bộ 8–9 ảnh được gửi tới `POST /scans`, lưu vào thư mục UUID và xếp hàng trong SQLite. Worker thực hiện COLMAP → OpenMVS, kiểm tra GLB và trả tệp qua `GET /scans/{id}/model`. Điện thoại lưu GLB trong vùng riêng của app, xác minh SHA-256 và chuyển đường dẫn cho Unity qua MethodChannel.

Log gốc trong `local_data/backend/scans/c52724ec-d05b-4e09-b551-2a304167cc66/work/03_sparse.log` ghi nhận 8 ảnh đầu vào, 7 ảnh có kết nối trong đồ thị đối sánh. COLMAP thử các cặp ID 6–5 và 6–8, loại nghiệm sau bundle adjustment và kết thúc với `Failed to create any sparse model`. Lượt ALIKED cố định nội tại sau đó ghép được tối đa 4 camera với 3 điểm 3D, dưới ngưỡng 7 camera của lượt thử. Bề mặt bóng, ít chi tiết ổn định và vật được cầm xoay cùng nền thay đổi làm bài toán khó hơn. Log và dữ liệu 8 ảnh gốc được giữ để đối chiếu. [Số liệu thử lại](../verification/stage2-learned-20261215.json)

| Thành phần | Phiên bản đã đối chiếu |
| --- | --- |
| Flutter và Dart SDK | Flutter 3.50.1, Dart 3.14.0 từ `flutter.version.json` |
| Flutter packages khóa | camera 0.12.2, image_picker 1.2.4, dio 5.11.1, model_viewer_plus 1.10.0, webview_flutter 4.14.1, exif 3.3.0, share_plus 13.3.1 |
| Python và API | Python 3.12.10, FastAPI 0.167.0, Uvicorn 0.56.0, python-multipart 0.0.34 |
| Xử lý ảnh/video | Pillow 13.0.0, NumPy 2.5.5, opencv-python-headless 4.13.0.92, imageio-ffmpeg 0.8.2 |
| Kiểm thử Python | pytest 9.2.0, httpx2 2.18.1 từ môi trường và khóa dev |
| Hai bộ dựng và trình xem | COLMAP 4.2.1, OpenMVS 2.4.0 theo manifest đã dùng trong log. Unity 6000.3.26f1, glTFast 6.14.1 theo bản cài và package lock |

Đã đọc `pubspec.yaml`, `pubspec.lock`, `backend/requirements.txt`, `backend/requirements-dev.lock.txt` và `tools/photogrammetry/requirements.txt`. Lượt này dùng các phiên bản đang khóa cùng HTTP client thư viện chuẩn Python.

## Luồng đã triển khai

1. Chụp hoặc chọn tối đa 9 ảnh rồi mở **Kiểm tra bộ ảnh → Xác nhận bộ ảnh**.
2. Chọn **Chọn 1–4 ảnh cho Meshy AI**, xem ảnh, đưa mặt trước lên vị trí 1, chọn thêm mặt bên, mặt sau hoặc góc trên. Bấm **Xác nhận thứ tự ảnh** để kiểm tra lại thứ tự trước khi gửi. Nút **Gửi ảnh và dựng bằng Meshy** thông báo ảnh sẽ được gửi tới Meshy và dùng credits. Người dùng vẫn có thể chọn COLMAP/OpenMVS thử nghiệm với 8–9 ảnh riêng.
3. `POST /scans/meshy` giới hạn 1–4 JPG/PNG khác nhau, tối đa 20 MB mỗi tệp, cạnh ngắn từ 320 px và tối đa 60 MP. Backend lưu thứ tự multipart và dùng `Idempotency-Key` để tránh tạo job trùng khi mất phản hồi. Worker chuyển ảnh sang JPEG tối đa cạnh dài 1280 px, áp dụng hướng EXIF và bỏ metadata trước khi gửi data URI, không mở URL công khai cho ảnh.
4. Worker gọi `POST /openapi/v2/multi-image-to-3d`, dùng `meshy-7.5` độ chi tiết standard, texture `meshy-7` 2K và remesh tam giác mục tiêu khoảng 30.000 mặt để phù hợp Android. Worker lưu `id` vào SQLite, đọc `GET /openapi/v2/tasks/{id}` theo `Retry-After` và trả tiến độ qua API hiện có. Nếu worker khởi động lại khi đã lưu ID, nó tiếp tục đọc cùng task. Nếu phản hồi POST bị mất và chưa biết ID, phiên báo lỗi chưa xác nhận và worker tránh tạo lại một tác vụ có thể đã tính phí. [Meshy Multi-Image v2](https://docs.meshy.ai/en/api/v2/multi-image-to-3d) · [Meshy Tasks v2](https://docs.meshy.ai/en/api/v2/tasks)
5. Khi `SUCCEEDED`, worker tải `output.model_urls.glb` từ HTTPS `assets.meshy.ai` vào tệp tạm tối đa 250 MiB. Yêu cầu tải asset không kèm API key. Worker kiểm tra header, chiều dài, scene, tam giác, UV và texture nhúng rồi đổi tên thành `model.glb`. Tệp tạm được dọn sau mỗi lượt. `FAILED`, `CANCELED`, timeout, lỗi API, URL thiếu và GLB hỏng đều được trả về dưới dạng lỗi phiên. Log dùng mã lỗi nội bộ, không ghi ảnh, header, phản hồi thô hoặc signed URL. Timeout mặc định 900 giây từ lúc worker nhận job. Sau timeout, tác vụ bên Meshy có thể vẫn chạy.
6. Khi API báo hoàn tất, Flutter tự tải vào `scan_transfer/model_<scanId>.glb`. App kiểm tra SHA-256 và cấu trúc trước khi lưu tên tệp vào lịch sử. Mất mạng khi tải thì có thể tải lại cùng GLB từ backend. Màn hình theo dõi, lịch sử và trình xem hiển thị **Mô hình AI ước lượng từ ảnh**. Unity nhận đường dẫn tuyệt đối trong thư mục riêng của app, mã phiên và hash qua `object3d/unity_viewer`.

Meshy ước lượng hình học và màu bề mặt. Mặt khuất, bề mặt phản chiếu, tỉ lệ hoặc chi tiết nhỏ có thể sai. Cần đối chiếu GLB thật với ảnh trước khi chốt chất lượng.

## Cấu hình và chạy

`.env.example` ghi tên biến. API và worker đọc biến môi trường của tiến trình. Nếu đang có phiên backend chạy từ trước, đợi hàng đợi trống rồi dùng `./start-dev.ps1 -StopServices` để thay phiên chạy. Trong PowerShell tại root project, sau khi có key và được phép dùng credits:

```powershell
$meshySecret = Read-Host 'Meshy API key' -AsSecureString
$env:MESHY_API_KEY = [System.Net.NetworkCredential]::new('', $meshySecret).Password
$env:MESHY_ALLOW_CREDITS = '1'
$env:MESHY_TIMEOUT_SECONDS = '900'
.\start-dev.ps1
```

Watcher chạy FastAPI và worker trên cổng 8001 rồi cấu hình ADB reverse cho thiết bị đã xác nhận. Giữ key ở terminal backend. Mặc định nhánh Meshy tắt nếu thiếu key hoặc biến cho phép credits. Backend dùng chung hàng đợi một worker với pipeline cũ. Khi chạy backend có key, dùng địa chỉ loopback và USB theo cấu hình mặc định. API hiện dành cho môi trường phát triển nội bộ. Kiểm tra chi phí của cấu hình trước khi gửi tác vụ thật. [Bảng giá Meshy](https://docs.meshy.ai/en/api/pricing)

```powershell
.\.venv3d\Scripts\python.exe -m pytest backend/tests tools/photogrammetry/tests -q
flutter analyze
flutter test
```

Build Android ARM64 bằng lệnh trong hướng dẫn chung. [Hướng dẫn build và chạy](../huong-dan-chay-va-test.md)

## Kiểm thử

Bằng chứng cục bộ nằm trong `local_data/test_runs/meshy_v2_20261216/`. `python.xml` và `flutter.jsonl` ghi kết quả từng bài. [Tổng hợp kiểm chứng dạng JSON](../verification/meshy-v2-20261216.json)

| Ca thử | Kết quả |
| --- | --- |
| Backend nhận 1 và 4 ảnh, chặn 0, 5 và 8 ảnh | PASS |
| Ảnh trùng, ảnh hỏng, giới hạn dung lượng | PASS |
| Thiếu key hoặc chưa cho dùng credits | PASS, không tạo job |
| Idempotency và đổi thứ tự dưới cùng một mã yêu cầu | PASS, đổi thứ tự trả 409 |
| Data URI JPEG, đúng thứ tự, ảnh trước ở đầu, bỏ EXIF | PASS |
| Polling PENDING → IN_PROGRESS → SUCCEEDED, lưu ID và trạng thái | PASS |
| HTTP 401/402, mất phản hồi POST, FAILED, CANCELED, timeout | PASS |
| Khôi phục worker với ID có sẵn hoặc trạng thái POST chưa xác nhận | PASS, không tạo POST thứ hai |
| GLB thiếu URL, URL sai host, tệp tải thiếu, header hỏng | PASS, endpoint model chưa mở |
| Mock với GLB Sceaux công khai, qua API/worker rồi tải lại | PASS, 5.342.296 byte, 99.936 tam giác, hash khớp tệp đối chứng |
| Khronos glTF Validator 2.0.0-dev.3.10 trên tệp API trả | PASS, 0 lỗi và 0 cảnh báo |
| Flutter giới hạn ảnh, đổi thứ tự, multipart, phục hồi và tự tải GLB | PASS, 3 ca Meshy |
| Hồi quy Python và Flutter | 90/90 Python, gồm 23 ca Meshy. 66/66 Flutter. Dart analyze sạch |
| Android debug ARM64 | Build thành công, 9/9 kiểm tra APK |
| Chọn và đổi thứ tự ảnh trên TECNO | PASS, chặn ảnh thứ năm. Thứ tự trên màn hình trước khi gửi là 2 → 3 → 1 → 4. Dừng trước thao tác gửi |
| Unity trên TECNO | PASS mở GLB đối chứng B đã lưu, có texture. Hash trùng với tệp mock tải qua backend |
| Toàn vẹn dữ liệu sau kiểm thử | PASS, 9 ảnh nháp đang có trên TECNO, 13 file lịch sử và 8 ảnh gốc trên backend đều giữ nguyên hash |

APK đã cài đè qua ADB sau khi sao lưu dữ liệu app. SHA-256 của APK đã cài là `8d281d5a39d1111bbd87db4b2a0cc3e690f7a45898dc906155b745f0cc109b08`. Màn hình Android được thử đến bước xác nhận ảnh và Unity mở đối chứng. Chuỗi tạo và tải từ provider được thử qua mock trong Python và Flutter, chưa chạy liền mạch từ Android tới Meshy thật.

### File thay đổi

- Backend và cấu hình gồm `backend/main.py`, `config.py`, `uploads.py`, `store.py`, `worker.py`, module mới `meshy.py`, `.env.example` và `.gitignore`. Kiểm tra GLB dùng lại `tools/photogrammetry/validate_glb.py`.
- Flutter gồm màn hình mới `lib/screens/meshy_photo_selection_screen.dart`, màn hình review, transfer, lịch sử, hai trình xem, các model phiên/lịch sử, API Dio, controller, lưu phiên và cầu nối Unity.
- Kiểm thử gồm `backend/tests/test_meshy.py`, `test/scan_transfer_test.dart` và `tools/testing/meshy_reference_smoke.py`. Script smoke chỉ dùng mock trong thư mục tạm và GLB đối chứng có sẵn.

Lượt nghiệm thu còn lại cần một API key được cấu hình ở backend và quyền dùng credits cho một bộ 1–4 ảnh thật. Khi đó kiểm tra mô hình mới qua endpoint tải, đối chiếu chất lượng với ảnh và mở cùng tệp bằng Unity trên TECNO.
