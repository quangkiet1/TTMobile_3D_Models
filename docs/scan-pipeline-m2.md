# Mốc 2 — App video kết nối PC LAN, kiểm thử với MOCK

Ngày 17/12/2026. Nhánh `feature/scan-pipeline`, nền `85a343f` (Mốc 1).

**PASS trong phạm vi truyền nhận với server MOCK trên TECNO CM5. Chưa dựng mô hình từ video thật.** GLB mẫu Box do Cesium cung cấp (CC BY 4.0) luôn mang nhãn MOCK, không phải kết quả quét vật thể.

## Đã làm và cách tích hợp

Từ **Thư viện 3D**, bấm biểu tượng video có nhãn **Scan từ video (MOCK)** ở góc phải:

1. Nhập **IP PC** và **cổng**, bấm **Kiểm tra và lưu**. App kiểm tra `/health`, lưu cấu hình, không gắn IP PC cố định trong mã. Chấp nhận IPv4 private; loopback chỉ hữu ích cho kiểm thử/emulator. Mốc 2 yêu cầu backend báo `pipelineMode=mock`, từ chối server real trước upload.
2. **Quay video** mở camera hệ thống qua `image_picker`; **Chọn video** mở Android Storage Access Framework qua Java. Chỉ một video; không đưa luồng nhiều ảnh/Meshy vào giao diện này.
3. Java `MediaMetadataRetriever` đọc thời lượng/kích thước trước gửi. App hiển thị tên video gốc, thời lượng và dung lượng; lưu bản sao/draft trong vùng riêng của app.
4. **Gửi video (MOCK)** sử dụng Dio và controller hiện có. Danh tính request được lưu trước POST, có Idempotency-Key và lookup phục hồi; polling mặc định 3 giây. Upload/download dùng tiến độ byte thực; PC đang xử lý hiển thị trạng thái/bước, không tạo phần trăm giả.
5. Job completed thì tự tải GLB, kiểm tra header/cấu trúc, bytes và SHA-256; bỏ tệp `.part` khi lỗi. GLB mock có thể không có texture vì Box dùng màu vật liệu; validator textured của luồng real được giữ riêng.
6. `ScanLibraryBridge` đưa file đã kiểm tra vào `LibraryStore.importFile`, rồi cung cấp `LibraryModel` cho **LibraryViewerScreen hiện có**. Bấm **Mở GLB mẫu MOCK** để xem. Không sửa/refactor `lib/library/viewer_screen.dart` hoặc `lib/services/local_model_server.dart`, không đổi package viewer.

Mô hình thư viện lưu thêm `mock` và `sourceJobId`. Nhãn `MOCK ·` được giữ khi đổi tên. Bridge đối chiếu job ID để mở lại/tải lại không nhập trùng. Chọn video mới sau job hoàn tất đóng thông tin job cũ, giữ GLB cũ trong thư viện; không hiển thị kết quả cũ như kết quả của video mới.

Phiên video mới ở **`app_flutter/video_scan_transfer/`**; dữ liệu scan lịch sử trong `scan_transfer/` được giữ. Thư viện hiện có vẫn hoạt động khi không có PC/Internet.

## Công nghệ/phiên bản

Không thêm package, không chạy pub upgrade. Dùng phiên bản khóa hiện có: Flutter **3.50.1**, Dart **3.14.0**, Dio **5.11.1**, image_picker **1.2.4**, path_provider **2.1.6**, crypto **3.0.8**, material_ui **1.13.0**. Viewer vẫn là model_viewer_plus **1.10.0** + webview_flutter **4.14.1**, không phải flutter_scene.

Backend dùng nguyên FastAPI/SQLite/worker MOCK của Mốc 1. Cầu nối Android thêm bằng **Java**, không thêm mã Kotlin. Android cho phép HTTP để kết nối IP LAN do người dùng nhập; client của luồng mới giới hạn private IPv4, không theo redirect. Viewer vẫn chỉ điều hướng tới origin loopback của chính nó.

## File tạo/sửa

| File | Vai trò |
| --- | --- |
| `lib/screens/video_scan_screen.dart` (mới) | Cấu hình PC, quay/chọn video, xem lại metadata, theo dõi job, retry, mở GLB |
| `lib/services/scan_library_bridge.dart` (mới) | Xác minh bản tải, đưa vào thư viện, tránh trùng theo job |
| `lib/library/library_screen.dart` | Lối vào video, phân biệt mô hình MOCK và bản nhập |
| `lib/library/library_store.dart` | Metadata mock/sourceJobId, giữ nhãn khi rename, tương thích dữ liệu cũ |
| `lib/models/scan_job.dart`, `video_input.dart` | Lưu nhãn mock và metadata video qua restart; không coi zero-frame mock là real success |
| `lib/services/api/scan_api.dart` | Kiểm tra LAN/mode, nhận job mock và xác thực GLB mẫu |
| `lib/services/scan_transfer_controller.dart` | Auto download video, phục hồi, sửa lỗi đua token lúc retry, thông báo phù hợp video |
| `lib/services/storage/scan_transfer_store.dart` | Namespace riêng, lưu metadata video, bỏ IP debug mặc định |
| Java `MainActivity.java` | SAF chọn video, đọc metadata; giữ nhập GLB sẵn có |
| `android/app/src/main/res/xml/network_security_config.xml` | HTTP PC LAN với kiểm tra địa chỉ ở client |
| `test/video_scan_test.dart` (mới) | Bảy ca video/mode/mock/dedupe/mất mạng/phục hồi và UI |
| `test/backend_connection_test.dart` | Kiểm tra lần đầu chưa có IP hard-code, cấu hình đã lưu vẫn ưu tiên |
| `test/library_screen_test.dart` | Chờ I/O có giới hạn phù hợp khi chạy đồng thời trên Windows |
| `tools/testing/library_phone.py` | Chọn field theo hint, không tái dùng XML cũ khi UI dump lỗi |
| README và báo cáo này | Hướng dẫn dùng, bằng chứng và giới hạn |

## Kiểm thử đã thực hiện

Thiết bị **TECNO CM5**, serial `138412552J008284`, Android 16/API 36. Đây là máy thật, không phải emulator.

PC Wi-Fi lúc thử: **192.168.2.21:8012**; TECNO: **192.168.2.8**. IP này là số liệu đợt thử, không phải IP được gắn trong app. Log HTTP trên PC ghi địa chỉ TECNO. `adb reverse --list` trống; ADB chỉ điều khiển/sao lưu/cài APK, không mang lưu lượng upload.

Clip thử **`CMP177_M2_MOCK_video.mp4`**, tổng hợp, 2 giây, 320×320, **2163 byte**. SHA-256 `75bf43144572240159ce006e1ec300fa4101912f755d8c31f01cced5dc61d75a`. Clip này chỉ thử truyền nhận, không đủ góc để photogrammetry. Cả hai video nguồn trên backend giữ nguyên hash.

| Phép kiểm tra | Kết quả / bằng chứng local |
| --- | --- |
| flutter analyze trên mã bàn giao | PASS, không issue; `analyze-handoff.log` |
| Toàn bộ Flutter tests | **PASS 79/79**; `tests-handoff.log` |
| Bảy ca video mới sau sửa phục hồi tên | PASS 7/7; `video-tests-delivery.log` |
| Build APK debug ARM64, cài đè | PASS; `build-handoff.log`, hash đã cài khớp bản build |
| IP/cổng, health, lưu cấu hình | PASS qua Wi-Fi thật; `lan-connected.png` |
| Chọn một video; tên gốc/duration/size | PASS; `second-job.png`, `new-selection-clears-old-result.png` |
| Mở camera rồi hủy | PASS, camera hệ thống `com.transsion.camera/...VideoCamera`; không ghi hình |
| Upload và queued khi chưa có worker | PASS; `job-queued.png` |
| Force-stop, mở lại lúc queued | PASS, giữ job `45c0cc17-6109-4222-bcdb-2c7f711f1cbc`; `queued-after-restart.png` |
| Tắt Wi-Fi, PC hoàn tất job, nối lại | PASS, app hiện retry cùng job rồi tự tải/lưu; `wifi-off.png`, `wifi-recovery.json`, `after-wifi-restored.png` |
| Server tắt khi job thứ hai queued | PASS, hiện lỗi kết nối và giữ job; `server-off.png` |
| Restart API/worker và mở lại app | PASS, job `846160a1-2538-4a40-b89a-3c4af5b2d28f` hoàn tất; `result-after-restart.png` |
| Tải GLB vào thư viện và mở viewer | PASS, Box 1664 byte/12 tam giác; `mock-viewer.png`, `library-with-mock.png` |
| Không nhân đôi job/import sau retry/restart | PASS, đúng 2 job do hai lần gửi chủ động, đúng 2 mục MOCK; `verified-jobs.json`, `library-after.json` |
| Chọn video mới không gắn kết quả cũ | PASS, job/kết quả cũ không còn trên màn hình chọn; GLB vẫn trong thư viện |
| Không có Internet, cold restart, mở GLB mock | PASS; Android báo không còn default network; `offline-network.txt`, `offline-mock.png` |
| Mô hình sói cũ vẫn mở ngoại tuyến | PASS, quan sát mesh/texture; `offline-old-wolf.png` |
| Job failed, download hỏng, mất phản hồi POST | PASS bằng kiểm thử controller/API; không fallback thành mẫu thành công |
| Server real trong Mốc 2 | PASS, client từ chối trước upload bằng kiểm thử |
| Bảo toàn dữ liệu người dùng | **52 tệp** ngoài runtime Flutter giữ nguyên hash; `phone-before-hashes.json`, `phone-after-hashes.json` |

Bằng chứng ở **`local_data/test_runs/scan_pipeline_m2/`**, không commit log/video/GLB/cache. Đã sao lưu trước cài: `phone-before.tar`, **190.969.344 byte**. Không uninstall/clear data, không sửa/xóa ảnh hay mô hình cũ. Mạng và chế độ giữ sáng đã phục hồi: Wi-Fi 1, mobile data 1, airplane mode 0, stay-awake 0.

Đã sửa trong quá trình kiểm thử: mở khóa controller quá sớm trong lúc ghi lịch sử làm token retry bị xóa; tên XFile cache thay tên người dùng chọn; thông tin job hoàn tất che video mới; tên vật thể không khôi phục ở field; ngoại lệ IOException khi release MediaMetadataRetriever với SDK hiện tại. Các lượt lỗi cũ giữ local để đối chiếu.

## APK và cách thử lại

APK debug ARM64: **`build/app/outputs/flutter-apk/app-debug.apk`**, **133.475.865 byte**. SHA-256 **`6205e53fad6011b5ce57d33e965cccd690114bede750f703155248c4e719a080`**. Đã cài đúng bản này trên TECNO.

1. Mở **Thư viện 3D → Scan từ video (MOCK)**.
2. Chạy API/worker theo [Mốc 1](scan-pipeline-m1.md), hoặc dùng phiên thử đang chạy trên PC. Cả API và worker phải dùng cùng `SCAN_DATA_DIR`, `SCAN_PIPELINE_MODE=mock`.
3. Nhập IPv4 Wi-Fi hiện tại của PC và cổng API; **Kiểm tra và lưu**. Không nhập localhost trên điện thoại nếu đang dùng LAN.
4. Chọn video từ Downloads hoặc quay video mới. Xem lại tên/thời lượng/dung lượng, nhập tên vật thể, bấm **Gửi video (MOCK)**.
5. Chờ job, app tự tải/lưu; bấm **Mở GLB mẫu MOCK**. Quay về thư viện để mở lại khi tắt mạng.

Trong đợt bàn giao, API + một worker MOCK được giữ chạy tại cổng **8012**, data directory **`local_data/test_runs/scan_pipeline_m2/server_data`** để có thể thử ngay. Không chạy thêm bản server cùng cổng hoặc thêm worker cùng directory. IP có thể đổi khi đổi Wi-Fi/DHCP; khi đó nhập lại IP trên app. Trạng thái/PID dịch vụ thử được ghi local ở `runtime.json`. Không sửa firewall hệ thống trong đợt thử này.

Lệnh kiểm thử:

```powershell
flutter analyze
flutter test --concurrency 2
flutter build apk --debug --target-platform android-arm64
```

## Giới hạn và mốc tiếp theo

Chưa có kết quả scan thật; mọi GLB từ backend Mốc 2 là mẫu có nhãn. Chưa quay/lưu/upload clip mới từ camera trên máy thật: đã xác nhận mở camera và hủy, còn vòng truyền nhận dùng chọn file MP4 tổng hợp. Chưa stress-test video 250 MiB, release build, nhiều codec hoặc máy Android khác. Đọc metadata/codec phụ thuộc Android; giới hạn/chất lượng dựng hình vẫn cần kiểm tra phía PC.

Mốc 3 dự kiến hoàn thiện tiền xử lý FFmpeg thật: chọn khoảng 30–50 frame (mặc định 40, trần 80), cạnh dài ≤1600 px, kiểm tra độ rõ/chuyển động/chồng lấp và ghi báo cáo. Thành công ở trích frame chưa phải thành công dựng mô hình. Dựng geometry/texture thật thuộc Mốc 4.

**Dừng sau commit Mốc 2, chờ người dùng duyệt trước khi làm Mốc 3.**
