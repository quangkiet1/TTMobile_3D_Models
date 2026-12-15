# Kiểm thử lại Giai đoạn 1 — PASS

Ngày 15/12/2026, Asia/Saigon. Áp dụng workflow: kiểm thử theo tiêu chí → có lỗi thì sửa → chạy lại phần liên quan → chỉ PASS khi đạt. Lượt này không phát hiện lỗi chức năng Giai đoạn 1 cần sửa trong mã ứng dụng.

## Tiêu chí và kết quả

| ID | Nội dung | Kết quả |
| --- | --- | --- |
| S1-01 | Analyze `lib`, `test`, `integration_test` | **PASS**, No issues found |
| S1-02 | Suite Flutter hiện tại, gồm trang chủ/chọn ảnh bị hủy/camera bị từ chối/màn hình nhỏ và chữ lớn | **PASS**, 55 tests; không coi đây là 55 ca dựng 3D |
| S1-03 | Build APK debug Android ARM64 từ source hiện tại | **PASS**, Gradle 102,3 giây |
| S1-04 | Backup dữ liệu trước cài, `install -r`, hash APK đang cài khớp APK đã build | **PASS** |
| S1-05 | Hai lần cold start trên TECNO CM5/API 36 | **PASS**, cả hai mở đúng trang chủ, không thấy fatal crash trong log của process |
| S1-06 | Quan sát ảnh chụp thật: hai nút Quét bằng camera/Tạo 3D từ ảnh hiển thị đúng, enabled và clickable | **PASS** |
| S1-07 | Giữ bộ ảnh sau cài và khởi động lại | **PASS**, cùng batch, cùng 8 ảnh và SHA-256 từng ảnh; manifest không đổi |
| S1-08 | Android host Java và Gradle Groovy | **PASS**, không có `.kt/.kts` trong source app do project quản lý |

Thiết bị lúc đầu chưa kết nối ADB. Người dùng đã cắm/mở khóa TECNO trước các kiểm thử native; đây là điều kiện môi trường, không được ghi là lỗi code hoặc bỏ qua kiểm thử thiết bị.

Hai lần khởi động ghi `LaunchState: COLD`, `Status: ok`, thời gian Android báo lần lượt 4774 ms và 4108 ms. Trang chủ vẫn sử dụng được khi thẻ backend hiển thị **Đang chờ kết nối tới máy tính**. Giai đoạn 1 không yêu cầu API hoặc worker đang chạy.

## Công nghệ và cách kiểm tra

- Flutter/Dart/material_ui cho trang chủ; flutter_test kiểm tra giao diện và các ca hiện có, gồm màn hình 320×480 với chữ gấp đôi.
- Android Java/Groovy, APK ARM64 debug; không ghép Unity vào bản APK này.
- ADB cho backup, `install -r`, hai lần force-stop/start, XML UI và ảnh chụp màn hình. Đối chiếu logcat crash của PID từng lần; không xóa logcat hệ thống.
- Python/subprocess/tarfile/hashlib/XML kiểm tra backup và SHA-256; không uninstall, clear data, chụp thêm ảnh, import ảnh hoặc tạo scan mới.
- Đã quan sát trực tiếp cả hai PNG; PASS không chỉ dựa vào việc có APK hay tên button trong source.

## Bằng chứng

Thư mục lượt chạy: `local_data/test_runs/stage1_retest_20261215T031156Z`.

- `analyze.log`, `flutter-tests.log`, `apk-build.log`.
- `device/result.json`, `device/first-launch.log`, `device/second-launch.log`.
- `device/first-0.png`, `device/second-0.png`, các XML UI và crash logs.
- `device/photos-before.json`, `device/photos-after.json`: cùng 8 ảnh và hash.
- `device/app_flutter-before.tar`: **177.441.792 bytes**, archive và ảnh bên trong được xác minh trước khi cài.
- `device/app-stage1-debug.apk`: **124.842.500 bytes**, SHA-256 `df1d697df0a50846c17087c2756ba038f07da942d1b4424955d94d55dda34389`, đã đối chiếu với base APK trên điện thoại.
- [Kết quả máy đọc được](../verification/retest-giai-doan-1-20261215.json).

Ảnh, APK và backup nằm trong `local_data/`, không đưa vào Git.

## Cách chạy lại

Chạy `dart analyze lib test integration_test`, `flutter test --no-pub`, rồi build APK debug ARM64. Dùng Flutter đã cấu hình trong máy; ở môi trường hiện tại các lệnh được gọi qua Dart executable và `flutter_tools.snapshot` để tránh lỗi wrapper `.bat`.

Sau khi build thành công, điện thoại được kết nối và mở khóa:

```powershell
.\.venv3d\Scripts\python.exe tools/testing/stage1_device_check.py --adb "C:\Android\Sdk\platform-tools\adb.exe" --device 138412552J008284 --apk build/app/outputs/flutter-apk/app-debug.apk --output local_data/test_runs/stage1_manual_retry/device
```

Chọn output **mới**. Script tự backup trước `install -r`, kiểm tra ảnh và hai lần khởi động, xuất ảnh/XML/result. `visualReviewPassed` ban đầu là false; phải xem ảnh chụp trước khi chốt kết quả toàn giai đoạn. Không dùng integration runner cũ có cơ chế gỡ app để thay cho quy trình này.

## Phạm vi và điểm dừng

Chỉ **Giai đoạn 1: PASS** trong lượt kiểm thử lại này. Không kiểm thử chụp thật hoặc nhập ảnh thư viện trên thiết bị; ca đó thuộc Giai đoạn 4. Không nghiệm thu backend, tái tạo vật thể, Unity/GLB hoặc workflow toàn hệ thống.

Cảnh báo Kotlin 2.4.10 của toolchain vẫn có nhưng build đạt; không phải Kotlin source mới trong app. Chưa bắt đầu lượt kiểm thử lại Giai đoạn 2.
