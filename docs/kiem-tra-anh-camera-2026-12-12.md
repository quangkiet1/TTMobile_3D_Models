# Kiểm tra bộ ảnh camera và kết nối máy chủ — 12/12/2026

## Kết quả

Đã khôi phục kết nối USB tới backend Python/FastAPI cổng 8001 và khởi chạy một worker CPU. App kiểm tra và báo worker đang hoạt động. Bộ 8 ảnh camera của người dùng đã được upload đủ, SHA-256 trên backend khớp toàn bộ ảnh gốc. Pipeline chạy thật nhưng **không tạo được GLB**: COLMAP không tìm được cặp ảnh khởi tạo phù hợp ở `03_sparse`.

Scan ID: `c52724ec-d05b-4e09-b551-2a304167cc66`. Request UUID: `91246dfd-dc78-42c4-a819-fc1ee4dd13c2`. Tên trong app: **Dien thoai - bo anh 12-12**. Pipeline mất **17,61 giây**, thời gian server từ bắt đầu đến kết thúc khoảng 19 giây. Lịch sử ghi failed, không thay bằng model mẫu.

Hai vấn đề khác nhau được xác định:

- Khi bắt đầu kiểm tra, API và worker đều chưa chạy; do đó địa chỉ đã lưu `http://127.0.0.1:8001` không có dịch vụ phản hồi. Đã chạy lại hai tiến trình và `adb reverse` cho TECNO qua USB. Sau đó health và upload đều thành công.
- App còn hiển thị lỗi kết nối cũ sau khi **Kiểm tra và lưu** thành công nếu lần gửi trước chưa tạo request. Đã sửa `ScanTransferController.configure`: chỉ xóa thông báo/đưa về idle khi chưa có request và storage đã sẵn sàng. Phiên dựng thất bại đang có vẫn giữ trạng thái và lỗi. Thêm regression test cho cả hai tình huống.

`flutter analyze` không có lỗi (46,7 giây); **35/35 Flutter tests đạt** (khoảng 12 giây). Build APK debug arm64 đạt (56,3 giây). Backend/pipeline không sửa trong lượt này.

## Ảnh đầu vào và giới hạn

8 ảnh camera, mỗi ảnh 3048×4064, tổng **51.689.786 bytes**. Ảnh được giữ trong app; không xóa, thay hoặc chỉnh sửa ảnh gốc. Backup documents trước thử tại `local_data/device_backups/20261212T153751699126Z/app_flutter.tar` (177.365.504 bytes); đã đọc và kiểm tra đủ bytes/hash của từng ảnh bên trong tar. Backup trước cập nhật tại `local_data/device_backups/20261212T154354795802Z/app_flutter.tar` (177.371.136 bytes). Cài bản sửa bằng `adb install -r`, so sánh manifest, hash 8 ảnh, settings và current scan trước/sau.

Đầu vào là điện thoại đen bóng, được cầm và đổi hướng giữa các ảnh; các góc mặt trước/mặt sau/cạnh khác nhau khá xa. Đây là quan sát từ ảnh, không phải phép đo độc lập nguyên nhân thất bại. Log xác định có matches nhưng mọi khởi tạo được thử đều bị loại; cuối cùng `No good initial image pair found` và `Failed to create any sparse model`. Bộ ảnh không đủ điều kiện hình học cho cấu hình pipeline hiện tại; đủ tối thiểu 8 file không có nghĩa dựng được 3D.

Để thử tiếp, nên chọn vật thể có họa tiết rõ và bề mặt lì; đặt cố định, di chuyển camera quanh nó theo bước nhỏ, giữ ánh sáng ổn định và nhiều phần chung giữa ảnh liên tiếp. Hướng dẫn [COLMAP](https://colmap.github.io/tutorial.html) khuyến nghị texture rõ, tránh phản xạ, ảnh chồng lấp cao và mỗi phần nhìn thấy trong ít nhất ba ảnh. Theo quy trình chụp của project, có thể chuẩn bị khoảng 50–70 ảnh ở vài độ cao; con số này không đảm bảo thành công. Không trộn ảnh vật thể khác vào bộ đang có. Xem [hướng dẫn chụp](chup-anh-3d.md).

## Khi lần sau báo không kết nối được

Mở thư mục project trong VS Code. Chạy hai lệnh sau trong **hai terminal riêng**, giữ cả hai tiến trình chạy:

Terminal 1 — API:

```powershell
& .\.venv3d\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8001 --workers 1
```

Terminal 2 — worker:

```powershell
& .\.venv3d\Scripts\python.exe -m backend.worker
```

Nếu API/worker đã chạy thì dùng tiến trình hiện có, không mở bản trùng. `WinError 10048` nghĩa là cổng đã được sử dụng. Chỉ chạy một worker cho thư mục dữ liệu này.

Terminal 3 — nối điện thoại qua USB:

```powershell
& 'C:\Android\Sdk\platform-tools\adb.exe' -s 138412552J008284 reverse tcp:8001 tcp:8001
Invoke-RestMethod http://127.0.0.1:8001/health
```

Trong app → biểu tượng kết nối → địa chỉ `http://127.0.0.1:8001` → **Kiểm tra và lưu**. Phải thấy đã kết nối và worker đang hoạt động trước khi gửi bộ mới. Cấu hình này cần USB và mapping adb reverse; rút cáp/reset ADB có thể phải nối lại. Muốn dùng Wi-Fi xem [Giai đoạn 6](giai-doan-6.md), cần API lắng nghe LAN và địa chỉ IPv4 của máy tính.

Bằng chứng riêng trên máy tính ở `local_data/user_checks/20261212_camera/`, ảnh chụp màn hình ở `build/stage7/user_*.png`, log pipeline ở `local_data/backend/scans/c52724ec-d05b-4e09-b551-2a304167cc66/`. Các thư mục này được loại khỏi Git. [Số liệu kiểm chứng](verification/kiem-tra-anh-camera-2026-12-12.json).
