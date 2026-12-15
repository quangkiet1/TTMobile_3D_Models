# Giai đoạn 3–4 — Chọn nhiều ảnh và camera chụp thủ công

Ngày thực hiện: 11/12/2026, Asia/Saigon. Người dùng yêu cầu thực hiện cả hai giai đoạn trong cùng lượt; đã làm luồng thư viện và kiểm tra dữ liệu trước, sau đó nối camera vào cùng bộ ảnh.

## Giai đoạn 3 — Chọn ảnh từ thư viện

- `image_picker 1.2.4` mở chọn nhiều ảnh, không giảm kích thước hoặc chất lượng ảnh gốc. Android 13+ dùng Photo Picker hệ thống; có xử lý hủy chọn và lỗi quyền/lỗi mở thư viện.
- Ảnh được kiểm tra theo chữ ký JPG/PNG, kích thước tệp, kích thước ảnh và giải mã một bản xem nhỏ. Từ chối tệp rỗng, hỏng, định dạng chưa hỗ trợ, cạnh ngắn dưới 320 px, trên 120 megapixel hoặc trên 50 MiB. HEIC cần chuyển sang JPG trước.
- SHA-256 phát hiện ảnh trùng file hoàn toàn, kể cả đổi tên tệp; chưa nhận biết ảnh gần trùng hoặc cùng nội dung được mã hóa lại.
- Bản sao ảnh giữ nguyên bytes gốc trong vùng dữ liệu ứng dụng, không phụ thuộc cache của picker. Chỉ các bản sao do app sở hữu mới bị xóa khi người dùng xác nhận xóa; không xóa ảnh gốc trong thư viện.
- Màn hình kiểm tra có số lượng, ảnh thu nhỏ, phóng to, thêm ảnh, xóa từng ảnh/xóa tất cả, trạng thái rỗng/loading/error và nút xác nhận khi có ít nhất 8 ảnh khác nhau. Tối đa 150 ảnh, phù hợp giới hạn pipeline thử của Giai đoạn 2.
- Lưu manifest sau mỗi ảnh hợp lệ; có tệp dự phòng cho việc ghi bị gián đoạn. Mở lại app sẽ khôi phục bộ ảnh; bản sao tệp không còn tồn tại được bỏ khỏi danh sách và có thông báo.
- Gọi `retrieveLostData()` khi app khởi động trên Android, nhằm nhận lại kết quả picker nếu Android đã hủy MainActivity trong lúc chọn ảnh.

## Giai đoạn 4 — Chụp nhiều góc bằng camera

- Dùng `camera 0.12.2`, ưu tiên camera sau, ảnh tĩnh `ResolutionPreset.max`, `enableAudio: false`. Không ghi âm, quay video hay tự chọn khung hình. Độ phân giải thực tế tùy thiết bị; TECNO CM5 đã chụp được 3048 × 4064 px với cấu hình cuối.
- Có live preview, nút chụp thủ công liên tiếp, đếm tổng ảnh, ảnh thu nhỏ, xem/xóa ảnh và **Chụp lại ảnh cuối**. Nút chụp lại thay ảnh camera cuối trong bộ ảnh; chỉ xóa bản sao cũ sau khi ảnh mới đã kiểm tra và lưu thành công. Chụp lại thất bại giữ nguyên ảnh trước đó.
- Hiển thị hướng dẫn giữ vật thể đứng yên, chụp các góc chồng lấp qua 2–3 vòng ở độ cao khác nhau. Đây là **chụp thủ công**, chưa phải quét tự động.
- `CameraSession` tuần tự hóa enumerate/initialize, takePicture và dispose. App xuống nền/inactive sẽ đóng camera; resumed sẽ mở lại khi phù hợp. Rời màn hình trong lúc enumerate hoặc initialize không được giữ lại controller muộn.
- Chặn nhấn chụp hai lần khi ảnh trước chưa xử lý xong; rời màn hình bằng nút kiểm tra sẽ chờ camera dừng trước khi chuyển trang. Ảnh đã lưu không mất khi đóng/mở camera.
- Xử lý CameraAccessDenied/Restricted với hướng dẫn Cài đặt. Sau khi bị từ chối, resumed không tự xin quyền liên tục; cần người dùng bấm **Thử mở lại camera**. Cấu hình manifest loại quyền microphone và ghi bộ nhớ ngoài không dùng.
- Cả hai nguồn đều tạo `ScanPhoto` trong một `PhotoBatch`, lưu qua cùng `PhotoDraftStore` và mở **cùng `PhotoReviewScreen`**. Không có pipeline riêng hoặc kết quả mẫu cho nhánh camera.

## Dữ liệu và lưu trữ

`PhotoBatch` là snapshot danh sách bất biến: `id`, `createdAt`, `photos`. Mỗi `ScanPhoto` có `id`, đường dẫn bản sao khi đang chạy, `originalName`, `source` (`camera`/`gallery`), SHA-256, width/height, số byte và addedAt. Manifest lưu tên tệp tương đối có kiểm tra, không hardcode đường dẫn cá nhân hoặc IP trong source.

App hiện giữ **một bộ ảnh đang chuẩn bị**, chưa phải lịch sử phiên quét của Giai đoạn 7. Ảnh chụp bằng app chưa tự xuất ra thư viện hệ thống; xóa dữ liệu hoặc gỡ app có thể xóa các ảnh này. Ảnh được giữ nguyên, còn ảnh hiển thị dùng bản giải mã nhỏ giữ tỷ lệ để hạn chế bộ nhớ.

**Xác nhận bộ ảnh** trả `PhotoBatch` đã chuẩn bị về trang chủ. Chưa gọi backend, chưa upload hoặc dựng 3D trong app. Bộ ảnh đủ 8 ảnh không có nghĩa là đủ chất lượng; xem [hướng dẫn chụp](chup-anh-3d.md).

## Tệp tạo/sửa

| Tệp | Vai trò |
| --- | --- |
| `lib/models/photo_batch.dart` | Model chung, giới hạn và lỗi nhập ảnh |
| `lib/services/storage/photo_draft_store.dart` | Kiểm tra/đọc/copy ảnh, manifest dự phòng, thay/xóa bản sao |
| `lib/services/gallery_service.dart` | Chọn nhiều ảnh và phục hồi picker |
| `lib/services/photo_session_controller.dart` | Bộ ảnh hiện tại, tiến độ và điều phối hai nguồn ảnh |
| `lib/services/camera_session.dart` | Camera, quyền và tuần tự hóa lifecycle/capture/dispose |
| `lib/screens/photo_review_screen.dart` | Kiểm tra ảnh chung |
| `lib/screens/camera_capture_screen.dart` | Live camera, chụp, chụp lại và ảnh thu nhỏ |
| `lib/widgets/photo_widgets.dart` | Preview/thumbnail, thông báo lỗi và xác nhận xóa |
| `lib/screens/home_screen.dart`, `lib/app.dart` | Điều hướng thật, controller dùng chung, giao diện tiếng Việt |
| `android/app/src/main/AndroidManifest.xml` | CAMERA, camera hardware không bắt buộc; bỏ RECORD_AUDIO/WRITE_EXTERNAL_STORAGE |
| `pubspec.yaml`, `pubspec.lock` | Khai báo trực tiếp crypto 3.0.8 đã có trong dependency tree |
| `test/photo_draft_store_test.dart` | Lưu/khôi phục, file lỗi/trùng, thay ảnh, không xóa bản gốc |
| `test/camera_session_test.dart` | Race khởi tạo/đóng, pause/resume, capture đang chạy, từ chối quyền, lỗi capture |
| `test/camera_screen_test.dart`, `test/widget_test.dart` | Giao diện lỗi quyền, hủy picker, màn hình nhỏ/chữ lớn |
| `README.md`, tài liệu này | Cách chạy, phạm vi và bằng chứng kiểm thử |

## Kiểm tra tự động và build

- `flutter analyze`: **No issues found**.
- `flutter test`: **15 tests passed**. File ảnh PNG trong kiểm thử lưu trữ được tạo riêng cho kiểm thử, không dùng làm ảnh dựng mô hình. Kiểm thử camera dùng controller giả để kiểm tra logic đồng thời, **không thay thế kiểm thử camera thật**.
- `flutter build apk --debug --target-platform android-arm64`: thành công trong 42,6 giây. APK cuối đã cài cập nhật bằng ADB và mở trên TECNO CM5; dữ liệu ảnh vẫn còn.
- Các lỗi phát hiện trong lúc làm đã sửa: bài kiểm tra cần cuộn đến nội dung ngoài màn hình; không mở thêm màn hình kiểm tra lồng nhau khi chụp bổ sung; không yêu cầu quyền camera muộn sau khi đã rời màn hình hoặc tự xin lại ngay sau khi bị từ chối; thumbnail/preview cần giữ tỷ lệ ảnh.

## Kết quả trên điện thoại thật

Thiết bị: **TECNO CM5, Android 16/API 36, arm64**. Người dùng mở khóa, chuẩn bị camera và tự cấp quyền Camera. Kiểm tra bằng thao tác ADB trong app và Photo Picker hệ thống, đối chiếu ảnh chụp màn hình với manifest thực tế; không dùng controller giả cho các kết quả dưới đây.

| Kiểm tra | Kết quả quan sát |
| --- | --- |
| Camera thật | Live preview, 4 ảnh người dùng chụp có thumbnail và số đếm; xem được trong màn hình kiểm tra chung |
| Tăng độ phân giải | Cấu hình `high` chỉ cho 720 × 1280 trên máy này; đổi sang `max`, ảnh thử mới đạt 3048 × 4064 px, khoảng 2,1 MiB |
| Chụp lại | Chụp thêm ảnh thử thứ 5 rồi chụp lại: vẫn 5 ảnh, ID ảnh cuối đổi, 4 ảnh trước giữ nguyên; ảnh thử tối này đã xóa sau kiểm tra |
| Lifecycle | Về Home Android rồi mở lại: camera và nút chụp sẵn sàng; chuyển sang màn hình kiểm tra giữ nguyên ảnh |
| Chọn nhiều ảnh | Chọn đúng 8 ảnh JPG công khai trong album thử; nhập đủ 8, mỗi ảnh 2832 × 2128; tổng cùng 4 ảnh camera là 12 |
| Giữ ảnh gốc | SHA-256 của 8 ảnh đã nhập khớp 8 file công khai trên PC; sau xóa bản sao trong app, 8 file gốc trên điện thoại vẫn khớp SHA-256 |
| Ảnh trùng/hủy picker | Chọn lại 1 ảnh công khai đã có: báo trùng hoàn toàn, thêm 0; hủy picker giữ nguyên cả 12 ảnh |
| Preview/xác nhận | Mở ảnh công khai toàn màn hình đúng tỷ lệ và thông tin kích thước; xác nhận bộ 12 ảnh trở về trang chủ có số đếm đúng |
| Xóa/khôi phục | Xóa riêng 8 bản sao công khai trong app, giữ nguyên 4 ảnh camera; cài APK cuối bằng `adb install -r`, mở lại app vẫn có đủ 4 ảnh, hash file thực tế khớp manifest |
| Log Flutter | Không có dòng `flutter:E` của tiến trình thử tại thời điểm kiểm tra |

Bộ 12 ảnh trộn hai đối tượng chỉ dùng kiểm tra luồng dữ liệu, **không phải bộ ảnh để dựng 3D**. Sau kiểm tra, app còn đúng 4 ảnh camera ban đầu. Các ảnh này được chụp trước khi tăng độ phân giải nên vẫn là 720 × 1280; ảnh chụp mới dùng cấu hình `max`. Album **Object3DScanner_Test_20261211** gồm 8 ảnh Sceaux Castle công khai vẫn nằm trong Pictures để người dùng thử lại; xem nguồn bộ ảnh trong [báo cáo Giai đoạn 2](giai-doan-2.md).

APK cuối: `build/app/outputs/flutter-apk/app-debug.apk`, **123.108.909 bytes**, SHA-256 `B7B3BDF4DFB96EDC15233B700F3BD48EE53B1A843BA415A53C59AAAC61CA9BAB`. Đây là APK debug chỉ cho ARM64, phù hợp TECNO đang dùng. Để build cho các ABI mặc định, chạy `flutter build apk --debug`.

Bằng chứng số liệu: [verification/giai-doan-3-4.json](verification/giai-doan-3-4.json). Ảnh chụp màn hình và snapshot manifest chỉ lưu cục bộ tại `build/stage3_4/`, đã bị loại khỏi Git; không đưa ảnh điện thoại vào mã nguồn.

Chưa kiểm tra thực địa: từ chối quyền rồi cấp lại trong Cài đặt, hệ điều hành hủy Activity trong lúc picker mở, hết dung lượng và bộ 150 ảnh. Logic quyền/race/lost-data đã có kiểm thử tự động, nhưng cần phân biệt với những tình huống đã thao tác thật ở bảng trên. Chưa có đánh giá tự động độ mờ, thiếu góc hoặc cùng vật thể; ảnh tối vẫn có thể được nhập nếu tệp hợp lệ.

## Chạy trong VS Code trên Windows

Mở project → **Terminal → New Terminal → PowerShell**:

```powershell
flutter pub get
flutter analyze
flutter test
flutter devices
```

Mở khóa điện thoại, nối USB có truyền dữ liệu, bật USB debugging và xác nhận hộp thoại tin cậy nếu có. Lấy ID từ `flutter devices`; với TECNO đã dùng trong đồ án:

```powershell
flutter run -d 138412552J008284
```

Nếu muốn cài APK debug đã build khi máy đang kết nối:

```powershell
flutter install --debug -d 138412552J008284
```

APK nằm ở `build\app\outputs\flutter-apk\app-debug.apk`. Đây là bản debug để phát triển, chưa phải APK release của Giai đoạn 8.

## Các thao tác kiểm tra trên điện thoại

1. **Thư viện:** chọn 8–12 JPG/PNG cùng vật thể → xem số lượng, bấm phóng to → xóa một ảnh → chọn lại ảnh đã có để kiểm tra thông báo trùng. Hủy picker phải trở lại app, không làm mất bộ ảnh đang lưu.
2. **Ảnh lỗi:** thử một tệp JPEG rỗng/hỏng hoặc ảnh quá nhỏ nếu bạn có dữ liệu thử riêng. Ảnh hợp lệ vẫn được giữ, ảnh bị từ chối có lý do; không dùng ảnh cá nhân làm fixture đưa vào Git.
3. **Khôi phục:** đóng và mở lại app; số ảnh đã lưu phải còn. Khôi phục `retrieveLostData` khi hệ điều hành thực sự hủy Activity vẫn cần thử trên thiết bị.
4. **Camera:** hướng camera sau vào vật thể thử; cấp quyền Camera khi máy hỏi → chụp vài ảnh → kiểm tra đếm/thumbnail → bấm chụp lại ảnh cuối, số lượng phải giữ nguyên nếu lưu thành công.
5. **Lifecycle:** khi camera mở, về Home điện thoại rồi quay lại app; vào màn hình kiểm tra rồi mở camera lại. Không được mất các ảnh đã lưu hoặc giữ camera sau khi rời màn hình.
6. **Quyền:** nếu muốn thử từ chối quyền, thao tác trực tiếp trên điện thoại; app phải hiển thị hướng dẫn, vẫn cho quay về để dùng thư viện. Sau khi cấp lại trong Cài đặt, quay lại và bấm thử mở camera.
7. **Xác nhận:** đủ ít nhất 8 ảnh khác nhau → xác nhận → trang chủ hiển thị số ảnh đang chuẩn bị. Không có mô hình 3D giả được hiển thị. Trước khi chuyển sang vật thể khác, dùng **Xóa tất cả** và xác nhận xóa bản sao trong app.

## Tài liệu đã đối chiếu

- [image_picker 1.2.4 — Android Photo Picker, retrieveLostData và cache](https://pub.dev/packages/image_picker)
- [camera 0.12.2 — lifecycle, quyền và capture](https://pub.dev/packages/camera)
- [path_provider 2.1.6 — thư mục dữ liệu ứng dụng](https://pub.dev/packages/path_provider)
- [crypto 3.0.8 — SHA-256](https://pub.dev/packages/crypto)
- [ImageDescriptor — kiểm tra kích thước trước khi giải mã](https://api.flutter.dev/flutter/dart-ui/ImageDescriptor-class.html)
- [ResizeImagePolicy.fit — giữ tỷ lệ khi giải mã nhỏ](https://api.flutter.dev/flutter/painting/ResizeImagePolicy.html)

## Điểm dừng

Chỉ thực hiện Giai đoạn 3 và 4 trong lượt này theo yêu cầu. Backend/hàng đợi dựng 3D, kết nối upload và viewer trong Flutter vẫn thuộc các giai đoạn tiếp theo. Không tự chuyển sang Giai đoạn 5.
