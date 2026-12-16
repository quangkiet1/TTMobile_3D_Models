# Mốc 0 — Khảo sát luồng scan từ video trên LAN

Ngày: 17/12/2026. Phạm vi: đọc mã, kiểm tra công cụ đã cài, tạo nhánh và lập kế hoạch. **Chưa triển khai tính năng, chưa chạy dựng hình, chưa cài thêm công cụ.**

## Git và phạm vi giữ nguyên

- Trước khi bắt đầu, `git status --short` không có thay đổi.
- Nhánh nền: `main`, commit **`a7abb7f` — `fix view 3D models`**.
- Đã chạy `git switch -c feature/scan-pipeline` và xác nhận nhánh hiện tại là **`feature/scan-pipeline`**.
- Commit Mốc 0 chỉ chứa tài liệu này. Không đưa video, mô hình lớn, dữ liệu job, cache hay log vào commit; không merge vào main.
- Các GLB/ảnh người dùng đã có trong commit nền được giữ nguyên. Không gỡ chúng khỏi lịch sử hoặc thay đổi dữ liệu để làm sạch Git.
- Giữ chức năng nhập/xem/lưu/đổi tên/xóa GLB hiện có. Không thay package, sửa hay refactor renderer/viewer. Luồng scan mới chỉ nhận một video; không đưa UI ảnh hoặc Meshy cũ trở lại luồng chính.

## 1. Viewer thực tế và đường đi GLB

**Project hiện không dùng `flutter_scene`.** Không có package đó trong `pubspec.yaml`/`pubspec.lock`. Viewer đang hoạt động dùng JavaScript đóng gói trong `model_viewer_plus 1.10.0` và `webview_flutter 4.14.1`. Sẽ tích hợp vào viewer này, không cài flutter_scene.

Đường đi hiện tại:

1. `lib/main.dart` chạy `Object3DScannerApp` trong `lib/app.dart`, mở `LibraryScreen`.
2. `LibraryScreen._import()` trong `lib/library/library_screen.dart` gọi method channel `object3d/model_files`, method `pick`.
3. Java `MainActivity` mở `ACTION_OPEN_DOCUMENT`. `ContentResolver` đọc URI và sao chép vào cache `model_imports/selected_*.glb`; tên người dùng chỉ dùng làm nhãn, không làm đường dẫn lưu. Giới hạn 100 MiB.
4. `LibraryStore.importFile(path, name)` trong `lib/library/library_store.dart` sao chép vào `app_flutter/model_library_v1/<random_hex_id>/model.glb`, kiểm tra cấu trúc và lưu metadata/hash trong `info.json`.
5. `LibraryScreen._open(LibraryModel model)` tạo route **`LibraryViewerScreen(model: model, store: store)`**.
6. `_LibraryViewerScreenState._open()` gọi `store.verify(model)` rồi **`LocalModelServer.start(widget.model.path)`**. Đây là điểm nhận đường dẫn GLB vật lý ở renderer.
7. `lib/services/local_model_server.dart` chỉ phục vụ HTML, JS và GLB được chọn tại `http://127.0.0.1:<port>/model.glb` trên chính điện thoại; WebView mở trang cục bộ đó. Không cần PC để xem thư viện đã lưu.

Điểm nối dự kiến cho kết quả scan: tải GLB vào file tạm của app → kiểm tra bytes/SHA-256/header → gọi **`LibraryStore.importFile(downloadPath, label + '.glb')`** → nhận `LibraryModel` → mở **`LibraryViewerScreen`** bằng constructor hiện có. Không chèn file vào cache cũ để giả lập một mô hình thư viện, không mở viewer Unity lịch sử.

Các file giữ nguyên theo thiết kế: `lib/library/viewer_screen.dart`, `lib/services/local_model_server.dart`, asset mẫu và package viewer. `LibraryStore` có API nhập công khai đủ dùng; chưa thấy cần sửa kho mô hình.

## 2. Backend/pipeline có thể tái sử dụng

Đã có một backend Python/FastAPI trong `backend/`, không cần server thứ hai.

| Thành phần | Hiện có | Điều chỉnh dự kiến |
| --- | --- | --- |
| `backend/main.py` | `/health`, upload video, tra cứu job, tải GLB; API version 0.6.0 | Luồng triển khai chỉ nhận video; vô hiệu hóa các endpoint ảnh/Meshy trong cấu hình chạy mới; bổ sung metadata mode mock/real rõ ràng |
| `backend/store.py` | SQLite/WAL, transaction enqueue/claim, idempotency, heartbeat | Giữ schema/ID và hàng đợi; tránh đọc/đổi dữ liệu job lịch sử khi kiểm thử |
| `backend/processes.py` | Khóa OS một worker, Windows Job Object, dọn cây tiến trình khi dừng | Tái sử dụng, kiểm thử lại shutdown/timeout |
| `backend/uploads.py` | Nhận một video, giới hạn 250 MiB, SHA-256, staging, tên `source.video`, UUID cho thư mục | Hiện chỉ kiểm tra rỗng/dung lượng trước enqueue; cần kiểm tra nội dung/container/thời lượng trước trả job hợp lệ |
| `backend/worker.py` | Xử lý tuần tự video → pipeline → validate → copy model; xử lý lỗi/timeout | Mode mock tách rõ ở Mốc 1; mode real dùng lại công cụ cũ, không fallback sang mẫu |
| `backend/video.py` | FFmpeg qua imageio, OpenCV/SIFT đo độ rõ, tương ứng, chuyển động và chọn frame | Hiện 12–60 frame, mặc định 1280 px; chuyển sang ngân sách mới mặc định 40, tối đa 80, giới hạn cạnh dài 1600 px, cấu hình tập trung |
| `tools/photogrammetry/run_pipeline.py` | COLMAP CPU → sparse/undistort → InterfaceCOLMAP → dense → mesh → texture GLB | Truyền cấu hình tập trung, ngưỡng camera/điểm, kiểm soát RAM/timeout, xác nhận dùng CPU |
| `tools/photogrammetry/pack_glb.py` | Nhúng texture sidecar vào GLB, giữ geometry/UV | Tái sử dụng; không đổi đuôi OBJ/PLY thành GLB |
| `tools/photogrammetry/validate_glb.py` | Kiểm tra header/chunks, mesh tam giác, chỉ số, UV, texture nhúng | Tái sử dụng, đồng bộ giới hạn đầu ra với thư viện 100 MiB |
| `tools/photogrammetry/check_gltf.cjs` | Khronos validator offline nếu dependency local sẵn | Dùng kiểm tra độc lập ở Mốc 4, không coi kiểm tra cấu trúc là chất lượng hình học |

`Store.claim()` dùng `BEGIN IMMEDIATE` và từ chối lấy job nếu đã có `processing`; worker còn có khóa OS theo data directory. Một API process và một worker cho cùng thư mục dữ liệu là cấu hình dự kiến. `max_pending=3` hiện là tổng queued + processing, không phải ba job xử lý song song.

Pipeline cũ có log từng lệnh, mã thoát, thời gian, RSS quan sát và report theo job. Ngưỡng camera hiện là ít nhất 80% ảnh, tối thiểu 6 camera; đã ghi số sparse points nhưng chưa có ngưỡng chất lượng điểm đầy đủ. Không có điều kiện đảm bảo geometry chỉ thuộc vật thể thay vì nền. Đây là phần cần nghiệm thu thật ở Mốc 4.

## 3. Hợp đồng API đề xuất: giữ endpoint cũ

Theo quyền điều chỉnh API để tương thích backend hiện có, **không tạo thêm `/jobs` trùng chức năng**:

| Yêu cầu nghiệp vụ | Endpoint dùng lại | Dữ liệu/trạng thái |
| --- | --- | --- |
| Kiểm tra PC | `GET /health` | Service, worker, limits, mode/capability |
| Gửi một video | `POST /scans/video` | multipart `file` đúng một video, `name` tùy chọn; `Idempotency-Key` để phục hồi mất phản hồi; trả HTTP 202 với `scanId` |
| Theo dõi job | `GET /scans/{scan_id}` | `queued`, `processing`, `completed`, `failed`; `stage`, `progress` có thể null, `error`, metadata model |
| Phục hồi yêu cầu | `GET /scans/by-request/{request_id}` | Tránh gửi thêm job khi POST đã nhận nhưng client mất phản hồi |
| Tải kết quả | `GET /scans/{scan_id}/model` | Chỉ khi `completed`; trả GLB, bytes/SHA-256 đối chiếu qua metadata |

`scanId` tương đương job_id; `completed` tương đương done. App và README sẽ dùng đúng tên thực tế này. Không dựng phần trăm giả cho sparse/dense/mesh nếu không đo được; upload/download dùng số byte thực, xử lý PC hiển thị bước và trạng thái không xác định.

Mốc 1 dùng mode **mock được gắn nhãn rõ trên API/kết quả/UI**, file mẫu chỉ phục vụ thử truyền nhận. Cấu hình mock sẽ được chốt khi triển khai, không mặc định coi mock là scan thật. Từ Mốc 4, pipeline real thất bại phải trả failed, tuyệt đối không thay bằng GLB mẫu. Meshy/cloud/credits không thuộc luồng này và không được gọi.

## 4. Flutter cũ có thể dùng lại và các điểm cần nối

- `lib/screens/video_capture_screen.dart`: đã quay/chọn một video bằng `image_picker`, lưu draft, kiểm tra dung lượng; chưa hiển thị thời lượng thực.
- `lib/screens/backend_settings_screen.dart`: đã nhập URL, kiểm tra kết nối và lưu. Cần đảm bảo cấu hình LAN IP/cổng rõ và không dùng địa chỉ mặc định debug hard-code.
- `lib/services/api/scan_api.dart`: Dio upload/download, timeout, health, idempotency, xác minh GLB đã tải.
- `lib/services/scan_transfer_controller.dart`: polling mặc định 3 giây, phục hồi request, upload/download progress, retry trạng thái thay vì POST lại.
- `lib/services/storage/scan_transfer_store.dart`: cấu hình địa chỉ, video draft và trạng thái job bền vững. Hiện fallback debug `127.0.0.1:8001` cần bỏ khỏi luồng LAN mới.
- `lib/screens/scan_transfer_screen.dart`: còn UI ảnh/Meshy và mở `ModelViewerScreen` lịch sử. Khi nối luồng video phải dùng callback/adapter đưa GLB sang thư viện hiện tại, không chuyển ngược về viewer cũ.
- Main app hiện chỉ mở thư viện; các màn hình scan lịch sử chưa nằm trên đường điều hướng chính.
- Android manifest hiện loại quyền Camera. `network_security_config.xml` chỉ cho HTTP loopback, **HTTP tới IP LAN sẽ bị chặn**; Mốc 2 cần cập nhật quyền/policy phù hợp mà vẫn giữ đường loopback viewer.

Ưu tiên dùng package sẵn. Lấy thời lượng video bằng metadata Android/Java hoặc khả năng thư viện đã có sau khi xác minh; chưa quyết định thêm package. Không thay renderer để phục vụ scan.

## 5. Phiên bản và công cụ đã kiểm tra

### Flutter và Python

Đọc `pubspec.lock`, Flutter cache version và `importlib.metadata` của `.venv3d`; không suy từ ràng buộc `^`:

| Thành phần | Phiên bản thực tế |
| --- | --- |
| Flutter / Dart | 3.50.1 / 3.14.0 |
| camera / image_picker / dio | 0.12.2 / 1.2.4 / 5.11.1 |
| model_viewer_plus / webview_flutter | 1.10.0 / 4.14.1 |
| material_ui / path_provider / crypto | 1.13.0 / 2.1.6 / 3.0.8 |
| Python | 3.12.10, `.venv3d/Scripts/python.exe` |
| FastAPI / Uvicorn / python-multipart | 0.167.0 / 0.56.0 / 0.0.34 |
| OpenCV headless / imageio-ffmpeg | 4.13.0.92 / 0.8.2 |
| NumPy / Pillow / psutil | 2.5.5 / 13.0.0 / 7.2.2 |
| pytest / httpx2 | 9.2.0 / 2.18.1 |
| AGP / Gradle khai báo | 9.3.1 / 9.5.0 |

Backend có `requirements.txt`, `requirements-dev.txt`, `requirements-dev.lock.txt`; pipeline có `tools/photogrammetry/requirements.txt`. `pip check` báo **No broken requirements found**. Không chạy pip install/pub upgrade.

### Công cụ native

- **COLMAP 4.2.1**, commit `bd1fcf6`, banner xác nhận **without GPU support**. Có tại `.tools/colmap-4.2.1/bin/colmap.exe`. `-h` exit 0.
- **OpenMVS x64 2.4.0**, build Jan 20 2026, trong `.tools/openmvs-2.4.0/vc17/x64/Release/`. Đã gọi `--help` cho InterfaceCOLMAP, DensifyPointCloud, ReconstructMesh, TextureMesh. Công cụ ghi help vào file native log và exit 1; stdout rỗng không đồng nghĩa chưa cài. Đã đọc log xác nhận version/options.
- `TextureMesh --help` quảng cáo `--export-type` gồm **ply, obj, glb, gltf**. Có thể xuất GLB trực tiếp rồi đóng gói texture bằng packer sẵn, cần kiểm chứng kết quả thật ở Mốc 4.
- **FFmpeg 9.0.2** trong `.venv3d/Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg-win-x86_64-v9.0.2.exe`. `-version` exit 0. Không cần FFmpeg trên PATH vì wrapper tìm executable sẵn có.
- `toolchain.json` ghim COLMAP/OpenMVS và SHA archive; marker `.verified-sha256` hiện khớp cấu hình. Mốc này kiểm tra marker và chạy help/version, không tải hay cài lại công cụ và không tuyên bố đã rehash toàn bộ executable.

Log/help/inventory của khảo sát lưu **local, không commit** tại `local_data/test_runs/scan_pipeline_m0/`.

## 6. Windows/LAN và cấu hình tài nguyên dự kiến

Lệnh chạy sẵn có từ root project, dùng trực tiếp venv, không cần activate:

```powershell
# Terminal 1: API LAN; chỉ chạy sau khi Mốc 1 đã sẵn sàng.
& .\.venv3d\Scripts\python.exe -m uvicorn backend.main:app --host 0.0.0.0 --port 8001 --workers 1
# Terminal 2: một worker duy nhất, cùng SCAN_DATA_DIR với API.
& .\.venv3d\Scripts\python.exe -m backend.worker
```

`0.0.0.0` là địa chỉ bind của server; app phải nhập **IP LAN thật của PC** và cổng, không nhập 0.0.0.0/localhost. PC/điện thoại cùng LAN, Wi-Fi không chặn thiết bị với nhau; firewall cho phép cổng trên mạng riêng. Chưa khởi động server, đổi firewall hoặc thử kết nối LAN trong Mốc 0. `start-dev.ps1`/`tools/dev/connect.py` hiện dùng localhost + USB/ADB; không coi đó là bằng chứng chạy Wi-Fi.

Tài nguyên đề xuất tập trung tại **`backend/config.py`**, truyền xuống subprocess, tránh mỗi script một mặc định:

- Mặc định **40 frame**, có thể cấu hình 30–50; trần cứng **80**.
- Cạnh dài mặc định **1280 px**, trần cứng **1600 px**.
- **2 thread**, 1 job processing; queue có giới hạn.
- OpenMVS bắt đầu resolution level 1, 4 neighbor views, texture tối đa 2048 và mesh mục tiêu khoảng 100.000 mặt như cấu hình cũ; chỉ tăng sau đo RAM/thời gian/chất lượng.
- Video ban đầu giữ giới hạn **60 giây/250 MiB**; cấu hình timeout và ngưỡng RAM/disk cùng một nơi.
- GLB tự chứa, không cần decoder cloud, tối đa **100 MiB** để tương thích kho hiện có.
- Tạo UUID/tên ASCII cho job/frame/output; không dùng tên video upload làm đường dẫn hoặc chuỗi lệnh shell. Project cha có sẵn khoảng trắng `new pc`; không đổi tên/move project, truyền đường dẫn bằng argv list và kiểm tra công cụ trên đường dẫn đó.

## 7. Rủi ro và giới hạn cần kiểm chứng

- CPU thực tế **AMD Ryzen 7 7735HS**, 8 core/16 logical CPU; GPU **AMD Radeon(TM) Graphics**. Không có căn cứ sử dụng CUDA/NVIDIA.
- Windows báo khoảng **13,69 GiB RAM sử dụng được**, **1,89 GiB khả dụng** lúc khảo sát; dung lượng trống khoảng **43,97 GiB**. Đây là snapshot, không phải cam kết tài nguyên khi chạy. Ngưỡng cũ 0,8 GiB quá thấp cho dense; cần kiểm tra headroom trước native stage và giới hạn/giám sát RAM. Không tự đóng IDE hoặc tiến trình người dùng.
- 40–80 frame có chi phí matching/dense đáng kể trên CPU; chưa có phép đo để hứa thời gian hoàn tất. Khi thiếu RAM, trả lỗi hữu ích thay vì tiếp tục ép job/treo máy.
- Homography/SIFT trong selector chỉ là bằng chứng tương ứng 2D; không chứng minh người quay đã đi một vòng quanh vật đứng yên, không loại chắc chắn vật quay, video phẳng hoặc nền chi phối. Cần kiểm tra camera sparse, geometry và đối chiếu hình cuối.
- Ít hoa văn, vật bóng/trong suốt, chuyển động, mờ và vùng khuất vẫn có thể thất bại. Không bảo đảm khôi phục đáy, tỷ lệ mét hoặc mô hình kín.
- Backend hiện đánh dấu completed sau kiểm tra cấu trúc, **chưa đợi xác nhận renderer của app**. Mốc 4 phải tách kết quả dựng hợp lệ với xác nhận mở được trên thiết bị; có thể bổ sung bước xác nhận từ app để chỉ công bố done sau khi mở thành công. Không sửa viewer để che lỗi.
- Chưa chọn/chạy video vật thể thật trong mốc này. Help/version/pip check không phải kết quả dựng 3D thành công.

## 8. Kế hoạch file theo mốc, chưa áp dụng

| Mốc | File dự kiến tạo/sửa | Mục tiêu và kiểm thử |
| --- | --- | --- |
| 1 | `backend/config.py`, `main.py`, `store.py`, `uploads.py`, `worker.py`; `backend/tests/test_backend.py`, `test_video.py`; tài liệu chạy | Giữ API sẵn, video-only, kiểm tra đầu vào, mock có nhãn, một worker/queue, status/model, timeout; test với data directory tạm riêng |
| 2 | `lib/library/library_screen.dart`; màn hình video/settings/transfer; `lib/models/video_input.dart`, `scan_job.dart`; API/controller/storage có sẵn; adapter mới nếu cần `lib/services/scan_library_bridge.dart`; Java MainActivity/manifest/network XML; Flutter tests | Thêm lối vào video, IP/cổng, duration/size/name, upload/poll/download/resume; import GLB vào LibraryStore rồi gọi viewer hiện có; nghiệm thu mock, ghi rõ thiết bị |
| 3 | `backend/video.py`, `config.py`, `worker.py`; `backend/tests/test_video.py` | 40 frame ban đầu, tối đa 80, ≤1600 px, rõ/khác góc/có chồng lấp, log FFmpeg và lý do chọn/bỏ; không gọi đó là dựng 3D |
| 4 | `tools/photogrammetry/run_pipeline.py`, `support.py`, `report_sfm.py`, `validate_glb.py`/packer nếu cần; worker/config/tests | COLMAP CPU → OpenMVS CPU → textured GLB, ngưỡng camera/điểm, tài nguyên, đo thời gian/RAM/exitcode, kiểm tra độc lập và mở app với video thật |
| 5 | `README.md`, báo cáo/kịch bản kiểm thử | End-to-end thật + hồi quy thư viện, Windows setup/LAN/quay video/lỗi, kết quả và giới hạn trung thực |

Mỗi mốc có commit riêng. Mock và pipeline thật tách biệt; dữ liệu gốc/log lịch sử giữ nguyên. Không xử lý tự động các job cũ trong data directory hiện tại khi thử mock.

## Kết quả kiểm tra Mốc 0

- PASS: working tree sạch trước tạo nhánh, nhánh mới đúng tên, commit nền xác định.
- PASS: xác định viewer thực tế và điểm nhận file; API, worker, selector, pipeline CPU và toolchain đã đọc.
- PASS: native help/version chạy được và pip check sạch; không cài công cụ.
- Chưa thực hiện: Flutter build/test mới, server mock, truyền video qua LAN, dựng GLB từ video thật. Những việc này thuộc mốc sau.

**Dừng sau Mốc 0. Chỉ bắt đầu Mốc 1 khi người dùng nói “tiếp tục”.**
