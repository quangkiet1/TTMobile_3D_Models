# Thư viện GLB ngoại tuyến · Báo cáo từng giai đoạn

Đợt đầu ngày 16/12/2026: Giai đoạn 1–5 đã thực hiện trên TECNO CM5 Android 16/API 36 với mẫu Box của Cesium, CC BY 4.0. Bằng chứng đợt đầu nằm trong `local_data/test_runs/glb_library/`. Kết quả cập nhật ngày 17/12/2026 với mô hình sói thật nằm ở cuối báo cáo; các số liệu APK/test ngày 16 bên dưới là lịch sử.

## Giai đoạn 1 — PASS

Đã đọc cấu trúc, README, pubspec, Git, Unity và FastAPI. Công cụ thực tế là Flutter 3.50.1, Dart 3.14.0 và Android SDK ở C:/Android/Sdk. Mốc Git `51258d5` lưu mã scan trước chuyển kiến trúc.

Điểm vào hiện tại là lib/main.dart → lib/app.dart → lib/library/library_screen.dart. Mã scanner cũ được giữ, có điểm vào lib/legacy_scan_app.dart. Màn hình/worker/API cũ ở lib/screens, lib/services, backend, unity và tools/photogrammetry. Gradle mặc định không include Unity. VS Code chạy trực tiếp Flutter.

Java MainActivity dùng Storage Access Framework thay cầu nối Unity. Nhãn app là Thư viện 3D, bỏ quyền camera. APK đã kiểm tra không chứa libunity.so hoặc libil2cpp.so. Các dependencies cũ còn để kiểm thử hồi quy legacy source; chưa dọn toàn bộ mã lịch sử.

## Giai đoạn 2 — PASS

Đã khai báo assets/models/Box.glb trong pubspec, tạo danh sách và viewer. Box © 2017 Cesium, giấy phép CC BY 4.0, nguồn ghi tại assets/models/ATTRIBUTION.md và trên giao diện.

Renderer dùng JS đóng gói trong model_viewer_plus 1.10.0 và webview_flutter 4.14.1. Trang, script và GLB được phục vụ qua loopback của điện thoại. HTTP chỉ cho localhost/127.0.0.1. Đã mở mẫu trên TECNO, quan sát mesh thật tại sample_loaded.png. sample-controls.json xác nhận camera mới sau phóng, thu, xoay và reset.

## Giai đoạn 3 — PASS

Nút Nhập mô hình mở Android ACTION_OPEN_DOCUMENT. Provider có thể gán GLB kiểu application/octet-stream, vì vậy picker nhận MIME này và model/gltf-binary, sau đó Java yêu cầu tên .glb. ContentResolver sao chép bytes từ content URI, giới hạn 100 MiB. Flutter kiểm tra và lưu vào documents/model_library_v1. Metadata từng model gồm tên, thời điểm, kích thước và SHA-256, được ghi qua tệp tạm/backup.

Đã nhập CMP177_Box.glb từ Downloads bằng picker thật và mở được bản nhập. imported_box.png lưu bằng chứng. Tệp hỏng báo lỗi header trong invalid_import.png và không xuất hiện trong thư viện.

Đã xóa bản Downloads do phép thử tạo, force-stop app, bật chế độ máy bay và tắt Wi-Fi. Android báo Active default network: none. Sau mở lại, model nhập vẫn hiện và renderer sẵn sàng. offline-result.json và offline_imported_ready.png ghi kết quả. Đã khôi phục mạng theo offline-device-settings.json.

Ba unit tests mới kiểm tra nhập/phục hồi sau xóa nguồn, đổi tên/xóa, tệp sai đuôi/hỏng/quá lớn, model bị đổi/mất và bảo vệ sample.

## Giai đoạn 4 — PASS trong các ca đã thử

Giao diện tiếng Việt phân biệt mẫu và model nhập, có tên và hướng dẫn cử chỉ ngắn. Đổi tên model nhập thành DemoGLB thành công. Hủy xóa giữ model; xác nhận xóa bỏ model nhập và giữ mẫu. Bằng chứng gồm renamed_library.png, delete_confirmation.png, delete_cancelled.png và after_delete.png. Hiện thiết bị chỉ còn mẫu sau khi xóa bản nhập của ca thử.

Landscape hiển thị model và điều khiển, đã xem trực tiếp viewer_landscape.png. Back và mở xen kẽ sample/model nhập đều đạt. Cài đặt xoay màn hình được khôi phục theo rotation-settings.json. Kho không có model nhập vẫn mở mẫu. Kho rỗng sau xóa được xác nhận ở unit test. Chưa khảo sát mọi máy/cỡ màn hình.

## Giai đoạn 5 — PASS trong phạm vi debug TECNO

- Dart analyze lib/test/integration_test sạch. 69/69 Flutter tests đạt, gồm 3 test kho GLB mới và 66 test legacy. tests.jsonl lưu kết quả từng ca.
- APK debug ARM64 build và cài được. Kích thước 100.219.291 byte, SHA-256 `55dc2f8931cc7fa46367196af112d4852005a61885cd7f3b40695566677b4986`. Tệp tại build/app/outputs/flutter-apk/app-debug.apk.
- Trước cài đã sao lưu 160.928.768 byte tại phone-before.tar, dùng install-r. Sau thử, 49 tệp dữ liệu cũ gồm ảnh/bản nháp/lịch sử/model/fixture giữ nguyên hash. Cache mã Flutter được cập nhật theo APK. final-integrity.json xác nhận APK đã cài đúng hash, không có fatal crash trong lượt thử.
- Build đầu lỗi BOM UTF-8 trong Java mới; đã sửa thành UTF-8 không BOM và build lại đạt. Các cảnh báo Dart đã sửa. Toolchain còn cảnh báo Kotlin 2.4.10 của dependency cũ cần cập nhật về sau, hiện không chặn build.
- Chưa thử GLB Tripo3D cụ thể, release build hoặc sử dụng dài hạn. Chỉ hỗ trợ GLB tự chứa dưới 100 MiB, không dùng Draco/Meshopt/KTX2 cần decoder bổ sung.

## File thay đổi và phục hồi

- lib/app.dart, lib/legacy_scan_app.dart, lib/library/library_screen.dart, library_store.dart và viewer_screen.dart.
- lib/services/local_model_server.dart đổi alt text sang mô hình 3D.
- android/settings.gradle, manifest main/debug, Java MainActivity.
- pubspec.yaml, assets/models/Box.glb và ATTRIBUTION.md, .vscode/launch.json, README.
- test/widget_test.dart đổi import sang điểm vào legacy, test/library_store_test.dart mới và tools/testing/library_phone.py.

Xem điểm vào cũ bằng `git show 51258d5:lib/app.dart`. Khôi phục scanner đầy đủ cần khôi phục cả Java MainActivity/Gradle/manifest từ checkpoint. Tránh reset toàn workspace khi có thay đổi chưa lưu. Mã/dữ liệu cũ vẫn còn trong thư mục lịch sử và bản sao lưu.

Tên thư mục và package ID được giữ để cập nhật app có dữ liệu. Tên hiển thị và phạm vi mới là thư viện mô hình 3D. README có hướng dẫn chạy, build, nhập GLB và demo.

## Cập nhật Giai đoạn 4–5 ngày 17/12/2026

**Kết luận: PASS trong phạm vi thư viện GLB debug trên TECNO CM5.** Giữ nguyên luồng nhập/xem/lưu đã có. Không thêm chức năng dựng hình, backend, AR hoặc API trả phí. Kết luận này thuộc kiến trúc thư viện ngoại tuyến mới; không thay thế kết luận FAIL của photogrammetry trong các báo cáo scanner lịch sử.

### Công nghệ và phiên bản thực tế

Đã đọc Flutter cache version và `pubspec.lock`: Flutter **3.50.1**, Dart **3.14.0**, material_ui **1.13.0**, model_viewer_plus **1.10.0**, webview_flutter **4.14.1**, path_provider **2.1.6**, crypto **3.0.8**. Không thêm dependency. Renderer tiếp tục dùng JavaScript đóng gói sẵn, WebView và HTTP loopback. Java Storage Access Framework tiếp tục đảm nhiệm nhập tệp; không làm lại viewer/Unity.

### Thay đổi và cách giải quyết

- `lib/library/library_screen.dart`: giải thích khi chưa có mô hình nhập dù vẫn có mẫu; hiển thị đúng KiB/MiB; kiểm tra tên rỗng ngay trong hộp thoại, giữ hộp thoại để sửa; nạp lại danh sách nếu thao tác quản lý tệp lỗi. Cho phép truyền store trong kiểm thử.
- `lib/library/library_store.dart`: định dạng dung lượng dùng chung; việc xóa có thể gọi lại để dọn nốt thư mục `.deleted` sau gián đoạn, không tác động các mô hình khác.
- `lib/library/viewer_screen.dart`: trạng thái tải/sẵn sàng rõ ràng, dung lượng nhất quán; bỏ qua thông báo ready đến muộn sau khi đã lỗi để điều khiển không bị bật sai.
- `test/library_screen_test.dart`: kiểm tra danh sách chưa có bản nhập trên màn hình nhỏ, mẫu không có menu sửa, đổi tên rỗng/hợp lệ, Hủy xóa và xác nhận xóa.
- `test/library_store_test.dart`: thêm ca xóa bị gián đoạn, thử lại, bảo toàn mô hình khác.
- `tools/testing/library_phone.py`: thêm thư mục bằng chứng riêng cho từng đợt, giữ bằng chứng cũ.
- `tools/testing/library_device_regression.py`: thử mất tệp trên bản demo mới, phục hồi và thử mở lại; khởi động lại khi ngoại tuyến và mở nhiều mô hình. Script có kiểm tra mô hình chưa tồn tại trong bản sao lưu và phục hồi tệp/mạng bằng finally.
- `README.md`: hướng dẫn chuẩn bị GLB bên ngoài, chạy/build, lưu/xóa cục bộ, giới hạn, phiên bản khóa chính xác và kịch bản demo khoảng 3 phút.

### Kết quả từng phép kiểm tra

Bằng chứng mới: `local_data/test_runs/library_finish_20261217/`. Máy thật: TECNO CM5, Android 16/API 36, serial `138412552J008284`.

| Phép kiểm tra | Kết quả | Bằng chứng |
| --- | --- | --- |
| flutter analyze sau thay đổi cuối | PASS, không có issue | `analyze-final.log` |
| Toàn bộ Flutter tests | PASS **72/72**, gồm 6 ca thư viện và 66 ca legacy | `tests.log` |
| Build APK debug ARM64 | PASS | `build.log`, `versions-apk.json` |
| Cài đè giữ dữ liệu | PASS, `adb install -r`, SHA APK trên máy khớp bản build | `installed-and-settings.json` |
| Danh sách, phân biệt mẫu/bản nhập/dung lượng | PASS trên máy thật; trạng thái chưa có bản nhập kiểm tra bằng widget test | `new-library.png`, `library_screen_test.dart` |
| Nhập GLB qua DocumentsUI, tự mở bản sao | PASS với `CMP177_Test_Box_20261217.glb` | `imported-box.png` |
| Render mô hình thật có texture | PASS với `dire-wolf`, không thay thế bằng Box | `wolf-loaded.png`, `offline-wolf-ready.png` |
| Xoay bằng kéo; phóng/thu, nút xoay và reset | PASS | `wolf-rotated.png`, `viewer-events.json` |
| Đổi tên rỗng | PASS, báo “Hãy nhập tên mô hình.”, giữ hộp thoại | `rename-empty.png` |
| Đổi tên hợp lệ | PASS, `CMP177_Demo` giữ qua cold restart | `renamed-library.png`, `offline-restart-library.png` |
| Hủy xóa | PASS, mô hình và tệp vẫn tồn tại để mở tiếp | `delete-confirm.png`, `delete-cancelled.png` |
| Xác nhận xóa | PASS, mục nhập và toàn bộ thư mục riêng của bản demo đã mất, mô hình sói giữ nguyên | `after-delete.png`, `phone-after-hashes.json` |
| GLB hỏng khi nhập | PASS, lỗi header rõ ràng, không thêm mục vào kho | `invalid-rejected.png` |
| Tệp của mục đã lưu bị mất | PASS, báo lỗi, không giả thành công; phục hồi tệp rồi “Thử mở lại” đạt | `missing-file.png`, `retry-ready.png` |
| Không có Internet, force-stop rồi mở lại | PASS, Android xác nhận không có default network | `offline-network.txt`, `native-regression.json` |
| Mở liên tiếp bản nhập → mẫu → sói khi ngoại tuyến | PASS, mỗi mô hình đạt ready | `offline-test-ready.png`, `offline-sample-ready.png`, `offline-wolf-ready.png` |
| Giao diện dọc/ngang | PASS qua quan sát ảnh màn hình TECNO, mô hình/điều khiển không tràn khung | `wolf-loaded.png`, `wolf-landscape.png` |
| Giữ dữ liệu người dùng | PASS, **52 tệp** ngoài runtime Flutter giữ nguyên SHA-256 | `phone-before-hashes.json`, `phone-after-hashes.json`, `integrity-comparison.json` |
| Khôi phục cài đặt sau thử | PASS, Wi-Fi/dữ liệu di động, chế độ máy bay, xoay và giữ sáng về ban đầu | `network-settings.json`, `installed-and-settings.json` |

Mô hình người dùng `dire-wolf.glb`: **31.674.760 byte**, SHA-256 `65dc8477d4640118fe0ed4c4af7a4c05238efeaf6bd7c647a48e6becf69890f5`, 1 mesh, 3 texture nhúng, không có extension nén cần decoder. Mô hình đã có trên điện thoại trước thử; chỉ mở đọc, không đổi tên/xóa. Bản Box dành cho thử nghiệm được nhập mới rồi xóa qua giao diện. Ba bản Downloads do đợt thử tạo đã được dọn; tệp gốc/mô hình cá nhân giữ nguyên.

Số liệu camera cuối xác nhận radius `4.6867361 → 3.7493889 → 4.6867361`, theta `0 → -0.392699 → 0` sau các nút phóng/thu/xoay/reset. Một lần bấm sớm bị chặn vì mô hình còn đang tải; đã chờ ready và chạy lại đủ bốn nút thành công. Đây là hoạt động đúng của trạng thái tải.

Đã sao lưu `phone-before.tar` **190.964.736 byte** trước cài. Các khác biệt hash sau cài chỉ là `flutter_assets/kernel_blob.bin` và timestamp runtime của Flutter; không phải dữ liệu người dùng. Không thấy FATAL EXCEPTION trong crash buffer của tiến trình app cuối đợt. Không gỡ app/clear data.

### APK và giới hạn xác nhận

APK: `build/app/outputs/flutter-apk/app-debug.apk`, **100.219.291 byte**, SHA-256 **`3aeca246732d41e901b23ed339435a428790e43b9d33e1878c394a1228263376`**. Bản này đã cài trên TECNO. Báo cáo máy đọc được: `docs/verification/offline-library-20261217.json`.

Chưa nghiệm thu bản release, thiết bị Android khác, hiệu năng dài hạn, mọi kiểu GLB/extension và cử chỉ chụm hai ngón bằng tự động hóa. Zoom đã kiểm thử bằng các nút; kéo một ngón đã thử trên máy. Trạng thái thư viện chưa có bản nhập kiểm thử bằng widget test vì máy thật có mô hình cá nhân cần giữ. Không kết luận đã hỗ trợ mọi tệp 100 MiB; độ phức tạp mesh/texture ảnh hưởng GPU và thời gian tải. APK debug phục vụ demo môn học, chưa phải bản phát hành cửa hàng.

Giữ giới hạn GLB tự chứa dưới 100 MiB, không Draco/Meshopt/KTX2, phụ thuộc WebView/WebGL. Build còn cảnh báo tương thích Kotlin của dependency lịch sử, không chặn build hiện tại; mã cầu nối Android của ứng dụng dùng Java. Không bổ sung hay chạy dịch vụ trả phí trong đợt này.
