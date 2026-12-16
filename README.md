# Thư viện mô hình 3D Android · CMP177

Ứng dụng Flutter để trưng bày, nhập và xem GLB ngoại tuyến. Thư viện không cần backend: chuẩn bị GLB bằng công cụ bên ngoài rồi nhập vào app. Luồng **Video → PC LAN trong app** vẫn dùng server **MOCK** của Mốc 2. [Mốc 3](docs/scan-pipeline-m3.md) đã kiểm thử lại đạt; [Mốc 4](docs/scan-pipeline-m4.md) đã dựng GLB thật trên CPU và mở trên TECNO, nhưng kết quả còn thiếu bề mặt nên **chưa nghiệm thu chất lượng scan vật thể**. [Hướng dẫn app Mốc 2](docs/scan-pipeline-m2.md).

## Chạy và build

Máy đã có Flutter 3.50.1 / Dart 3.14.0, Android SDK ở C:/Android/Sdk. Chạy từ VS Code với cấu hình **Android · Thư viện GLB** hoặc tại root project:

```powershell
flutter pub get
flutter analyze
flutter test
flutter run -d 138412552J008284
flutter build apk --debug --target-platform android-arm64
```

APK nằm ở `build/app/outputs/flutter-apk/app-debug.apk`. Bản debug dùng chữ ký debug, phù hợp demo môn học. Máy Windows chưa bật quyền symlink có thể cần đặt `$env:FLUTTER_WINDOWS='false'` và `$env:FLUTTER_LINUX='false'` trong terminal khi chỉ build Android.

App dùng Android System WebView hỗ trợ WebGL. Khi cập nhật bản có dữ liệu cũ, sao lưu documents rồi dùng `adb install -r`. Không cần khởi động backend để sử dụng thư viện mới.

## Cách demo

1. Mở **Thư viện 3D**, chọn mẫu **Khối hộp · Cesium**.
2. Kéo một ngón để xoay, chụm/tách hai ngón để thu phóng hoặc dùng nút. Chọn nút đặt lại góc nhìn để quay về ban đầu.
3. Xuất mô hình từ công cụ bên ngoài thành **glTF Binary (.glb)** với texture nhúng, không dùng Draco/Meshopt/KTX2. Chép tệp gốc qua USB vào **Download** trên điện thoại hoặc tải tệp về thư mục đó. File `.gltf` đi kèm nhiều ảnh rời cần được xuất lại thành GLB tự chứa trước khi nhập.
4. Trong app chọn **Nhập mô hình**, chọn tệp `.glb`. App sao chép dữ liệu từ content URI vào bộ nhớ riêng và mở tệp vừa nhập.
5. Quay lại danh sách, đóng/mở app để xác nhận mô hình còn trong thư viện. Menu của mô hình đã nhập cho phép đổi tên hoặc xóa sau khi xác nhận.
6. Tắt Internet để xem lại GLB đã lưu. Khôi phục mạng sau demo nếu cần.

## Kiến trúc

- `lib/app.dart` mở danh sách `lib/library/library_screen.dart`.
- `lib/library/library_store.dart` kiểm tra GLB, sao chép tệp, lưu tên/thời điểm/kích thước/hash trong `model_library_v1`. Dữ liệu model và metadata nằm trong bộ nhớ riêng của app, lưu qua nhiều lần khởi động.
- `lib/library/viewer_screen.dart` dùng renderer JS được đóng gói trong `model_viewer_plus` và `webview_flutter`. `LocalModelServer` chỉ phục vụ trang viewer, JS và model được chọn trên loopback của điện thoại. HTTP được cấu hình cho localhost và 127.0.0.1.
- Java `MainActivity` dùng Android Storage Access Framework và `ContentResolver`, xử lý cả content URI có quyền đọc tạm thời.

Các package trực tiếp phục vụ luồng mới có phiên bản thực tế trong `pubspec.lock`: `model_viewer_plus 1.10.0`, `webview_flutter 4.14.1`, `path_provider 2.1.6`, `crypto 3.0.8` và `material_ui 1.13.0`. Giá trị `^1.1.0` trong pubspec là ràng buộc phiên bản của material_ui, không phải phiên bản đang được khóa. Luồng nhập dùng cầu nối Java sẵn của project, không thêm plugin chọn tệp.

## Giới hạn

GLB 2.0 tối đa 100 MiB, chứa mesh và tài nguyên nhúng. Chưa hỗ trợ GLB phụ thuộc file ảnh ngoài hoặc nén Draco, Meshopt, KTX2 cần bộ giải mã bổ sung. Khi xuất từ Tripo3D, chọn GLB tự chứa và tắt các dạng nén đó nếu có. Tệp hỏng hoặc quá lớn được báo lỗi; hiệu năng phụ thuộc số mặt và texture của mô hình.

Mô hình được sao chép vào bộ nhớ riêng nên vẫn mở được sau khi xóa bản trong Downloads. Xóa trong app chỉ xóa bản của thư viện, không xóa file nguồn trong Downloads. Gỡ ứng dụng hoặc xóa dữ liệu ứng dụng sẽ mất thư viện; hãy giữ GLB gốc để nhập lại. Mô hình mẫu không có menu đổi tên/xóa. Kiểm tra cấu trúc đầu vào không thay thế trình xác thực glTF đầy đủ; mô hình không tương thích vẫn có thể bị renderer từ chối.

## Kịch bản thuyết trình khoảng 3 phút

1. **0:00–0:30:** Giới thiệu thư viện GLB offline, phân biệt mô hình mẫu và mô hình đã nhập.
2. **0:30–1:10:** Mở mẫu; kéo để xoay, phóng to/thu nhỏ và đặt lại góc nhìn.
3. **1:10–1:50:** Nhập một GLB đã chuẩn bị trong Downloads, xem hình và texture. Giải thích mô hình được tạo bằng công cụ bên ngoài.
4. **1:50–2:20:** Đổi tên bản nhập; mở hộp xóa rồi chọn Hủy để chứng minh có xác nhận.
5. **2:20–2:50:** Tắt mạng, đóng/mở app và xem lại bản nhập để chứng minh lưu cục bộ. Khôi phục mạng.
6. **2:50–3:00:** Nêu giới hạn GLB 100 MiB và WebView/WebGL. Chỉ xóa bản demo nếu cần, giữ mô hình gốc.

## Kiểm thử và bàn giao

Chạy `flutter analyze` và `flutter test` trước khi build. Bộ kiểm thử kho/giao diện nằm trong `test/library_store_test.dart` và `test/library_screen_test.dart`; các bài kiểm thử scanner lịch sử vẫn được giữ riêng về phạm vi.

Kiểm tra thủ công trên điện thoại: nhập GLB hợp lệ → xem và điều khiển → đổi tên (thử cả tên rỗng) → Hủy xóa → đóng/mở lại → xem khi không có Internet → nhập GLB hỏng → xác nhận xóa bản demo. Đối chiếu file nguồn trong Downloads còn nguyên và các mô hình khác không bị ảnh hưởng.

`tools/testing/library_phone.py` lưu XML/ảnh của app hoặc trình chọn tệp vào `local_data/test_runs/`. Script `tools/testing/library_device_regression.py` dành cho môi trường TECNO của project, cần một bản sao lưu `phone-before.tar` và mô hình kiểm thử mới mang tiền tố `CMP177_`; script từ chối sửa mô hình đã có trong bản sao lưu. Nó thử mất file/khôi phục và ngoại tuyến, tự phục hồi file và mạng sau thử. Không chạy script đó vào mô hình cá nhân.

Mô hình mẫu Box do Cesium tạo, © 2017 Cesium, CC BY 4.0. [Nguồn và giấy phép](assets/models/ATTRIBUTION.md).

## Mã nguồn trước khi đổi kiến trúc

Luồng scan từ **một video qua PC LAN** được phát triển trên nhánh `feature/scan-pipeline`: [Mốc 0 — khảo sát](docs/scan-pipeline-m0.md), [Mốc 1 — backend MOCK](docs/scan-pipeline-m1.md), [Mốc 2 — app kết nối, video/job/GLB và kết quả máy thật](docs/scan-pipeline-m2.md), [Mốc 3 — chọn khung thật, giới hạn tài nguyên và báo cáo](docs/scan-pipeline-m3.md), [Mốc 4 — pipeline CPU thật và các phép thử chưa đạt độ phủ](docs/scan-pipeline-m4.md). GLB mẫu luôn có nhãn MOCK. Thư viện GLB hiện có vẫn dùng ngoại tuyến.

Checkpoint Git `51258d5` lưu trạng thái scan/Unity/backend trước khi chuyển. `lib/legacy_scan_app.dart` giữ điểm vào Flutter cũ. Các dependency và phần mã lịch sử được giữ để kiểm thử hồi quy. Luồng khởi động hiện tại mở thư viện, từ đó có lối vào video MOCK mới; backend/worker được tái sử dụng cho luồng LAN. Unity chỉ được include trong Gradle khi chủ động truyền `-PenableLegacyUnity`; không tham gia viewer thư viện hiện tại.

[Báo cáo từng giai đoạn và kiểm thử mới ngày 17/12/2026](docs/offline-library-stages.md). [Kết quả có cấu trúc](docs/verification/offline-library-20261217.json). Các báo cáo scan trước đây thuộc kiến trúc cũ.
