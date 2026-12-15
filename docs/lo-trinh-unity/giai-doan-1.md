# Giai đoạn 1 — App Flutter Android theo lộ trình Unity

**Kiểm thử lại ngày 15/12/2026: PASS.** Analyze sạch, 55 Flutter tests đạt, APK ARM64 build/cài cập nhật đạt, hai cold starts trên TECNO hiển thị đúng trang chủ/hai nút và giữ nguyên SHA-256 của cả 8 ảnh. [Báo cáo lượt kiểm thử lại](kiem-thu-lai-giai-doan-1-20261215.md). Nội dung ngày 13/12 bên dưới là lịch sử triển khai ban đầu.

Ngày hoàn tất: **13/12/2026**, Asia/Saigon. Tiếp tục project có sẵn; không tạo app khác, không viết lại hoặc xóa các chức năng đã có của lộ trình trước.

## Đã làm

- Trang chủ có hai nút đúng yêu cầu mới: **Quét bằng camera** và **Tạo 3D từ ảnh**. Nút thứ hai đổi nhãn từ Chọn ảnh từ thư viện, vẫn đi vào luồng chọn nhiều ảnh/màn hình kiểm tra ảnh chung đã có.
- Giữ appId, nhãn ứng dụng, Android host Java và Gradle Groovy hiện tại. Không thêm dependency, Unity, AR hoặc thay pipeline/backend ở giai đoạn này.
- Cập nhật hai widget test đang có để tìm và bấm nhãn mới, bao gồm kiểm tra trên màn hình 320×480/chữ lớn. Không thêm test chỉ để kiểm tra một chuỗi nhãn.
- Build bản debug Android arm64 và cập nhật bằng `adb install -r` sau sao lưu documents. Đối chiếu settings, request, manifest và SHA-256 từng ảnh trước/sau; giữ nguyên đủ 8 ảnh camera của người dùng.

## Cấu trúc đã có và được tái sử dụng

| Khu vực | Vai trò |
| --- | --- |
| `lib/main.dart`, `lib/app.dart` | Điểm vào, MaterialApp, theme và lifecycle |
| `lib/screens/` | Trang chủ, camera, kiểm tra ảnh, cấu hình backend, tiến độ và lịch sử |
| `lib/models/` | Bộ ảnh, phiên API và metadata lịch sử |
| `lib/services/api/` | Multipart, health, status, lookup và tải model |
| `lib/services/storage/` | Lưu ảnh, cấu hình địa chỉ, phiên và lịch sử |
| `lib/screens/backend_settings_screen.dart` | Giao diện cấu hình máy chủ |
| `lib/models/scan_job.dart` | Kiểm tra địa chỉ backend và dữ liệu API |
| `test/` | Kiểm thử widget/controller/lưu trữ/transport có sẵn |

Không di chuyển hàng loạt file hoặc đổi cấu trúc chỉ để đặt thêm thư mục `config`; cấu hình hiện đã nằm trong màn hình/store/model với trách nhiệm rõ ràng.

## File sửa/tạo

- Sửa `lib/screens/home_screen.dart`: nhãn nút **Tạo 3D từ ảnh**.
- Sửa `test/widget_test.dart`: cập nhật các thao tác tìm/bấm nhãn mới.
- Cập nhật README và tạo báo cáo này, `docs/verification/giai-doan-1-unity.json`.
- Bằng chứng cài đặt/ảnh chụp màn hình lưu trong `local_data/` và `build/`, không đưa vào Git. Script cài dùng trong lượt này ở `build/update_user_app.py`, chỉ là helper kiểm tra cục bộ.

## Kiểm chứng thực tế

- `flutter analyze`: **No issues found**, 84,8 giây.
- `flutter test`: **37/37 đạt**, khoảng 7 giây. Fixture ảnh hỏng có chủ đích in warning JPEG, không làm suite thất bại.
- `flutter build apk --debug --target-platform android-arm64 --dart-define=BACKEND_URL=http://127.0.0.1:8001`: build đạt, **42,9 giây**. Có cảnh báo Kotlin 2.4.10 từ toolchain/dependency Flutter đã ghi ở khảo sát; không phải lỗi build hay mã Kotlin mới trong app.
- Đã cài cập nhật và mở app thật trên **TECNO CM5, Android 16/API 36**; quan sát được trang chủ và hai nút mới. Không dựa riêng vào sự tồn tại của APK để kết luận app chạy.
- Backup documents trước cài: `local_data/device_backups/20261212T170056363522Z/app_flutter.tar`, **177.383.424 bytes**. Timestamp tên file dùng UTC; thời điểm này đã là 13/12 theo Asia/Saigon.
- Các thao tác Giai đoạn 1 không gửi ảnh, không tạo phiên server mới, không chụp thêm/xóa ảnh hoặc mở model cũ như kết quả của bộ ảnh người dùng.

## Cách tự kiểm tra

Trên điện thoại mở **Quét vật thể 3D**, hoặc từ trang tiến độ bấm Back để về trang chủ. Hai nút phải là **Quét bằng camera** và **Tạo 3D từ ảnh**. Bộ ảnh đang chuẩn bị vẫn báo 8 ảnh; phiên failed cũ vẫn được giữ.

Trong VS Code/PowerShell từ root project:

```powershell
flutter analyze
flutter test
flutter devices
flutter run -d 138412552J008284 --dart-define=BACKEND_URL=http://127.0.0.1:8001
```

Điện thoại cần mở khóa và bật USB debugging. Địa chỉ backend lưu trong app được ưu tiên hơn dart-define; chỉ mở trang chủ không cần backend chạy. Nếu cần dùng backend qua USB:

```powershell
& 'C:\Android\Sdk\platform-tools\adb.exe' -s 138412552J008284 reverse tcp:8001 tcp:8001
```

Cách cài APK đã build mà giữ dữ liệu:

```powershell
$env:ANDROID_HOME='C:\Android\Sdk'
& .\.venv3d\Scripts\python.exe tools\testing\run_device_check.py --device 138412552J008284 --backup-only
& 'C:\Android\Sdk\platform-tools\adb.exe' -s 138412552J008284 install -r build\app\outputs\flutter-apk\app-debug.apk
& 'C:\Android\Sdk\platform-tools\adb.exe' -s 138412552J008284 shell am start -n com.example.object_3d_scanner/.MainActivity
```

Không uninstall/clear storage khi cập nhật. Các APK kiểm tra hiện dùng chữ ký debug hiện có.

## Giới hạn và điểm dừng

Tiêu chí Giai đoạn 1 mới là app Flutter mở trên Android và trang chủ hai luồng đã đạt. Chưa kiểm thử lại toàn bộ camera/thư viện theo Giai đoạn 4 mới, chưa dựng thành công GLB từ bộ 8 ảnh, chưa tạo/tích hợp Unity. Viewer đang có vẫn là bản WebView cũ.

Không bắt đầu Giai đoạn 2 mới trong lượt này. Khi người dùng nhắn **tiếp tục**, thực hiện chứng minh dựng GLB từ một bộ ảnh vật mẫu phù hợp, độc lập với Flutter/FastAPI/Unity, theo yêu cầu đã sửa.
