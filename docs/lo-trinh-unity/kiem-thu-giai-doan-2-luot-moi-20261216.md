# Kiểm thử lại Giai đoạn 2 ngày 16/12/2026

**Giai đoạn 2 chưa nghiệm thu trên vật thể của người dùng.** Pipeline COLMAP/OpenMVS vẫn FAIL với đúng 8 ảnh gốc. Bộ đối chứng công khai 9 ảnh đã dựng GLB mới. Luồng Meshy chạy đầu cuối qua USB trên TECNO với nhà cung cấp mô phỏng, chưa xác nhận tạo GLB thật và dùng 0 credits.

| Ca kiểm thử | Kết quả lượt này |
| --- | --- |
| 8 ảnh gốc, COLMAP CPU mặc định, cạnh dài 1280 px, 2 luồng | **FAIL** tại `03_sparse` sau 14,14 giây. 0/8 camera được giữ trong mô hình, yêu cầu 7/8. Không sinh GLB |
| Đối chứng 9 ảnh công khai Sceaux | **PASS kỹ thuật**. COLMAP ghép 9/9 camera, 4.587 điểm sparse. OpenMVS dựng GLB 5.301.204 byte, 99.892 tam giác trong 204,844 giây |
| Xác minh GLB đối chứng mới | **PASS**. Khronos glTF Validator báo 0 lỗi và 0 cảnh báo. Chrome độc lập hiển thị mô hình có texture. Mô hình thể hiện mặt tiền và các góc quan sát được |
| Meshy mock trên TECNO qua ADB reverse | **PASS**. Dio gửi 4 ảnh, backend xác nhận hash theo thứ tự 3 → 1 → 4 → 2. Flutter ghi nhận tiến độ 0 → 58 → 99 → 100%, tự tải và lưu đúng GLB mới, hash khớp backend |
| Hồi quy | **100/100 Python** gồm backend, photogrammetry và công cụ dev. **66/66 Flutter** |
| Toàn vẹn dữ liệu | **PASS**. Khôi phục đúng APK đã cài trước thử nghiệm. 24 tệp ảnh/bản nháp/lịch sử trên TECNO và 8 ảnh gốc trên máy giữ nguyên SHA-256 |
| Meshy thật | **Chưa chạy**. Môi trường thử chưa có API key hoạt động hoặc xác nhận được phép dùng credits |

Lượt COLMAP mặc định tìm được 7 cặp có inliers và một ảnh cô lập. Cặp ảnh 5–6 có 104 inliers trong lượt này. Các ID ảnh COLMAP có thể khác số thứ tự ảnh. Số trên bảng dùng tên tệp đã chuẩn bị để ánh xạ. Các cặp khớp điểm chưa dẫn tới một mô hình camera hợp lệ. Lượt nghiên cứu cấu hình khác đã từng giữ được 4 camera với 3 điểm sparse. [Báo cáo phân tích trước](giai-doan-2-thu-bo-sung-20261215.md)

Chương trình Android thử nghiệm chạy trên APK riêng và thư mục app riêng theo từng lượt. Backend chỉ nhận ảnh công khai Sceaux qua USB. Máy chủ mock trả đúng tệp GLB vừa được dựng bởi COLMAP/OpenMVS để xác minh chuỗi tải. Lượt đầu bộ đọc kết quả ADB kiểm tra tệp trước khi có JSON. Sau khi chuyển sang ghi tệp tạm rồi đổi tên và chờ JSON hợp lệ, chạy lại đạt. Lượt cuối khôi phục APK chính, gỡ tuyến USB thử nghiệm và kiểm tra lại hash toàn bộ tệp đã sao lưu.

Bằng chứng nằm tại `local_data/test_runs/stage2_recheck_20261216_131850/`. Dùng `user8-default/report.json` và `user8-audit/sfm_audit.json` để xem ca 8 ảnh, `public9-new/report.json` cho lượt dựng công khai, `public9-rendered.png` để xem ảnh chụp trình xem, `android-usb-retry/result.json` cho kết quả TECNO. `python.xml` và `flutter.jsonl` lưu kết quả từng ca hồi quy.

Để chạy Meshy thật, cấu hình key ở môi trường backend, xác nhận ngân sách cho một lượt và chọn tối đa 4 ảnh phù hợp. Sau đó đối chiếu hình dạng và texture của GLB do Meshy tạo với ảnh gốc, rồi mở tệp đó bằng Unity. [Cách cấu hình backend](giai-doan-2-meshy-v2.md)
