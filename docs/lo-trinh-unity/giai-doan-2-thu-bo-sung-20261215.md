# Thử bổ sung Giai đoạn 2 ngày 15/12/2026

**FAIL — giữ nguyên bộ 8 ảnh, không tạo GLB thay thế.** Người dùng đã chọn tiếp tục kiểm thử Giai đoạn 3 độc lập bằng GLB đối chứng có nhãn, giữ Giai đoạn 2 FAIL.

COLMAP 4.2.1 CPU hỗ trợ ONNX Runtime, ALIKED và LightGlue. Đã kiểm tra tùy chọn trên binary cài thật, tải ba trọng số từ release chính thức COLMAP và kiểm tra SHA-256. Nguồn/mã băm trong `.tools/feature-models/provenance.json`. Mô hình chỉ tìm đặc trưng/tương ứng ảnh; không sinh ảnh hoặc hình học. Ảnh không được gửi ra ngoài.

| Phép thử trên vùng vật thể | Camera đăng ký trong một model | Điểm thưa | Thời gian | Kết quả |
| --- | --- | --- | --- | --- |
| SIFT + LightGlue, 2048px | 0/8 | 0 | 70,735 giây | Chỉ cặp 5–6 có 87 inlier, tăng từ 36; vẫn không khởi tạo camera |
| ALIKED + LightGlue, 1280px | 2/8: ảnh 5,8 | 30 | 75,891 giây | Tiêu cự trôi từ 850,47 xuống 334,11px, méo xuyên tâm 1,50; không chứng minh hình học đúng |
| ALIKED, incremental mapper, cố định nội tại từ EXIF | 3/8: ảnh 5,6,8 | 31 | 0,796 giây | Không đủ ngưỡng 7/8 |
| ALIKED, global mapper CPU, cố định nội tại | 4/8: ảnh 2,4,5,7 | **3** | 0,766 giây | Chỉ ba điểm: không đủ để dựng bề mặt vật thể |

Hai lượt mapper dùng lại kết quả ALIKED, không tính thời gian trích/ghép đặc trưng lần nữa. Sai số chiếu lại rất thấp của model global chỉ có ba điểm không phải bằng chứng chất lượng. Không cộng camera từ các model khác nhau để đạt ngưỡng. Một thành phần khác bị global mapper loại vì không còn track hợp lệ.

ALIKED có tám cặp vượt kiểm tra hình học: 5–6:59; 1–3:56; 4–7:44; 5–8:38; 6–8:25; 3–6:22; 2–4:21; 2–5:15. Hai mươi cặp còn lại không có inlier được giữ. Đồ thị ghép có nối toàn bộ ảnh nhưng chưa có đủ track nhiều góc nhất quán để dựng vật thể. Vật bóng/phản xạ và chuyển động tương đối nền vẫn là giới hạn của bộ hiện tại; ghép nhiều cặp hơn không tự khắc phục giới hạn này.

Đã thêm `tools/photogrammetry/diagnose_learned.py`: xác minh trọng số; sao chép SQLite từ nguồn chỉ đọc; chỉ xóa kết quả matching trên bản sao mới; giữ nguồn và không xuất GLB. Hai kiểm thử mới bảo vệ dữ liệu nguồn và từ chối ghi đè; **22 kiểm thử photogrammetry PASS** trong lượt này. 75 kiểm thử hồi quy ở báo cáo trước vẫn là kết quả của lượt trước, không cộng thành một lượt 97 tests.

ALIKED 1280px dùng đỉnh khoảng **4.756 MiB RAM**; chỉ chạy một luồng CPU. Không đổi mặc định backend sang nhánh này. Log, camera, ma trận cặp và hash gốc trong [JSON bằng chứng](../verification/stage2-learned-20261215.json), dữ liệu đầy đủ ở `local_data/test_runs/stage2_learned_20261215`.

Tham khảo kỹ thuật: [COLMAP feature extraction and matching](https://colmap.github.io/features.html). Tính năng và tên cờ đã đối chiếu lại bằng `--help` của bản 4.2.1 đang dùng.
