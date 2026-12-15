# Giai đoạn 7 — Xem mô hình và lịch sử

Thực hiện 11–12/12/2026, Asia/Saigon. Hoàn tất trong phạm vi Giai đoạn 7; chưa bắt đầu Giai đoạn 8. Backend tiếp tục là Python/FastAPI và worker COLMAP/OpenMVS CPU.

## Hành vi đã triển khai

- Mở GLB đã tải từ trang tiến độ hoặc chi tiết lịch sử. Trước khi mở, app kiểm tra lại kích thước, SHA-256 và cấu trúc GLB theo metadata của phiên; file thiếu/hỏng hiển thị lỗi và hướng dẫn tải lại.
- Xoay bằng kéo một ngón, các nút xoay trái/phải, phóng to/thu nhỏ, đặt lại góc nhìn. Viewer cấu hình cử chỉ chụm/tách hai ngón; lượt kiểm tra tự động trên máy thật xác minh kéo một ngón và các nút, chưa mô phỏng pinch hai ngón.
- Tên vật thể và ngày tạo ở màn hình xem; ngày giờ hiển thị theo múi giờ của điện thoại. Có nút lật đứng, lưu lựa chọn riêng từng phiên. Lật chỉ đổi cách hiển thị, không sửa bytes GLB hay tự sửa trục hình học của pipeline.
- Lịch sử lưu theo request UUID: chưa xác nhận gửi, đang chờ, đang dựng, thành công, thất bại, đã bỏ theo dõi. Cập nhật cùng request không tạo bản ghi trùng. Đóng phiên hiện tại vẫn giữ lịch sử và model đã tải.
- Chi tiết hiển thị tên, ngày tạo/hoàn tất, số ảnh, mã phiên, lỗi hoặc metadata model. Chỉ phiên completed có thể tải/mở model. Completed trên máy chủ chưa có file cục bộ vẫn cần tải trước khi xem.
- Bản hiện tại từ Giai đoạn 6 được chuyển vào lịch sử khi mở app. Ngày cũ thiếu timestamp máy chủ được ghi rõ ước tính; tải lại từ backend cập nhật ngày thực nếu API có cung cấp. Không tự nhập mọi phiên cũ chỉ có trên server.
- Bộ Sceaux công khai có nhãn dữ liệu kiểm tra ở lịch sử/chi tiết/viewer. Đây là GLB thực sự dựng từ 11 ảnh ở Giai đoạn 6, không phải mesh tải sẵn. Không dùng model thay thế cho phiên thất bại.

## Viewer và lưu trữ

`ModelViewerScreen` dùng WebView để chạy renderer JS có sẵn trong asset của model_viewer_plus 1.10.0. `webview_flutter` 4.14.1 chuyển từ dependency gián tiếp sang trực tiếp; không thêm phiên bản package mới vào dependency đã resolve. Đã kiểm tra [tài liệu WebView](https://pub.dev/packages/webview_flutter) và API [model-viewer](https://modelviewer.dev/docs/). TECNO Android 16 đáp ứng yêu cầu SDK 24+ của WebView package; các máy Android khác chưa kiểm chứng.

Một HTTP server riêng bind `127.0.0.1` với cổng do hệ điều hành cấp, chỉ phục vụ ba route cố định: `/`, `/model-viewer.min.js`, `/model.glb`; GET/HEAD, route khác 404 và method khác 405. Server đóng khi rời viewer; không phục vụ thư mục hay đường dẫn do người dùng nhập. WebView chỉ điều hướng trong origin này. Renderer và GLB đều cục bộ, không cần CDN hoặc backend để mở bản đã tải. Loading có timeout 45 giây, thông báo lỗi và thử lại; có chặn callback sau khi màn hình đóng.

Android bản chính chỉ cho HTTP loopback phục vụ viewer, còn backend release vẫn yêu cầu HTTPS. Resource debug cho phép HTTP LAN để phát triển. Chưa build/kiểm tra release trong giai đoạn này.

Dữ liệu nằm trong thư mục documents riêng của app:

```text
app_flutter/scan_transfer/
  current.json
  settings.json
  model_<scanId>.glb
  history/entry_<requestId>.json
```

Lịch sử ghi từng file qua `.tmp`/`.bak`, kiểm tra ID và tên file trước khi dùng. Khi record hỏng, app thử bản dự phòng; không đọc được thì báo số bản ghi gặp lỗi và giữ file. Cache được kiểm tra lại trước khi mở. Tải lại từ lịch sử dùng file tạm riêng; file mới không hợp lệ không thay bản cache tốt. Lịch sử cục bộ chưa có tài khoản, đồng bộ nhiều máy, phân trang hoặc chức năng xóa lịch sử/cache.

## Cách dùng và chạy

1. Mở **Quét vật thể 3D** → biểu tượng đồng hồ **Lịch sử phiên quét** ở góc phải.
2. Chọn **Sceaux Castle - anh cong khai kiem tra** → **Mở mô hình 3D**. Kéo để xoay hoặc bấm các nút thu/phóng; dùng đặt lại để về góc ban đầu.
3. Nếu mô hình ngược, bấm **Lật đứng mô hình**. Lựa chọn được nhớ cho lần mở sau.
4. Phiên **Kiem tra that bai - anh phang** có biểu tượng lỗi và lý do, không có model để mở. Đó là phiên thử bằng ảnh phẳng do người phát triển tạo, không phải ảnh vật thể của người dùng.
5. File mất/hỏng: quay lại chi tiết → **Tải lại mô hình nếu file mất hoặc hỏng**. Cần API đúng địa chỉ đã lưu cho phiên đó. Xem [Giai đoạn 6](giai-doan-6.md) để cấu hình USB/LAN.

Kiểm tra mã nguồn từ thư mục gốc trong PowerShell:

```powershell
flutter analyze
flutter test
flutter build apk --debug --target-platform android-arm64 --dart-define=BACKEND_URL=http://127.0.0.1:8001
```

Để có backend khi gửi ảnh/tải lại, chạy API và một worker trong hai terminal:

```powershell
& .\.venv3d\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8001 --workers 1
& .\.venv3d\Scripts\python.exe -m backend.worker
```

Hai lệnh Python trên chạy trong hai terminal riêng. Với điện thoại qua USB:

```powershell
adb -s 138412552J008284 reverse tcp:8001 tcp:8001
flutter run -d 138412552J008284 --dart-define=BACKEND_URL=http://127.0.0.1:8001
```

Địa chỉ đã lưu trong app được ưu tiên hơn dart-define. Bản đang cài dùng `http://127.0.0.1:8001`. Ở cuối lượt kiểm tra 12/12, API/worker chưa được bật lại; GLB cục bộ vẫn xem được. Nếu chỉ xem kết quả đã tải thì không cần chạy Python.

Trước khi cài cập nhật lên thiết bị có dữ liệu, sao lưu documents:

```powershell
$env:ANDROID_HOME='C:\Android\Sdk'
& .\.venv3d\Scripts\python.exe tools\testing\run_device_check.py --device 138412552J008284 --backup-only
adb -s 138412552J008284 install -r build\app\outputs\flutter-apk\app-debug.apk
```

Không gỡ app hoặc xóa storage để cập nhật. Sự cố mất 8 ảnh camera ở Giai đoạn 6 vẫn chưa khôi phục; các backup Giai đoạn 7 không khôi phục được ảnh đã mất đó. Các lượt cập nhật Giai đoạn 7 dùng `install -r` sau backup, đã so sánh metadata trước/sau.

## Kiểm chứng thực tế

- `flutter analyze`: No issues found, lượt 12/12 mất 58,2 giây. `flutter test`: **34/34 đạt**, khoảng 9 giây. Cảnh báo JPEG xuất hiện từ fixture ảnh hỏng có chủ đích; suite vẫn đạt.
- 8 test mới kiểm tra history upsert/backup, record hỏng và đường dẫn cache, giữ kết quả sau đóng phiên, migration cũ, tải lại không đổi phiên hiện tại/không thay cache tốt bằng file hỏng, giới hạn route server và đóng socket, chữ lớn/màn hình nhỏ, viewer báo file thiếu.
- APK debug arm64 `lib/main.dart` đã build và cài trên TECNO CM5 Android 16. File **123.637.099 bytes**, SHA-256 `9024aee3cc81950c1767c174d8c305f13ff515c652122755b6ce9214a56cfaab`.
- Mô hình thật scan `7d15e6e7-3f3a-48d2-8bec-c781be3955f6`: **6.256.348 bytes**, **99.932 tam giác**, SHA-256 `4dcf10ff1b90b7b0d24520b399f202d88554988181cd33683c4463ad19ba47bc`. Texture và mặt dựng quan sát được trên điện thoại. Đây là mô hình mặt tiền từ bộ Sceaux, không phải chứng minh mesh vật thể kín 360°.
- Tải lại qua chi tiết lịch sử đã đạt ngày 11/12. Ngày 12/12 API cổng 8001 không có listener, health không kết nối được; mở GLB từ lịch sử vẫn phát sự kiện ready và hiện hình. Lựa chọn lật đứng từ lần trước được giữ.
- Telemetry camera thật: radius `26.0738073051 → 20.8590458441` sau phóng to, trở lại `26.0738073051` sau thu nhỏ; nút xoay thay theta `0 → 0.392699`, kéo một ngón thay theta tới khoảng `-1.976575`; đặt lại trả theta về 0. Lật chiều gốc rồi lật đứng lại đều hiện đúng giữa khung.
- Phiên thất bại thật scan `69ec1d24-df5c-4ab6-9079-fa54749c2a33`: 8 PNG 640×480 màu phẳng khác nhau do người phát triển tạo, upload qua app bình thường. COLMAP không có cặp ảnh ghép được, sparse thất bại; pipeline ghi 4,594 giây. Lịch sử giữ lỗi sau mở lại app và phân biệt với Sceaux completed. Không tạo model giả.
- Sao lưu documents đầu lượt 12/12: `local_data/device_backups/20261212T151609766413Z/app_flutter.tar`, 125.691.904 bytes. Trước khi dọn draft thử, đối chiếu đủ 8 SHA-256 với manifest fixture; không có ảnh khác trong draft.
- Sau kiểm tra: đã đóng phiên thử hiện tại, xóa riêng 8 bản sao fixture qua giao diện; draft còn 0 ảnh, lịch sử vẫn có hai phiên và SHA-256 GLB không đổi. Album ảnh thử công khai có tên `Object3DScanner_Negative_20261211` được giữ. Đã khôi phục giá trị giữ màn hình sáng ban đầu về 0. Sao lưu cuối được xác minh tại `local_data/device_backups/20261212T152658623052Z/app_flutter.tar`, 125.667.328 bytes.

Số liệu và đường dẫn bằng chứng cục bộ: [verification/giai-doan-7.json](verification/giai-doan-7.json). Ảnh chụp màn hình, log, ảnh thử, model và backup ở `build/`/`local_data/`, được loại khỏi Git.

## File chính tạo/sửa

Tạo `lib/models/scan_history.dart`, `lib/services/storage/scan_history_store.dart`, `lib/services/local_model_server.dart`, `lib/screens/model_viewer_screen.dart`, `lib/screens/scan_history_screen.dart`, `test/scan_history_test.dart` và hai resource Android `src/main/res/xml/network_security_config.xml`, `src/debug/res/xml/network_security_config.xml`.

Sửa model scan/timestamps, transfer store/controller, màn hình home/tiến độ, manifest Android, pubspec/lock và README. Backend không đổi trong Giai đoạn 7; kết quả 25 backend tests ở Giai đoạn 6 không phải lượt chạy lại trong giai đoạn này.

## Giới hạn còn lại

Chưa kiểm tra pinch bằng hai ngón trên thiết bị, release APK, tải mô hình rất lớn, nhiều trăm phiên hoặc các hãng Android khác. Cần Android System WebView có WebGL hoạt động; có lỗi thì thử cập nhật WebView và mở lại. Không tự chỉnh hình học, tách nền hay bảo đảm chất lượng với ảnh vật thể khó. Kiểm thử toàn bộ hai nhánh đầu vào và hoàn thiện sản phẩm thuộc Giai đoạn 8, chờ người dùng yêu cầu tiếp tục.
