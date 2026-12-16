# object_3d_scanner

**Cập nhật gói 16/12/2026:** đã kiểm chứng `model_viewer_plus 1.10.0` trên TECNO, thêm `exif 3.3.0` để xem camera/tiêu cự ảnh và `share_plus 13.3.1` để xuất GLB đã xác minh. 63/63 kiểm thử Flutter đạt; APK mới đã cài và thử chức năng thật, giữ nguyên 8 ảnh cùng lịch sử. [Báo cáo công nghệ/kết quả](docs/lo-trinh-unity/danh-gia-pubdev-20261216.md) · [Cách sử dụng](docs/huong-dan-chay-va-test.md). Giai đoạn 2 với 8 ảnh vẫn FAIL.

**Trọng tâm 16/12/2026: khảo sát lại Giai đoạn 2 sau khi viewer đã PASS.** `model_viewer_plus: ^1.10.0` đã có và cung cấp renderer cho WebView cục bộ; phần còn thiếu là GLB đúng vật thể. [Khảo sát 8–9 ảnh, video và các hướng ước lượng camera](docs/lo-trinh-unity/khao-sat-kha-thi-giai-doan-2-20261216.md).

**Cập nhật 15/12/2026 — Giai đoạn 3 PASS độc lập trên TECNO.** Đã tích hợp Unity/IL2CPP ARM64, sửa lỗi đường dẫn và màn hình ngang, kiểm thử hai GLB đối chứng có nhãn, xoay/zoom/reset/Back/lifecycle và giữ nguyên 8 ảnh. Hồi quy: 77 Python, 55 Flutter, 6 Unity EditMode, 7 Java đều đạt. [Báo cáo](docs/lo-trinh-unity/giai-doan-3.md) · [Hướng dẫn](docs/huong-dan-chay-va-test.md) · [File test/việc cần làm](docs/kiem-thu-va-viec-can-lam.md).

**Giai đoạn 2 vẫn FAIL với bộ 8 ảnh riêng.** ALIKED/LightGlue và mapper bổ sung chỉ đạt tối đa 4 camera với 3 điểm; chưa có GLB vật thể. [Bằng chứng mới](docs/lo-trinh-unity/giai-doan-2-thu-bo-sung-20261215.md). Giai đoạn 1 đã PASS; 4–7 chưa kiểm thử lại. [Workflow hiện tại](docs/kiem-thu-theo-giai-doan.md).

Các mốc phía dưới ghi lại lịch sử; ưu tiên các báo cáo cập nhật trên khi đối chiếu trạng thái.

**Kiểm thử lại Giai đoạn 2 ngày 15/12: chưa PASS vật thể.** Đã sửa DLL/PATH và giữ EXIF camera; 75 Python tests đạt, OpenMVS đối chứng tạo GLB mới. Bộ 8 ảnh vẫn chỉ có model rời 3 camera, mask vật thể 0 camera; không xuất GLB thay thế. [Báo cáo](docs/lo-trinh-unity/kiem-thu-lai-giai-doan-2-20261215.md).

**Kiểm thử lại từng giai đoạn:** [Giai đoạn 1 đã PASS ngày 15/12](docs/lo-trinh-unity/kiem-thu-lai-giai-doan-1-20261215.md): 55 Flutter tests, analyze, APK ARM64 và hai lần mở trên TECNO đạt; giữ nguyên 8 ảnh. [Workflow và trạng thái từng giai đoạn](docs/kiem-thu-theo-giai-doan.md). Chưa bắt đầu lượt kiểm thử lại Giai đoạn 2.

**15/12/2026 — Export Unity đã xong:** `local_data/unity_exports/export_20261215T020043Z`, có `unityLibrary` ARM64; 6 tests EditMode và 18 kiểm tra export/Java đạt. [Báo cáo](docs/lo-trinh-unity/giai-doan-3-export-20261215.md). Chưa build APK Flutter có Unity hoặc nghiệm thu renderer trên điện thoại.

**Bàn giao đang cập nhật (14/12/2026):** [Hướng dẫn chạy và kiểm thử](docs/huong-dan-chay-va-test.md), [kết quả kiểm thử và việc cần làm](docs/kiem-thu-va-viec-can-lam.md), [script kiểm tra có log](tools/testing/check_all.py). Đã thêm source Unity/C# và cầu nối Java/Dart; chưa nghiệm thu Unity trên Android. Hub 4.0.3 và Editor 6000.3.26f1 đã cài; còn license và Android modules. Báo cáo hiện tại: [Giai đoạn 3](docs/lo-trinh-unity/giai-doan-3.md).

Đồ án Flutter Android tái tạo vật thể 3D từ tối đa 9 ảnh thủ công hoặc một video. Backend Python/FastAPI chọn 12–60 khung hình từ video rồi dùng pipeline COLMAP/OpenMVS chung.

**Chạy thử tự kết nối:** cắm Android/cho phép USB debugging, chọn thiết bị trong VS Code và nhấn **F5 → Android + backend tu dong**. Task tự bật API/worker, thiết lập ADB reverse và nối lại khi mapping mất. Nếu mở app đã cài, chạy `.\start-dev.ps1` tại root project và giữ terminal watcher. App tự kiểm tra địa chỉ đã lưu; debug mới mặc định USB `http://127.0.0.1:8001`. [Hướng dẫn và kiểm chứng](docs/tu-dong-ket-noi-khi-test.md).

**Yêu cầu mới (12/12/2026): Flutter/Dart → FastAPI/Python → OpenMVS CPU → GLB → Unity/C# toàn màn hình.** Khảo sát Giai đoạn 0 khi đó chưa có Unity. Ngày 14/12 đã cài Hub/Editor và thêm source viewer; chưa chạy Unity trên Android. Viewer WebView thuộc bản trước, không được tính là Unity. Xem [Giai đoạn 0](docs/lo-trinh-unity/giai-doan-0.md) và [trạng thái Giai đoạn 3 hiện tại](docs/lo-trinh-unity/giai-doan-3.md). Các báo cáo Giai đoạn 0–7 cũ bên dưới là lịch sử lộ trình trước.

**Tiến độ lộ trình mới:** [Giai đoạn 1](docs/lo-trinh-unity/giai-doan-1.md) đã cập nhật trang chủ **Quét bằng camera / Tạo 3D từ ảnh**, analyze sạch và 37 tests đạt; đã build/cài/mở trên TECNO, giữ nguyên 8 ảnh. Chưa tích hợp Unity.

**Giai đoạn 2 mới: đã triển khai 8–9 ảnh thủ công và một video, chưa đạt chất lượng vật thể người dùng.** Camera/thư viện/API chặn quá 9 ảnh; video có endpoint riêng và worker tự chọn frames. Đối chứng đúng 9 ảnh thật Sceaux dựng mới qua OpenMVS, 9/9 camera; bộ 8 ảnh điện thoại vẫn thất bại, không có GLB thay thế. Đã cài/kiểm tra trên TECNO, giữ nguyên hash 8 ảnh và kết nối API/worker qua USB cổng 8001. Xem [triển khai, kiểm thử và cách chạy](docs/lo-trinh-unity/giai-doan-2-trien-khai-9-anh-video.md), [phân tích 8 ảnh](docs/lo-trinh-unity/phan-tich-8-anh-va-phuong-an-9-anh-video.md). Hướng dẫn 50–70 ảnh cũ hết hiệu lực cho luồng thủ công. Chưa có video vật thể thật để kiểm chứng, chưa chuyển Unity/Giai đoạn 3.

**Cập nhật 14/12/2026 — chỉ dùng 8 ảnh cũ theo yêu cầu:** đã thử ROI điện thoại 1600/2048 px, DSP-SIFT/guided matching và đối chứng toàn ảnh. Hai lượt ROI đều không giữ được camera; chỉ cặp 5–6 có 22/37 inliers. Thêm hỗ trợ mask cho công cụ chẩn đoán, 12 tests công cụ đạt; cả 8 hash trên TECNO/máy tính vẫn giữ nguyên. [Báo cáo phép thử và lệnh tái chạy](docs/lo-trinh-unity/giai-doan-2-thu-8-anh-loai-nen-20261214.md). Chưa có GLB hợp lệ của vật thể, không đánh dấu Giai đoạn 2 hoàn tất.

**Báo cáo từng giai đoạn:** [Giai đoạn 2 — công nghệ, cách xử lý và kết quả kiểm thử](docs/lo-trinh-unity/giai-doan-2.md); [Giai đoạn 3 — khảo sát, phương án và kiểm thử còn thiếu](docs/lo-trinh-unity/giai-doan-3.md). Báo cáo phân biệt rõ công nghệ đã chạy với công nghệ dự kiến, kết quả vật thể người dùng với GLB đối chứng và các tiêu chí chưa đạt.

**Ngôn ngữ:** người dùng đã đồng ý tiếp tục bản Flutter/Dart với Activity Android dùng Java và Gradle của project dùng Groovy. Source Android do project quản lý không còn `.kt`/`.kts`; các công cụ/thư viện Flutter vẫn có Kotlin. Đây không phải app viết hoàn toàn bằng Java. Backend giữ Python/FastAPI. Xem [kiểm kê và hướng xử lý](docs/java-va-huong-xu-ly-3d.md).

## Phạm vi hiện tại — Xem GLB và lịch sử (Giai đoạn 7)

App đã có cấu hình/kiểm tra backend, upload có tiến độ, theo dõi/retry cùng requestId/scanId và tải GLB kiểm tra kích thước/hash. Giai đoạn 7 thêm viewer cục bộ có xoay, zoom, đặt lại góc nhìn, lật đứng; hiển thị tên/ngày tạo và lịch sử nhiều phiên phân biệt thành công/thất bại. **34 tests Flutter đạt**, `flutter analyze` không có lỗi. Đã mở GLB thật trên TECNO khi backend tắt và kiểm tra lịch sử sau mở lại app. Xem [Giai đoạn 7](docs/giai-doan-7.md) và [số liệu](docs/verification/giai-doan-7.json). Chưa bắt đầu Giai đoạn 8.

**Dùng nhanh:** trang chủ → biểu tượng đồng hồ **Lịch sử phiên quét** → chọn phiên thành công → **Mở mô hình 3D**. Kéo một ngón để xoay hoặc dùng các nút xoay/thu/phóng; mô hình đã tải mở được khi backend tắt. Phiên thất bại chỉ hiển thị lý do. Cách chạy USB/LAN nằm ở [Giai đoạn 6](docs/giai-doan-6.md); kết quả backend gần nhất ở giai đoạn đó là 25 tests đạt, backend không đổi trong Giai đoạn 7.

**Cập nhật kiểm tra ảnh người dùng 12/12:** đã khôi phục API/worker và USB, upload đủ 8 ảnh camera gốc; COLMAP thất bại khi khởi tạo nên chưa có GLB. Đã sửa thông báo lỗi mạng cũ còn lưu sau kết nối lại thành công; **35 Flutter tests đạt**. Kết quả và lệnh khởi động lại máy chủ nằm ở [báo cáo kiểm tra bộ ảnh camera](docs/kiem-tra-anh-camera-2026-12-12.md). Bản APK hiện tại bao gồm sửa lỗi này; số hash APK trong báo cáo Giai đoạn 7 là của bản trước đó.

**Bản sửa Giai đoạn 7 mới nhất:** app có cập nhật lý do failed, lưu mã lỗi và hướng dẫn chụp/chỉnh bộ ảnh ngay trong phiên/lịch sử; **37 Flutter tests và 29 backend tests đạt**. Đã cài và kiểm tra trên TECNO, giữ nguyên 8 ảnh. Thử DSP-SIFT/guided matching chỉ ghép được nhóm lớn nhất 3/8 camera nên bộ hiện tại vẫn chưa có GLB. Xem [kết quả và hướng xử lý](docs/giai-doan-7-xu-ly-loi.md).

**Sự cố cần biết:** một lượt integration test đã tự gỡ app do thiếu `--no-uninstall`, làm mất dữ liệu riêng của app chứa 8 ảnh camera; hiện chưa khôi phục được. Báo cáo Giai đoạn 6 ghi rõ sự cố. Các lượt sau phải sao lưu trước và dùng `--no-uninstall`; helper `tools/testing/run_device_check.py` thực hiện hai bước này.

Ở Giai đoạn 5, backend **Python 3.12/FastAPI**, SQLite và một worker riêng đã chạy COLMAP/OpenMVS trên CPU qua `POST /scans`, `GET /scans/{scanId}`, `GET /scans/{scanId}/model` và `/health`. Lượt HTTP độc lập khi đó dựng GLB mới từ 11 ảnh công khai với 99.941 tam giác, texture nhúng 2048×2048; POST trả 202 trong 0,609 giây, pipeline chạy khoảng 259 giây và 24 bài kiểm thử backend đạt. Xem [kết quả Giai đoạn 5](docs/giai-doan-5.md), [số đo](docs/verification/giai-doan-5.json). Số liệu Giai đoạn 6 nằm trong báo cáo riêng liên kết phía trên.

Trang chủ Android có hai luồng hoạt động: **Chọn ảnh từ thư viện** (chọn nhiều ảnh) và **Quét bằng camera** (chụp thủ công từng ảnh, chưa phải quét tự động). Cả hai dùng chung `PhotoBatch`, lưu bản sao ảnh trên thiết bị và mở cùng màn hình kiểm tra ảnh. Có xem/phóng to, xóa, chụp lại ảnh camera cuối, kiểm tra ảnh rỗng/hỏng/trùng và khôi phục bộ ảnh khi mở lại app.

Xem [hướng dẫn và kết quả Giai đoạn 3–4](docs/giai-doan-3-4.md). **Xác nhận bộ ảnh** hiện mở bước gửi lên backend đã cấu hình. Chỉ kết quả thực sự completed và tải/kiểm tra hợp lệ mới được báo thành công; không hiển thị model mẫu thay thế.

Đã kiểm tra thật trên TECNO CM5: camera chụp/chụp lại, đóng/mở theo lifecycle, nhập 8 ảnh thư viện, chống trùng, hủy picker, xem/xóa và giữ bộ ảnh sau cài cập nhật APK. `flutter analyze` không có lỗi, 15 bài kiểm thử đạt. Camera dùng độ phân giải tối đa thiết bị hỗ trợ; ảnh mới trên TECNO đạt 3048 × 4064 px. [Số liệu kiểm chứng](docs/verification/giai-doan-3-4.json).

Pipeline cục bộ **COLMAP CPU → OpenMVS CPU → GLB có texture nhúng** đã dựng được mô hình mới từ 11 ảnh thật công khai Sceaux Castle, không dùng mesh hoặc dữ liệu camera dựng sẵn. GLB cuối có 99.952 tam giác, texture 2048×2048, được kiểm tra cấu trúc/Khronos và quan sát trong trình xem cục bộ. Đây là dữ liệu thử công khai; bộ ảnh vật thể riêng sẽ do người dùng kiểm thử sau.

Xem [kết quả và cách chạy Giai đoạn 2](docs/giai-doan-2.md), [hướng dẫn chụp ảnh](docs/chup-anh-3d.md), [số đo kiểm chứng](docs/verification/giai-doan-2.json). Các công cụ/ảnh/kết quả ở `.tools/`, `.venv3d/`, `local_data/` được loại khỏi Git. Chạy từ VS Code/PowerShell:

```powershell
& .\.venv3d\Scripts\python.exe tools\photogrammetry\run_pipeline.py --images local_data\photos\object_01 --max-side 1280 --threads 2
```

Lệnh trên dùng ảnh bạn đã chép vào `local_data\photos\object_01`; thư mục rỗng sẽ bị từ chối. Bộ thử có sẵn nằm trong `local_data\photos\demo_sceaux`. Mỗi lần dựng ghi `report.json`, log và model vào thư mục mới trong `local_data\runs`. Pipeline chưa tự tách vật thể khỏi nền, chưa đảm bảo mesh kín 360° và đang tắt seam leveling vì lỗi mảng đen đã gặp; xem giới hạn đầy đủ trong báo cáo.

## Cấu trúc

```text
lib/
  main.dart                 # Điểm khởi chạy
  app.dart                  # Cấu hình MaterialApp và giao diện chung
  screens/
    home_screen.dart        # Trang chủ
    photo_review_screen.dart # Màn hình kiểm tra ảnh chung
    camera_capture_screen.dart # Camera chụp thủ công
    model_viewer_screen.dart # Xem GLB cục bộ, xoay/zoom và xử lý lỗi
    scan_history_screen.dart # Danh sách và chi tiết lịch sử
  models/
    photo_batch.dart        # PhotoBatch/ScanPhoto dùng chung cho hai nguồn ảnh
    scan_history.dart       # Trạng thái, ngày và metadata nhiều phiên
  services/
    gallery_service.dart    # Chọn nhiều ảnh và retrieveLostData
    photo_session_controller.dart # Quản lý bộ ảnh, tiến độ và lỗi
    camera_session.dart     # Tuần tự hóa khởi tạo/chụp/đóng camera
    api/scan_api.dart       # HTTP thật, multipart, trạng thái và download
    scan_transfer_controller.dart # Tiến độ, retry và phiên hiện tại
    storage/scan_transfer_store.dart # Lưu cấu hình/phiên/cache model
    storage/photo_draft_store.dart # Bản sao ảnh và manifest có dự phòng
    storage/scan_history_store.dart # Lịch sử JSON từng phiên, ghi có dự phòng
    local_model_server.dart # Chỉ phục vụ trang/JS/GLB cố định trên loopback
  widgets/photo_widgets.dart # Ảnh thu nhỏ, xem ảnh và thông báo dùng chung
test/
  widget_test.dart           # Trang chủ, hủy chọn và bố cục nhỏ/chữ lớn
  photo_draft_store_test.dart # Lưu/khôi phục, ảnh lỗi/trùng, thay/xóa bản sao
  camera_session_test.dart   # Quyền, lifecycle, khởi tạo và chụp đồng thời
  camera_screen_test.dart    # Giao diện quyền camera bị từ chối
  scan_transfer_test.dart    # Upload, retry, download và phục hồi phiên
  scan_history_test.dart     # Lịch sử, migration, cache và viewer lỗi
docs/
  giai-doan-0.md             # Kết quả kiểm tra môi trường
  giai-doan-1.md             # Kết quả build, test và chạy trên điện thoại
  giai-doan-2.md             # Pipeline CPU và GLB thật từ ảnh công khai
  giai-doan-3-4.md           # Chọn ảnh/camera: cách chạy và bằng chứng kiểm thử
  giai-doan-5.md             # Backend FastAPI, SQLite, worker và API thử độc lập
  giai-doan-6.md             # Flutter kết nối, kiểm chứng thiết bị và sự cố dữ liệu
  giai-doan-7.md             # Viewer, lịch sử và kiểm tra trên TECNO
backend/
  main.py                   # FastAPI và tải GLB
  config.py, store.py        # Cấu hình, SQLite, hàng đợi và trạng thái
  uploads.py                # Kiểm tra/lưu ảnh theo từng phiên
  worker.py, processes.py   # Worker CPU, lifecycle/timeout và khóa OS
  tests/test_backend.py     # 24 bài kiểm thử backend
tools/backend/smoke.py      # HTTP thật → worker → GLB mới → tải/kiểm tra
```

Flutter dùng Dio 5.11.1, `scan_api.dart` là HTTP client thật. Controller điều phối gửi/theo dõi/tải và lưu lịch sử; store giữ cấu hình, phiên hiện tại và cache. Viewer dùng WebView 4.14.1 cùng renderer JS đóng gói trong model_viewer_plus 1.10.0, không tải JS từ CDN. Giao diện dùng `material_ui` tương thích Flutter 3.50. Dependency backend ở `backend/requirements.txt`, bản đầy đủ đã kiểm thử gồm các dependency phát triển ở `backend/requirements-dev.lock.txt`.

## Chạy backend trong VS Code

Tại thư mục gốc project, dùng môi trường `.venv3d` và công cụ portable đã chuẩn bị từ Giai đoạn 2:

```powershell
& .\.venv3d\Scripts\python.exe -m pip install -r backend\requirements-dev.lock.txt
```

Terminal 1 — API:

```powershell
& .\.venv3d\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --workers 1
```

Terminal 2 — worker:

```powershell
& .\.venv3d\Scripts\python.exe -m backend.worker
```

Mở **http://127.0.0.1:8000/docs** để thử API; `/health` báo `workerOnline: true` khi worker đang chạy. Dữ liệu mặc định ở `local_data/backend`, nằm ngoài Git. Xem [hướng dẫn chi tiết](docs/giai-doan-5.md) để gửi ảnh bằng PowerShell, xử lý lỗi, chạy kiểm thử và thay cấu hình.

## Chạy trên Android thật bằng VS Code và PowerShell

Môi trường đã kiểm tra: Flutter 3.50.1, Dart 3.14.0, Android SDK Build Tools 36.0.0, JDK 21 cho Flutter. Chi tiết nằm trong [báo cáo môi trường](docs/giai-doan-0.md). Không cần cài Android Studio để viết mã hoặc chạy bằng các lệnh dưới đây khi Android toolchain đã hợp lệ.

1. Mở thư mục project trong VS Code bằng **File → Open Folder**.
2. Kết nối điện thoại bằng cáp USB có truyền dữ liệu; mở khóa điện thoại. Nếu có yêu cầu cấp quyền USB debugging, xác nhận trên điện thoại.
3. Chọn **Terminal → New Terminal**, dùng PowerShell và chạy:

```powershell
flutter pub get
flutter devices
flutter analyze
flutter test
```

4. Lấy ID Android từ `flutter devices`, rồi chạy lệnh dưới với ID thật thay cho `ANDROID_DEVICE_ID`:

```powershell
flutter run -d ANDROID_DEVICE_ID
```

5. **Chọn ảnh từ thư viện** → chọn nhiều JPG/PNG → kiểm tra ảnh, bấm ảnh để phóng to, xóa ảnh không dùng. **Quét bằng camera** → cấp quyền Camera khi điện thoại hỏi → chụp nhiều ảnh → **Kiểm tra N ảnh**. Camera không ghi âm; ảnh chụp được lưu riêng trong app, chưa tự chép vào thư viện hệ thống.
6. Bộ ảnh được lưu sau mỗi ảnh hợp lệ. Tối thiểu 8 ảnh khác nhau để **Xác nhận bộ ảnh**; tối đa 150 ảnh, mỗi ảnh ≤50 MiB, cạnh ngắn ≥320 px. Tất cả phải chụp cùng một vật thể; đủ số ảnh không đảm bảo dựng 3D thành công. Dùng **Xóa tất cả** trong màn hình kiểm tra trước khi chuyển sang vật thể mới; thao tác này chỉ xóa bản sao trong app.
7. Khi terminal `flutter run` còn mở: nhấn `r` để hot reload; `d` để ngắt debugger và giữ app chạy trên máy; `q` để kết thúc phiên chạy.

Nếu `flutter devices` chưa thấy Android: kiểm tra USB debugging, hộp thoại cho phép trên điện thoại, cáp truyền dữ liệu và driver USB của hãng. Với lỗi ADB, dùng bản `platform-tools/adb` thuộc Android SDK đã cấu hình để chạy `devices -l`; môi trường này có thêm một bản ADB kèm scrcpy.

## Tài liệu tham khảo

- [Flutter MaterialApp](https://api.flutter.dev/flutter/material/MaterialApp-class.html)
- [Chuyển Material sang package material_ui](https://docs.flutter.dev/release/breaking-changes/material-ui-and-cupertino-ui)
- [Flutter FilledButton](https://api.flutter.dev/flutter/material/FilledButton-class.html)
- [Gỡ lỗi Flutter với VS Code](https://docs.flutter.dev/testing/debugging)
#   T T M o b i l e _ 3 D _ M o d e l s 
 
 
