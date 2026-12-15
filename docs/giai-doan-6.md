# Giai đoạn 6 — Flutter kết nối FastAPI

Ngày thực hiện: 11/12/2026, Asia/Saigon. Flutter dùng Dio 5.11.1 đã có trong project; chưa tích hợp viewer/lịch sử của Giai đoạn 7.

## Hành vi đã làm

- Hai nguồn ảnh của Giai đoạn 3–4 tiếp tục dùng chung PhotoBatch. **Xác nhận bộ ảnh** mở trang gửi ảnh; người dùng nhập tên rồi bấm **Tải ảnh và dựng mô hình**.
- Màn hình **Kết nối máy chủ** ở biểu tượng kết nối trên trang chủ: kiểm tra `/health`, khả năng gửi lại an toàn và worker, sau đó lưu địa chỉ. Không hardcode IP máy tính trong mã nguồn. Có thể cấp địa chỉ ban đầu bằng `--dart-define=BACKEND_URL=...`; địa chỉ đã lưu trong app được ưu tiên.
- Multipart dùng nhiều trường `files`, giữ nguyên bytes ảnh gốc, có số byte và phần trăm upload. 100% upload chỉ là truyền hết bytes; app vẫn chờ máy chủ xác nhận.
- Theo dõi `queued`, `processing`, `completed`, `failed`; hiển thị bước dựng bằng tiếng Việt, không giả phần trăm dựng 3D. Poll khoảng 3 giây khi app ở foreground; xuống nền dừng lịch poll, quay lại kiểm tra ngay. Không có foreground service đảm bảo upload tiếp tục khi Android đóng app.
- Lưu một phiên hiện tại và snapshot bộ ảnh trước POST. Trong khi gửi/chưa xác nhận/đang xử lý, trang chủ khóa sửa bộ ảnh. Đóng trang tiến độ vẫn có thể mở lại từ trang chủ. Mở lại app khôi phục request/scanId; chưa phải lịch sử nhiều phiên.
- Mất kết nối sẽ hiển thị lỗi và nút thử lại, giữ mã yêu cầu/scanId. Lần gửi không nhận được phản hồi được tra cứu trước khi gửi lại; retry dùng cùng Idempotency-Key. Đã biết scanId thì chỉ GET trạng thái, không tự POST phiên mới.
- Khi server completed, người dùng bấm tải GLB. App kiểm tra số byte, SHA-256, header GLB 2.0, bố cục JSON/BIN, thông tin mesh và texture nhúng trước khi đổi file `.part` thành file chính. Công việc hash/kiểm tra chạy qua isolate; máy chủ vẫn chịu trách nhiệm kiểm tra hình học đầy đủ. File sai/hỏng bị loại và cho tải lại.
- Lỗi HTTP, thiếu ảnh/file đổi kích thước, quá giới hạn backend, không lưu được dữ liệu, tác vụ server failed và thời gian chờ đều có thông báo. Mặc định connect 10 giây, gửi 5 phút, chờ phản hồi 30 giây, download 2 phút; theo dõi 3 giờ rồi tạm dừng chờ người dùng kiểm tra lại. Timeout trên điện thoại không hủy tác vụ trên máy chủ.
- **Bỏ theo dõi** có xác nhận và nói rõ không hủy tác vụ server. Muốn dựng lại sau server failed, tạo phiên mới. Không có mô hình mẫu thay cho lỗi dựng.

## Backend bổ sung để retry không trùng

`POST /scans` nhận tùy chọn header `Idempotency-Key` là UUID. Cùng key và cùng tên/thứ tự hash ảnh trả lại scanId cũ, kể cả queue đã đầy; cùng key nhưng nội dung khác trả 409 `REQUEST_CONFLICT`. SQLite tự thêm cột/index khi mở database cũ, không xóa phiên trước. Nhận ảnh kiểm tra vẫn có thể tốn thời gian nếu gửi lại, vì vậy app ưu tiên lookup.

Thêm `GET /scans/by-request/{requestId}`: tìm phiên đã nhận hoặc 404 khi chưa có. `/health` có `capabilities.idempotency` và `capabilities.requestLookup`; app từ chối gửi tới backend cũ chưa có hai khả năng này. Các API Giai đoạn 5 vẫn dùng được khi client không gửi header mới.

## Chạy backend và app

Từ thư mục gốc trong VS Code/PowerShell. Trong lượt kiểm tra này dùng thêm API mới **cổng 8001**; API 8000 người dùng đã mở có thể vẫn là process mã cũ. Sau cập nhật code, cần chạy lại API đúng bản Giai đoạn 6. Chỉ chạy một worker cho cùng SCAN_DATA_DIR.

Terminal API qua USB:

```powershell
& .\.venv3d\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8001 --workers 1
```

Terminal worker, nếu chưa có worker chạy:

```powershell
& .\.venv3d\Scripts\python.exe -m backend.worker
```

Terminal Flutter, dùng ADB thuộc SDK đã cấu hình và điện thoại đã mở khóa:

```powershell
adb -s 138412552J008284 reverse tcp:8001 tcp:8001
flutter run -d 138412552J008284 --dart-define=BACKEND_URL=http://127.0.0.1:8001
```

`localhost`/127.0.0.1 trên điện thoại bình thường là chính điện thoại. **adb reverse** chuyển cổng điện thoại qua USB về máy tính nên địa chỉ trên mới dùng được. Rút USB, mất mapping hoặc restart ADB có thể làm mất kết nối; chạy lại reverse rồi bấm thử kết nối trong app.

### Qua Wi-Fi/LAN

1. Cho điện thoại/máy tính kết nối mạng có thể liên lạc; chạy `ipconfig` trên Windows lấy IPv4 của adapter Wi-Fi, không chọn IP VPN/WSL.
2. Chạy API `--host 0.0.0.0 --port 8001 --workers 1` để lắng nghe LAN; giữ cùng thư mục dữ liệu với worker.
3. Trong **Kết nối máy chủ**, nhập `http://<IPv4 máy tính>:8001`, bấm **Kiểm tra và lưu**. Mạng có cô lập thiết bị hoặc firewall có thể chặn LAN; lúc đó sửa cấu hình mạng phù hợp hoặc dùng USB.

Không có thay đổi firewall tự động. Android debug cho phép HTTP cục bộ; INTERNET được khai báo trong manifest chính. Release không bật cleartext và giao diện cấu hình yêu cầu HTTPS. Không tắt kiểm tra chứng chỉ TLS.

## Kiểm tra bằng app

1. Mở app → biểu tượng kết nối → kiểm tra/lưu máy chủ. Nếu worker đang ngừng, app thông báo ảnh sẽ vào hàng đợi.
2. Chọn/chụp ít nhất 8 JPG/PNG cùng vật thể → kiểm tra ảnh → xác nhận → nhập tên → tải lên. Backend giới hạn 60 MP mỗi ảnh và 500 MiB tổng ảnh; app kiểm tra trước khi gửi.
3. Quan sát tiến độ upload và trạng thái; về trang chủ rồi mở lại phiên hiện tại. Server dựng có thể mất vài phút.
4. Khi completed, tải mô hình. Sau kiểm tra hợp lệ app báo tên file, số tam giác và kích thước. **Chưa xoay/zoom 3D trong app**.
5. Khi có lỗi mạng, kiểm tra kết nối rồi dùng nút thử lại. Đã biết scanId thì không tạo job mới. Khi server failed, đọc lý do; chọn lại/chụp lại và tạo phiên mới nếu cần.

## File tạo/sửa

| File | Vai trò |
| --- | --- |
| `lib/models/scan_job.dart` | Endpoint, UUID, trạng thái, metadata model và lỗi API |
| `lib/services/api/scan_api.dart` | Dio, health, lookup, multipart, GET, download và kiểm tra GLB/hash |
| `lib/services/scan_transfer_controller.dart` | Tiến độ, polling, retry, lifecycle, timeout, phiên hiện tại |
| `lib/services/storage/scan_transfer_store.dart` | Lưu cấu hình và phiên, file dự phòng, kiểm tra đường dẫn |
| `lib/screens/backend_settings_screen.dart` | Kiểm tra/lưu địa chỉ máy chủ |
| `lib/screens/scan_transfer_screen.dart` | Gửi ảnh, trạng thái, tải kết quả và thông báo lỗi |
| `lib/app.dart`, `home_screen.dart`, `photo_review_screen.dart` | Controller chung, lifecycle, điều hướng và mở lại phiên |
| `android/app/src/main/AndroidManifest.xml`, `src/debug/AndroidManifest.xml` | INTERNET và cleartext chỉ trong debug |
| `backend/main.py`, `store.py`, `uploads.py` | Lookup, capability và idempotency với migration SQLite |
| `test/scan_transfer_test.dart`, `test/widget_test.dart`, `backend/tests/test_backend.py` | Các ca mạng/multipart/retry/GLB/lưu trữ/giao diện và hồi quy backend |
| `integration_test/scan_device_test.dart` | HTTP thật từ TECNO với ảnh công khai riêng |
| `tools/testing/run_device_check.py` | Sao lưu tài liệu app trước test, bắt buộc giữ app bằng --no-uninstall |
| `pubspec.yaml`, `pubspec.lock`, README và báo cáo | SDK integration_test, dependency đã có và hướng dẫn |

Dio đã có sẵn trong pubspec trước lượt này; không thêm thư viện viewer hay làm chức năng Giai đoạn 7. integration_test là dependency phát triển từ Flutter SDK.

## Kết quả đã quan sát

- `flutter analyze`: không có lỗi.
- `flutter test`: **26 tests passed**, gồm 11 test mới cho giao tiếp/lưu phiên/khôi phục/GLB và 15 test trước.
- Backend: **25 tests passed**, gồm ca idempotency/lookup mới; `pip check` không có dependency hỏng.
- TECNO CM5 Android 16: Dio GET health qua **Wi-Fi/LAN** thành công; multipart 11 JPG công khai trả 202 và tạo phiên `7d15e6e7-3f3a-48d2-8bec-c781be3955f6`.
- Trong lượt đầu, polling mất kết nối ở matching; app tạm dừng và giữ request/scanId. Worker vẫn dựng xong phiên đó. Lượt sau dùng cùng request ID để lookup, không POST lại, rồi tải GLB ngay trên điện thoại. Bài integration test phục hồi/tải/đọc lại cache đã qua với `--no-uninstall`.
- File tải: **6.256.348 bytes**, **99.932 tam giác**, SHA-256 `4dcf10ff1b90b7b0d24520b399f202d88554988181cd33683c4463ad19ba47bc`. Kiểm tra file trên điện thoại đạt; đây là model mới từ 11 ảnh công khai, không lấy GLB Giai đoạn 2/5 làm kết quả.
- GLB mới qua Khronos Validator: **0 errors, 0 warnings**. Bản app thông thường dùng `lib/main.dart` đã cài lại bằng `adb install -r` và đọc được kết quả công khai có nhãn rõ. Đã kiểm tra màn hình cấu hình kết nối qua USB và thấy worker hoạt động. Cài cập nhật lần này giữ nguyên dữ liệu kiểm tra hiện có; không có nghĩa khôi phục dữ liệu đã mất ở lượt gỡ app trước đó.
- APK cuối ARM64 debug: `build/app/outputs/flutter-apk/app-debug.apk`, **123.574.905 bytes**, SHA-256 `af20a59980028a89b45d06d26540a7b29fb77590575994d84147f2a719243b12`, build 54,5 giây. Địa chỉ mặc định của APK kiểm tra là loopback cổng 8001 qua USB; vẫn thay được trong màn hình cấu hình. Chế độ giữ màn hình sáng tạm thời đã trả lại giá trị ban đầu sau kiểm tra.
- Test khôi phục đã đọc lại file và kiểm tra hash/header sau tạo controller mới. Unit test riêng kiểm tra mất phản hồi POST, đóng/mở controller và lookup không tạo POST thứ hai. Lượt phục hồi trên điện thoại không upload lại nên `maxUploadProgress=0` trong proof của lượt đó, không được hiểu là đo upload mới.
- Kiểm thử timeout client/HTTP, server failed và file tải hỏng chủ yếu bằng fake transport/controller và tệp sinh riêng cho unit test; không tuyên bố đã cắt mạng có kiểm soát, ép server timeout 3 giờ hoặc dựng bộ 150 ảnh trên máy thật.

Số liệu và vị trí bằng chứng cục bộ: [verification/giai-doan-6.json](verification/giai-doan-6.json).

## Sự cố dữ liệu trong kiểm thử thiết bị

**Có sự cố do cách chạy kiểm thử của trợ lý:** lượt integration đầu dùng `flutter test integration_test/...` mà thiếu `--no-uninstall`. Flutter 3.50.1 mặc định tự gỡ app khi teardown, kể cả khi test thất bại. App bị gỡ cùng vùng dữ liệu riêng. Trước lượt đó app có **8 ảnh camera**; chỉ manifest được lưu trên PC, chưa sao lưu bytes ảnh. Sau cài lại không tìm thấy 8 file này; chưa khôi phục được. Không được coi manifest là bản sao ảnh hoặc tuyên bố ảnh vẫn còn. Các ảnh thư viện gốc bên ngoài app không thuộc dữ liệu đã bị thao tác xóa.

Các lượt sau dùng **--no-uninstall**. Đã thêm công cụ sao lưu đầy đủ `app_flutter` bằng tar và kiểm tra archive trước khi cho chạy test. Backup tạo sau sự cố giúp bảo vệ trạng thái hiện tại, **không khôi phục 8 ảnh đã mất**. Backup/ảnh thử ở local_data đã được loại khỏi Git. Không có sửa đổi để tự xuất ảnh camera ra thư viện trong Giai đoạn 6.

### Chạy kiểm tra thiết bị có sao lưu

Chỉ chạy trên app debug đã cài. API/worker phải đang chạy. Dùng đúng địa chỉ mạng của bạn:

```powershell
& .\.venv3d\Scripts\python.exe tools\testing\run_device_check.py --device 138412552J008284 --lan-url http://<IP-may-tinh>:8001 --usb-url http://127.0.0.1:8001
```

Lệnh trên là mẫu: thay `<IP-may-tinh>` trước khi chạy. Helper tìm ADB qua PATH hoặc ANDROID_HOME, sao lưu vùng tài liệu app vào `local_data/device_backups/<timestamp>/app_flutter.tar`, kiểm tra tar, chép ảnh công khai vào namespace kiểm thử riêng và luôn thêm `--no-uninstall`. Test tạo tác vụ CPU mới và có thể mất vài phút. Không chạy lệnh integration thô mặc định trên app đang có dữ liệu cần giữ.

Chỉ sao lưu, không chạy test:

```powershell
& .\.venv3d\Scripts\python.exe tools\testing\run_device_check.py --device 138412552J008284 --backup-only
```

## Giới hạn và điểm dừng

Giữ một phiên hiện tại; chưa có lịch sử, viewer, export/share file qua UI hoặc API hủy tác vụ. Mất mạng cần người dùng bấm thử lại; không có tự upload nền hoặc retry POST vô hạn. Đã lưu requestId giúp xử lý mất phản hồi, nhưng không thể khôi phục metadata bị xóa do gỡ app/xóa data. Địa chỉ backend của một phiên được giữ cố định; đổi địa chỉ dùng cho phiên mới.

Pipeline vẫn có giới hạn về ánh sáng/độ phủ/nền và vật thể phản chiếu của các giai đoạn trước. Bộ ảnh người dùng chưa được dựng/đánh giá chất lượng trong lượt này. Dừng ở **Giai đoạn 6**, chờ người dùng yêu cầu tiếp tục Giai đoạn 7.

Tài liệu đối chiếu: [Dio](https://pub.dev/packages/dio), [dart-define](https://dart.dev/libraries/core/environment-declarations), [Android local server/adb reverse](https://developer.android.com/develop/ui/views/layout/webapps/access-local-server), [Android network security](https://developer.android.com/privacy-and-security/security-config). Hành vi uninstall được xác minh trực tiếp trong Flutter SDK cài trên máy: `flutter_tools/lib/src/commands/test.dart` và `test/integration_test_device.dart`.
