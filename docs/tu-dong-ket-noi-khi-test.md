# Tự bật backend và nối Android khi test

Cập nhật 14/12/2026. Đã triển khai công cụ chạy thử cho Windows/ADB, cấu hình F5 và app tự kiểm tra kết nối. Máy tính vẫn xử lý dựng 3D; công cụ này tự chuẩn bị API/worker và đường kết nối.

## Cách dùng hằng ngày

1. Cắm TECNO bằng USB; điện thoại đã cho phép USB debugging trên máy tính này.
2. Trong VS Code, chọn thiết bị Android ở thanh trạng thái. Chọn cấu hình **Android + backend tu dong** rồi nhấn **F5**.
3. Task **dev: backend + USB (tu dong)** tự kiểm tra/bật API và worker, đợi thiết bị ADB, thiết lập `adb reverse` rồi mới báo `DEV_READY` cho phiên debug tiếp tục. Khi rút/cắm lại cáp, watcher khôi phục mapping.

Nếu chỉ muốn mở app đã cài, tại root project chạy một lệnh và giữ terminal theo dõi:

```powershell
.\start-dev.ps1
```

App lưu địa chỉ đã cấu hình. Khi chưa có địa chỉ, bản **debug** dùng `http://127.0.0.1:8001` cho ADB; không cần nhập IP máy tính. Địa chỉ Wi-Fi đã lưu được giữ nguyên. Nếu trước đó đã chọn Wi-Fi, muốn thử qua USB thì đổi địa chỉ trong app sang loopback trên một lần. Chỉ bản debug có mặc định HTTP này; bản release giữ yêu cầu HTTPS.

Trang chủ tự hiện **Đã kết nối máy chủ · Sẵn sàng dựng 3D**. App kiểm tra khi mở/trở lại và khoảng 5 giây một lần khi ở foreground. Khi không tới máy tính, app hiện trạng thái chờ và tự kiểm tra lại; chụp/chọn ảnh offline vẫn dùng được. Khi kết nối hồi phục, lỗi mạng trước lúc upload được xóa; phiên đã có scanId có thể tiếp tục đọc trạng thái. Không tự tạo phiên/upload hoặc dựng lại phiên lỗi chỉ vì kết nối trở lại. Phiên đang chạy giữ nguyên máy chủ đã nhận dữ liệu.

Backend cần máy tính đang bật. Để tự nối sau khi rút/cắm USB, giữ task/terminal watcher chạy. Nhấn F5 sẽ khởi động task này; bản sửa không cài Windows Service, không tự chạy cùng Windows hoặc tự bật máy tính.

## Lệnh bổ sung

```powershell
# Chuẩn bị một lần, trả về ngay; API/worker vẫn chạy, không theo dõi lần cắm lại sau đó.
.\start-dev.ps1 -Once

# Chỉ một thiết bị cụ thể nếu có nhiều thiết bị.
.\start-dev.ps1 -Device <serial>

# Sau khi đã Ctrl+C/dừng watcher và hàng đợi trống: dừng các dịch vụ do công cụ ghi nhận.
.\start-dev.ps1 -StopServices
```

Có thể gọi Python trực tiếp nếu môi trường không cho chạy tệp PowerShell:

```powershell
& .\.venv3d\Scripts\python.exe tools\dev\connect.py
```

Nếu chọn cổng khác bằng `-Port`, cấu hình địa chỉ app và `BACKEND_URL` cùng cổng đó. Mặc định task F5 và app debug đều dùng 8001. Chỉ các thiết bị ADB ở trạng thái `device` mới được nối; `unauthorized` sẽ đợi người dùng xác nhận USB debugging, không tự cấp quyền.

## Hoạt động và giới hạn

- `tools/dev/connect.py` dò ADB từ PATH, Android SDK env hoặc `android/local.properties`; không hardcode serial, IP LAN hoặc đường dẫn tài khoản Windows.
- Kiểm tra `/health`, tên service và hash định danh thư mục dữ liệu hiện tại trước khi dùng lại API. Chỉ nghe `127.0.0.1`; không mở firewall/LAN. Nếu cổng bị chương trình khác giữ, báo log thay vì giết hoặc chiếm dịch vụ đó.
- API/worker khởi động không mở cửa sổ phụ, lưu log trong `local_data/dev/api-8001.log`, `worker-8001.log`. Ghi PID và thời điểm tạo để tránh nhầm PID được tái sử dụng. Không khởi động trùng khi dịch vụ đã hoạt động.
- Watcher kiểm tra khoảng 2 giây, chỉ sửa mapping của cổng đã cấu hình. Không gọi `adb kill-server`, không xóa ảnh, không cài/gỡ app hoặc gửi yêu cầu dựng mô hình.
- Ctrl+C dừng watcher; API/worker được giữ để không cắt tác vụ đang chạy. `-StopServices` chỉ dừng PID đã ghi nhận, từ chối nếu hàng đợi đang có tác vụ. Nếu watcher còn chạy, dừng watcher trước khi dùng lệnh dừng dịch vụ.
- F5 dùng background task với `DEV_READY`; `--dart-define` đặt trong `toolArgs` của Dart Code. Cấu hình đối chiếu [VS Code Tasks](https://code.visualstudio.com/docs/debugtest/tasks) và [Dart Code launch configuration](https://dartcode.org/docs/launch-configuration/). ADB reverse theo [Android Developers](https://developer.android.com/develop/ui/views/layout/webapps/access-local-server).

## Mã đã sửa và kiểm chứng

- `.vscode/tasks.json`, `.vscode/launch.json`, `start-dev.ps1`: workflow chạy thử.
- `tools/dev/connect.py`, `tools/dev/check_live_connection.py`, `tools/dev/tests/test_connect.py`: quản lý kết nối và kiểm thử sống.
- `backend/main.py`: thêm service/dataId trong health để công cụ không dùng nhầm backend của thư mục khác.
- `lib/services/backend_connection_monitor.dart`: kiểm tra có timeout, tránh probe chồng nhau, bỏ phản hồi địa chỉ cũ, ngừng khi app background và kiểm tra lại khi resume.
- `lib/services/scan_transfer_controller.dart`, `lib/services/api/scan_api.dart`, `lib/models/scan_job.dart`: tách lỗi kết nối với lỗi dữ liệu/dựng hình; khôi phục trạng thái có kiểm soát.
- Store/config, app lifecycle, trang chủ và cấu hình kết nối: giữ địa chỉ, thêm mặc định debug và trạng thái tự động. Android host vẫn Java; không thêm source Kotlin.

Kiểm thử thực tế:

- **61 tests Python đạt trong 40,70 giây**, gồm backend, công cụ SfM và 10 kiểm thử dev runner. Có kiểm tra lệnh dừng từ chối tác vụ đang xử lý cả khi API đang tắt. XML: `local_data/test_runs/auto_usb_python_final_20261214.xml`.
- **50 tests Flutter đạt**, gồm tự retry sau outage, phản hồi cũ không ghi đè địa chỉ mới, background/resume, không tự upload khi nối lại, không chạy lại phiên failed, địa chỉ lưu thắng mặc định và bố cục nhỏ/chữ lớn.
- `dart analyze lib test integration_test`: **No issues found**.
- Khởi động công cụ khi backend đang tắt: API, worker và TECNO đều sẵn sàng. `start-dev.ps1 -Once` chạy lại dùng cùng PID, không gặp trùng cổng.
- Khi watcher đang chạy, xóa riêng mapping `tcp:8001` trên TECNO để mô phỏng mapping bị mất. Watcher tự nối lại trong **2,469 giây**. Số tác vụ trước/sau không đổi. Bằng chứng `local_data/user_checks/auto_usb_live_20261214.json`.
- Sao lưu app trước cài tại `local_data/device_backups/20261214T074335006772Z/app_flutter.tar` (177.422.848 byte). Cài APK bằng `adb install -r`, không gỡ/clear data; cả 8 SHA-256 ảnh trước/sau khớp.
- Quan sát TECNO tự hiện trạng thái sẵn sàng sau mở app và sau force-stop/mở lại, **không bấm Kiểm tra và lưu**. Bằng chứng tại `local_data/user_checks/auto_usb_device_20261214/`. Kiểm thử qua CLI và app thật; chưa thao tác nút F5 trong giao diện VS Code ở lượt này.

[Số liệu kiểm chứng](verification/auto-usb-20261214.json). Bản sửa xử lý việc kết nối môi trường test; không thay đổi kết luận Giai đoạn 2 về bộ 8 ảnh thiếu tương ứng hình học.
