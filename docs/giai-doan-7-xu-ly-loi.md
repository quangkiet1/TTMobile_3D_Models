# Giai đoạn 7 — Sửa luồng thất bại và kiểm tra bộ ảnh người dùng

Ngày 12/12/2026, Asia/Saigon. Giữ Flutter/Dart, Android host Java và Gradle Groovy theo trao đổi với người dùng; backend Python/FastAPI. Không chuyển toàn bộ app sang Java native và chưa thực hiện Giai đoạn 8.

## Đã sửa và cài lên TECNO

- Backend nhận diện thông báo không tìm được cặp ảnh khởi tạo, không có sparse model hoặc không đăng ký đủ camera. API trả `INSUFFICIENT_OVERLAP` cùng hướng dẫn chụp lại, không trả nguyên đường dẫn/log nội bộ cho trường hợp này. Lỗi khác vẫn giữ phân loại riêng.
- Với phiên cũ có lỗi pipeline chung, API có thể đọc report để giải thích rõ hơn. Không sửa database, status, thời gian hay ảnh của phiên cũ; report thiếu/hỏng thì giữ thông báo cũ. Có giới hạn kích thước report đọc khi GET.
- Flutter lưu `error.code` cùng phiên hiện tại và lịch sử; dữ liệu cũ thiếu trường vẫn đọc được. Màn hình phiên failed thêm **Cập nhật lý do từ máy chủ**: chỉ GET đúng scanId, không POST/gửi lại ảnh.
- Màn hình phiên và chi tiết lịch sử có **Chưa có mô hình 3D để mở**, chỉ dẫn quay về bộ ảnh, và mục mở rộng **Cách chụp bộ ảnh dễ dựng hơn**. Không hiển thị model của phiên khác thay cho failed.
- Hộp thoại đóng phiên đã kết thúc nói đúng rằng lịch sử, file model và bộ ảnh được giữ. Không coi đóng phiên là hủy tác vụ server còn chạy.
- Bộ ảnh ít hơn 30 ảnh nhưng đã đủ tối thiểu gửi sẽ có lời nhắc: đủ file chưa đảm bảo dựng được 3D. Đây là gợi ý, không tăng giới hạn cứng; bộ công khai 11 ảnh đã thành công vẫn có thể gửi.

File chính: `backend/diagnostics.py`, `backend/main.py`, `backend/worker.py`, `lib/models/scan_job.dart`, `lib/models/scan_history.dart`, `lib/widgets/scan_failure_help.dart`, ba màn hình tiến độ/lịch sử/kiểm tra ảnh, backend tests và `test/scan_failure_help_test.dart`.

## Thử cải thiện chính bộ 8 ảnh

Đã thử trên bản sao, không chỉnh ảnh gốc và không đổi cấu hình pipeline mặc định:

```powershell
& .\.venv3d\Scripts\python.exe -u tools\photogrammetry\diagnose_sparse.py --images local_data\backend\scans\c52724ec-d05b-4e09-b551-2a304167cc66\images --output-dir local_data\user_checks\20261212_camera\detail_sfm --max-side 1600 --threads 2
```

Lệnh được ghi để tái hiện, nhưng output directory đã tồn tại sẽ bị từ chối; dùng một thư mục output mới nếu chạy lại. Công cụ chỉ chẩn đoán sparse, không xuất/publish GLB hay sửa dữ liệu phiên server.

So với cấu hình trước 1280 px/4096 SIFT, lần thử dùng 1600 px, tối đa 8192 đặc trưng, affine shape, domain-size pooling và guided matching; tất cả trên CPU, hai luồng. Các tùy chọn được đối chiếu với `--help` của COLMAP portable đã ghim. Đây là các lựa chọn được [COLMAP FAQ](https://colmap.github.io/faq.html#increase-number-of-matches-sparse-3d-points) đề xuất khi cần tăng matches/điểm sparse.

Kết quả trong **27,438 giây**:

- Tìm thấy 7 cặp ảnh có matches được kiểm chứng; số keypoint mỗi ảnh từ 812 đến 3494.
- Mapper tạo **hai nhóm rời nhau, mỗi nhóm 3 camera**; nhóm tốt nhất **3/8**, thấp hơn yêu cầu **7/8** của pipeline hiện tại.
- Đọc model sparse cho thấy nhóm 0 gồm ảnh **2, 3, 4**, nhóm 1 gồm **5, 6, 7** theo thứ tự ảnh gốc. Ảnh **1 mặt trước không có cặp ghép được kiểm chứng** trong database; ảnh 8 có một cặp matches nhưng chưa đăng ký được camera trong model. Đây là bằng chứng trực tiếp của bộ 8 ảnh, không phải dữ liệu Sceaux.
- Peak RAM của bước trích đặc trưng được lấy mẫu khoảng 933 MiB. Không tiếp tục dense/mesh/texture vì đầu vào hình học chưa đủ; không tạo GLB hoặc gắn kết quả chẩn đoán vào một phiên thành công.
- Mọi SHA-256 ảnh trên backend vẫn khớp ảnh gốc trước thử. Model Sceaux cũ không bị thay.

Điều này chứng minh cấu hình mạnh hơn có tìm được một phần camera, nhưng chưa giải quyết được bộ ảnh hiện tại. Không khẳng định cứ tăng độ phân giải/đặc trưng là dựng được điện thoại đen bóng đang cầm xoay.

## Kiểm thử đã làm

- `flutter analyze`: **No issues found**, 45,9 giây.
- `flutter test`: **37/37 đạt**, khoảng 8 giây. Hai kiểm thử mới kiểm tra giữ error code sau serialize và hướng dẫn mở rộng trên màn hình nhỏ/chữ lớn. Warning JPEG ở fixture ảnh hỏng là có chủ đích.
- Backend: **29/29 đạt**, 13,44 giây. Bổ sung child-process failure thực sự cho các lỗi khởi tạo/thiếu camera/lỗi công cụ; kiểm tra không publish model, giữ ảnh; API giải thích phiên cũ mà không ghi lại database và fallback khi report hỏng. Lượt đầu chưa chạy được fixture do thiếu thư mục cha của basetemp; đã tạo thư mục cha và chạy lại suite đạt.
- Build APK debug arm64 thành công, 31,7 giây. Android host là `MainActivity.java`, ba file Gradle dùng Groovy. Flutter/toolchain vẫn báo cảnh báo Kotlin 2.4.10; không coi đây là binary hoàn toàn không Kotlin. Không thêm mã Kotlin vào project.
- Cài bằng `adb install -r` sau backup. So sánh settings, request hiện tại, manifest và từng hash ảnh trước/sau: **8 ảnh nguyên vẹn**, tổng 51.689.786 bytes. Không uninstall/clear storage.
- Trên TECNO: cập nhật lý do của scan `3cf142ed-fc62-4f54-bf6e-af7c1048de51` thành `INSUFFICIENT_OVERLAP`, giữ request `ebc4515d-49e7-45bf-beef-9a38727d6e27`; mở hướng dẫn và cuộn đọc được; chi tiết lịch sử lưu đúng lỗi; không có GLB cho failed.
- Mở lại GLB Sceaux từ lịch sử sau cập nhật, phát ready và hiện texture; nút phóng to, xoay, đặt lại phản hồi. Chỉ Sceaux có model cũ hợp lệ; không nhầm với kết quả từ bộ 8 ảnh của người dùng.
- API và một worker đã khởi động lại để nạp code; `/health` báo worker online. Lượt cập nhật lý do chỉ GET, số phiên server giữ nguyên (2 completed, 4 failed).

Backup trước cập nhật: `local_data/device_backups/20261212T162914830754Z/app_flutter.tar`, 177.374.208 bytes. Các ảnh và bằng chứng riêng ở `local_data/`/`build/`, được loại khỏi Git. Chi tiết [số liệu kiểm chứng](verification/giai-doan-7-xu-ly-loi.json).

Backup sau cập nhật và xác nhận lỗi: `local_data/device_backups/20261212T163615652327Z/app_flutter.tar`, 177.383.424 bytes, đã xác minh. Cuối lượt kiểm tra đã quay điện thoại về đúng phiên failed của bộ 8 ảnh người dùng; việc mở Sceaux ở trên chỉ là kiểm tra viewer không bị ảnh hưởng bởi cập nhật, không phải đầu ra của bộ 8 ảnh.

## Hướng giải quyết đề xuất cho người dùng

1. Mở phiên failed → **Cập nhật lý do từ máy chủ** → đọc **Cách chụp bộ ảnh dễ dựng hơn**. Việc này không dựng lại bộ ảnh.
2. Nếu vẫn chụp cùng vật thể, đặt cố định và bổ sung nhiều góc trung gian, nhưng phải giữ đúng bố trí của cả bộ; với bộ đã cầm xoay như hiện tại, **chụp một bộ mới thống nhất sẽ phù hợp hơn**. Giữ bản sao bộ cũ trước khi bắt đầu bộ mới.
3. Lần kiểm chứng kế tiếp nên chọn vật thể nhám/có hoa văn rõ. Chụp khoảng 50–70 ảnh ở 2–3 độ cao, bước nhỏ, nhiều phần chung; giữ cùng camera/zoom, ánh sáng và lấy nét. Tránh cầm vật thể xoay trên tay, kính/phản xạ/mặt trơn. Xem [hướng dẫn chụp](chup-anh-3d.md); các con số là gợi ý thực hành, không bảo đảm thành công.
4. Gửi bộ mới qua cùng app/API. Chỉ khi backend completed và GLB kiểm tra hợp lệ mới mở viewer, xoay/zoom, đối chiếu hình dạng và lưu lịch sử thành công.

Chưa có bằng chứng dựng thành công GLB từ 8 ảnh điện thoại hiện tại. Việc này cần bộ ảnh phù hợp hơn hoặc một nghiên cứu pipeline khác; không thể giải quyết chỉ ở viewer của Giai đoạn 7.
