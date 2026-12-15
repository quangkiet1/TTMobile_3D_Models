# Giai đoạn 1 — Project Flutter và trang chủ

Ngày kiểm tra: 10/12/2026, múi giờ Asia/Saigon.

Đã tiếp tục từ project hiện có, build debug và khởi chạy thành công trên điện thoại thật TECNO CM5 (Android 16/API 36, arm64). Đã quan sát ảnh chụp màn hình trang chủ và bấm thử cả hai nút qua SDK ADB sau khi người dùng mở khóa điện thoại.

## Phạm vi đã làm

- Tách điểm khởi chạy, cấu hình app và màn hình trang chủ.
- Trang chủ tiếng Việt gồm **Quét bằng camera** và **Chọn ảnh từ thư viện**.
- Hai nút hiện mở thông báo rõ chức năng chưa được triển khai; **Đã hiểu** đóng thông báo. Chưa gọi camera, thư viện hay backend, chưa tạo kết quả 3D.
- Chuẩn bị thư mục dữ liệu, API và lưu trữ bằng `.gitkeep`, chưa viết dịch vụ giả hoặc xử lý ảnh thuộc giai đoạn sau.
- Đổi tên hiển thị Android thành **Quét vật thể 3D**.
- Cập nhật bài kiểm tra app đếm số cũ thành kiểm tra trang chủ, thông báo của hai nút và đóng thông báo.
- Bổ sung hướng dẫn VS Code/PowerShell trong README.

## Tệp tạo hoặc sửa

| Tệp | Nội dung |
| --- | --- |
| `lib/main.dart` | Gọi `Object3DScannerApp` |
| `lib/app.dart` | MaterialApp, tiêu đề, màu chủ đạo và trang chủ |
| `lib/screens/home_screen.dart` | Hai nút, thông báo giới hạn, bố cục cuộn có SafeArea |
| `lib/models/.gitkeep` | Giữ thư mục dành cho model dữ liệu |
| `lib/services/api/.gitkeep` | Giữ thư mục dành cho API |
| `lib/services/storage/.gitkeep` | Giữ thư mục dành cho lưu trữ |
| `android/app/src/main/AndroidManifest.xml` | Nhãn ứng dụng Android |
| `test/widget_test.dart` | Kiểm tra trang chủ và thao tác hai nút |
| `README.md` | Phạm vi, cấu trúc và cách chạy/kiểm tra |
| `docs/giai-doan-1.md` | Báo cáo này |

`pubspec.yaml` và `pubspec.lock` đã được xử lý khi kiểm tra dependency; cấu hình cuối giữ `material_ui: ^1.1.0`, lockfile chọn `material_ui 1.13.0`. Không thêm package mới cho tính năng của Giai đoạn 1 và không nâng các package khác ngoài nhu cầu giai đoạn này.

## Kết quả thực tế

| Kiểm tra | Kết quả |
| --- | --- |
| `flutter devices` | Nhận TECNO CM5; đã cấp quyền USB debugging |
| `flutter pub get` | Thành công; thông báo 5 package có bản mới ngoài constraint không phải lỗi |
| `dart format lib test` | Thành công |
| `flutter analyze` sau sửa | **No issues found!** |
| `flutter test` | **All tests passed!**, 1 bài kiểm tra |
| `flutter run -d 138412552J008284 --no-pub` | Build debug thành công; Gradle assembleDebug khoảng 29 giây |
| Cài APK | Thành công, khoảng 10.9 giây |
| Khởi chạy | Flutter kết nối Dart VM Service, đồng bộ file thành công; tiến trình app đã chạy trên TECNO |
| Trang chủ thật | Quan sát đủ tiêu đề, hai nút, thông báo bản thử nghiệm; không thấy tràn hoặc cắt chữ trên cấu hình màn hình hiện tại |
| Nút camera | Bấm trên điện thoại: hiện đúng thông báo chưa thể chụp/tạo phiên quét; đóng được |
| Nút thư viện | Bấm trên điện thoại: hiện đúng thông báo chưa thể nhập ảnh/tạo phiên quét; đã gửi thao tác đóng để trở về trang chủ |

Lần phân tích đầu phát hiện 4 cảnh báo deprecated do đổi sang `package:flutter/material.dart`. Kiểm tra SDK cài thực tế và tài liệu chính thức xác nhận Flutter 3.50 chuyển Material sang `material_ui`; đã khôi phục package có sẵn và sửa import. Không tắt cảnh báo để che lỗi. Bản `material_ui 1.13.0` yêu cầu Dart ^3.13.0 và Flutter >=3.47.0, phù hợp Dart 3.14.0/Flutter 3.50.1 trên máy. Phân tích và test cuối đều đạt.

Ảnh chụp đầu tiên bị đen vì điện thoại đang Dozing và khóa; không dùng ảnh đó làm bằng chứng giao diện hoạt động. Sau khi người dùng xác nhận đã mở khóa, đã chụp lại và kiểm tra:

- `build/stage1/home.png`
- `build/stage1/camera-dialog.png`
- `build/stage1/gallery-dialog.png`

Các ảnh này và APK `build/app/outputs/flutter-apk/app-debug.apk` nằm trong `build/`, đã được `.gitignore` loại trừ. Không đưa ảnh màn hình điện thoại vào source.

## Cách chạy lại trong VS Code

Mở thư mục project, chọn **Terminal → New Terminal**, dùng PowerShell:

```powershell
flutter pub get
flutter analyze
flutter test
flutter devices
flutter run -d 138412552J008284
```

ID trên là điện thoại đang kiểm tra, chỉ nằm trong hướng dẫn. Nếu đổi điện thoại, lấy ID mới từ `flutter devices`; không có ID thiết bị, IP backend hoặc đường dẫn cá nhân hardcode trong source Dart.

Trên điện thoại: mở khóa, kiểm tra trang **Quét vật thể 3D**, bấm từng nút rồi **Đã hiểu**. Khi đang chạy bằng terminal, `r` để hot reload; `d` để ngắt debugger và giữ app chạy; `q` để kết thúc phiên chạy.

## Giới hạn và điểm dừng

Chưa thấy lỗi Flutter hoặc crash trong phạm vi kiểm tra Giai đoạn 1. Log Android debug có cảnh báo bỏ qua 66/73 khung hình lúc khởi chạy/mở khóa và các log hiệu năng của hãng; chưa đo hiệu năng bằng bản profile/release, không kết luận app đã tối ưu. Việc build, chạy và quan sát giao diện chỉ được kiểm chứng trên TECNO CM5/cấu hình màn hình hiện tại; chưa kiểm chứng các thiết bị khác.

Chưa triển khai hoặc kiểm thử nhập ảnh, camera, pipeline photogrammetry, backend hoặc viewer 3D. Các cảnh báo môi trường Windows desktop/ADB từ Giai đoạn 0 chưa cần thay cấu hình để chạy Android trong lần này.

Giai đoạn 2 phải chứng minh tạo mesh có texture và GLB từ bộ ảnh thật trước khi triển khai các bước tiếp theo. Dừng tại Giai đoạn 1, chờ người dùng nhắn **“tiếp tục”**.

Tài liệu đã đối chiếu: [hướng dẫn chuyển Material sang material_ui](https://docs.flutter.dev/release/breaking-changes/material-ui-and-cupertino-ui), [package material_ui chính thức](https://pub.dev/packages/material_ui), [gỡ lỗi Flutter](https://docs.flutter.dev/testing/debugging).
