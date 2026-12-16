# Đánh giá và tích hợp các gói pub.dev — 16/12/2026

Đã kiểm chứng `model_viewer_plus 1.10.0`, thêm `exif 3.3.0` và `share_plus 13.3.1`, build/cài bản mới và thử trên TECNO CM5 Android 16. Các chức năng được chọn PASS trong phạm vi dưới đây. **Giai đoạn 2 vẫn FAIL với 8 ảnh vật thể riêng; không tạo GLB thay thế.**

[JSON kết quả](../verification/pubdev-packages-20261216.json) · [Hướng dẫn thao tác](../huong-dan-chay-va-test.md) · [Việc còn lại](../kiem-thu-va-viec-can-lam.md).

## Khảo sát và quyết định

| Gói / bản khảo sát | Quyết định | Lý do và phạm vi |
| --- | --- | --- |
| [model_viewer_plus 1.10.0](https://pub.dev/packages/model_viewer_plus) | Giữ và kiểm chứng trên máy thật | Gói hỗ trợ GLB/glTF qua web component trong WebView. Project đã có gói này; dùng JS đóng gói sẵn trong WebView có kiểm soát, không thay bằng widget trực tiếp. |
| [exif 3.3.0](https://pub.dev/packages/exif) | Cài và tích hợp | Đọc thông tin camera/tiêu cự để người dùng đối chiếu ảnh và camera đã dùng. Không ước lượng camera pose hoặc sửa được SfM. |
| [share_plus 13.3.1](https://pub.dev/packages/share_plus) | Cài và tích hợp | Mở bảng xuất/chia sẻ tệp của Android cho đúng GLB đã tải và kiểm tra. |
| [connectivity_plus 7.3.2](https://pub.dev/packages/connectivity_plus) | Chưa cài | Trạng thái Wi-Fi/USB không chứng minh FastAPI hoạt động. Giữ phép kiểm tra health và watcher USB đang có. |
| [image 4.13.1](https://pub.dev/packages/image) | Chưa cài | Chưa có nhu cầu bổ sung ngoài thumbnail native và pipeline ảnh Python hiện có. |
| [wakelock_plus 1.8.2](https://pub.dev/packages/wakelock_plus) | Chưa cài | Chưa có yêu cầu giữ màn hình sáng được giới hạn rõ trong sản phẩm; gói không bảo đảm worker chạy nền. |

Đây là khảo sát theo nhu cầu hiện tại, không phải kiểm kê mọi gói trên pub.dev. Các gói hoãn chưa được cài hoặc chạy thử. Backend vẫn Python/FastAPI; mã Android do project viết vẫn Java/Groovy. `share_plus` có toolchain Kotlin của thư viện bên ngoài theo phạm vi đã thống nhất; không thêm source `.kt`/`.kts` của ứng dụng.

## Cách tích hợp

**Hiển thị 3D.** `LocalModelServer` phục vụ trang cố định, JS từ asset của `model_viewer_plus` và GLB đã xác minh trên loopback của điện thoại. Không tải renderer từ CDN. Unity vẫn là trình xem mở mặc định; khi Back về Flutter, có nút **Xem 3D ngay trong ứng dụng**. Việc xem GLB cục bộ không cần FastAPI đang chạy. Phép thử đã thực hiện khi trang chủ báo chưa kết nối backend; không ngắt mạng toàn điện thoại.

**Thông tin camera.** `PhotoCameraInfo.inspect` kiểm tra kích thước/hash ảnh và chạy đọc EXIF trong isolate. Chỉ trả hãng, model, tiêu cự và tiêu cự tương đương 35 mm; không hiển thị GPS/ngày chụp/toàn bộ metadata. Ảnh không có EXIF vẫn được giữ để xử lý. Nút thông tin nằm trong trang xem ảnh. Bước này chỉ đọc, không ghi lại ảnh hoặc thay thông số backend.

**Xuất GLB.** Chi tiết phiên thành công có nút **Xuất GLB**. Trước khi gọi `SharePlus.instance.share`, app kiểm tra trạng thái phiên, scanId, tên file, kích thước, SHA-256 và cấu trúc GLB. Mất/hỏng file hoặc phiên thất bại không được xuất. Dữ liệu đối chứng giữ nhãn trong tiêu đề. App mở bảng hệ thống để người dùng chọn đích; kết quả từ hệ thống không phải bằng chứng người nhận đã nhận được file.

Source chính: `lib/services/photo_camera_info.dart`, `lib/widgets/photo_camera_info_sheet.dart`, `lib/services/model_exporter.dart`, `lib/screens/scan_history_screen.dart`, `lib/screens/model_viewer_screen.dart`.

## Kiểm thử và bằng chứng

Thư mục bằng chứng: `local_data/test_runs/pubdev_packages_20261216/`.

| Ca thử | Kết quả | Bằng chứng |
| --- | --- | --- |
| Resolve dependencies | PASS | `pub-get-android.log`, lockfile và bản sao trước khi thay đổi |
| Dart analyze | PASS, No issues found | `analyze-final.log` |
| Hồi quy Flutter | **63/63 PASS** | `flutter-regression.jsonl` |
| Lượt kiểm thử tập trung | **9/9 PASS** | `package-tests-fixed.log`: 8 ca nằm trong 63 ca trên, cộng 1 kiểm tra riêng dữ liệu thật; không cộng thành 72 ca độc lập |
| EXIF trên 8 ảnh thật ở máy tính | PASS | `actual-photo-exif.json`: cả 8 ảnh TECNO CM5, 5.56 mm, 23 mm; hash không đổi |
| Giao diện EXIF trên TECNO | PASS | `device/ui/photo_camera_info.png` và XML; đối chiếu đúng các trường trên |
| Build và kiểm tra APK | PASS, 9/9 điều kiện | `build-apk.log`, `apk-verification.json` |
| Sao lưu, install-r, hai lần mở trang chủ | PASS, đã xem ảnh màn hình | `device_install/result.json`, `first-0.png`, `second-0.png`; không uninstall/clear data |
| Unity sau khi thêm plugin | PASS smoke, đúng scan B | `unity-smoke.log`: OBJECT3D_VIEWER_READY; không chạy lại toàn bộ bộ kiểm thử Unity |
| model_viewer_plus thật trên TECNO | PASS texture và tương tác nút | `model-viewer-device.json`, `model-viewer-controls.json`, ảnh ready/zoom/rotated/reset |
| share_plus native | PASS mở bảng hệ thống và hủy | `share-device.json`, `device/ui/share_cancelled.png`; không chọn đích, không gửi tệp |
| Toàn vẹn dữ liệu cuối lượt | PASS | `device-final-integrity.json`: 8 ảnh/batch và **13 file lịch sử** kể cả `.bak` giữ nguyên; installed APK đúng hash |
| Khôi phục cài đặt thiết bị | PASS | `power-session.json`: setting giữ sáng USB tạm thời đã khôi phục từ 2 về 0 |

Thông số renderer: radius 22.494458 → phóng 17.995567 → thu 22.494458; xoay theta 0 → 0.392699 rad; reset về theta 0 và radius ban đầu. Helper chỉ chấp nhận sự kiện camera mới sau mỗi thao tác, tránh nhận nhầm log cũ. Đã quan sát ảnh texture trước/sau xoay và reset.

GLB đối chứng B: scan `833c4b6d-ed9e-4a94-82c2-a808caa12de4`, 5.342.296 byte, 99.936 tam giác, SHA-256 `31b5f6a1318dbe647b4a2883796358b7bbea8a90a098f95723dec07665b387b2`. Đây là kết quả dựng từ ảnh công khai Sceaux đã có nhãn, không phải vật thể trong bộ 8 ảnh điện thoại.

APK mới: `build/app/outputs/flutter-apk/app-debug.apk`, **183.996.627 byte**, SHA-256 **`b7b4bbacf841149271eed7f0bdb30622fb67fa73e7116adfb1d9107dabea6cd1`**. Bản lưu bất biến trong `device_install/app-stage1-debug.apk`; tên file do dùng lại helper sao lưu Giai đoạn 1, nội dung là bản mới có Unity và các gói trên.

## Lỗi gặp và cách xử lý

1. Pub thêm phụ thuộc thành công nhưng bước sinh symlink cho desktop Windows thất bại vì thiếu quyền. Chạy lại với `FLUTTER_WINDOWS=false`, `FLUTTER_LINUX=false` trong riêng tiến trình build Android; pub get hoàn tất. Không bật Developer Mode toàn hệ thống. Desktop chưa được kiểm chứng.
2. Test HTTP của JS đóng gói ban đầu bị Flutter test harness thay HttpClient và trả 400. Test dùng `HttpOverrides` riêng trong phạm vi thử loopback thật; đã kiểm tra lại bytes JS/GLB và PASS. Không thay logic HTTP sản phẩm để né lỗi test.
3. Helper tap quá sớm sau Back từ Unity, lúc cây accessibility Flutter chưa sẵn sàng. Đã xác nhận lại trang Flutter và thao tác tiếp thành công; helper bổ sung chờ đúng nhãn trước khi tap. Đây là đồng bộ phép thử, không phải lỗi tải mô hình.
4. Bốn cảnh báo thiếu ngoặc trong Dart đã sửa; analyze và toàn bộ hồi quy chạy sau sửa đều PASS.

## Tái chạy và phạm vi còn thiếu

Tại root project, chạy bằng Flutter SDK hiện có (đường dẫn dưới đây của máy này):

```powershell
$env:FLUTTER_WINDOWS='false'
$env:FLUTTER_LINUX='false'
$dartSdk='C:/Users/new pc/Flutter/flutter/bin/cache/dart-sdk/bin/dart.exe'
$flutterTool='C:/Users/new pc/Flutter/flutter/bin/cache/flutter_tools.snapshot'
& $dartSdk $flutterTool pub get
& $dartSdk $flutterTool analyze lib test integration_test
& $dartSdk $flutterTool test --no-pub
& $dartSdk $flutterTool test --no-pub test/photo_camera_info_test.dart test/model_exporter_test.dart test/bundled_model_viewer_test.dart tools/testing/package_data_probe_test.dart
```

Hai biến platform chỉ áp dụng trong terminal này; trên máy có symlink hoạt động không cần dùng. Test cuối cần đúng bộ dữ liệu thật đang lưu cục bộ; bộ unit mặc định không phụ thuộc các ảnh riêng đó. Lệnh build/cài an toàn nằm trong hướng dẫn chung. Helper `pubdev_device_checks.py` dành riêng TECNO và GLB B ở lượt này, không phải runner tổng quát; nó từ chối ghi đè báo cáo. `summarize_pubdev_checks.py` tổng hợp bằng chứng hiện có, không chạy lại thiết bị.

Chưa thử gửi thật sang ứng dụng nhận hoặc lưu file tại đích; chưa xác nhận mọi đích xử lý MIME GLB. Chưa kiểm thử iOS/web/Windows, release, file rất lớn hoặc độ bền dài hạn. Chưa chạy lại backend và bộ Unity đầy đủ vì không sửa hai phần đó trong lượt này. Các kết quả Giai đoạn 3 ngày 15/12 vẫn là bằng chứng lịch sử trên APK cũ.

Bước nghiên cứu tiếp theo của Giai đoạn 2 vẫn theo [khảo sát tính khả thi](khao-sat-kha-thi-giai-doan-2-20261216.md): đánh giá ghép camera/hình học trên 8 ảnh hiện có, giữ nguyên tiêu chí chất lượng và giới hạn chụp thủ công 9 ảnh. Các gói Flutter nêu trên không thực hiện COLMAP/OpenMVS hoặc tái tạo phần vật thể không được quan sát.
