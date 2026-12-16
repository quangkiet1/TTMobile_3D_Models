# Kiểm thử Giai đoạn 2 với bộ 9 ảnh cốc sọc

**Kết quả 16/12/2026 — FAIL.** Đã kiểm thử đúng thư mục `mug_9_angles (1)` tại root dự án. Cả 9 PNG đều giải mã được, có kích thước gốc 128 × 128 px và không có EXIF camera. Tên tệp gồm các góc 000, 040, …, 320. Xác minh SHA-256 cả 9 tệp trước và sau lượt thử. Bản gốc giữ nguyên.

| Phép thử | Cặp ghép có inliers | Số camera lớn nhất |
| --- | --- | --- |
| Pipeline COLMAP/OpenMVS chuẩn | Dừng ở nhập ảnh vì cạnh ngắn dưới 320 px | Chưa đến bước ghép |
| COLMAP SIFT ở 128 × 128 | 0/36 | 0/9 |
| COLMAP SIFT ở 128 × 128 với ngưỡng phát hiện điểm thấp hơn | 0/36 | 0/9 |
| ALIKED + LightGlue ở 128 × 128 | 0/36 | 0/9 |
| SIFT trên bản sao nội suy 384 × 384 | 1/36, cặp 0°–320° có 26 inliers | 0/9 |

Hai cấu hình SIFT gốc phát hiện lần lượt 17–53 và 27–65 điểm trên mỗi ảnh. ALIKED phát hiện 2–14 điểm. Số điểm phát hiện chưa chuyển thành các cặp hợp lệ. Trong phép thử nội suy, COLMAP vẫn không giữ được cặp khởi tạo. Chưa đạt ngưỡng một mô hình có ít nhất 8/9 camera. Không chạy dense OpenMVS và không sinh GLB để đưa vào Unity. Không dùng credits trong lượt này.

Thư mục bằng chứng là `local_data/test_runs/mug_striped_20261216_221944/`. Các tệp `source-hashes.json`, `baseline/report.json`, `native-sift/result.json`, `native-sift-more-features/result.json`, `native-aliked-lightglue/result.json` và `upsampled-sift-audit/sfm_audit.json` ghi chi tiết. Lượt này chỉ thử trên máy tính, tách khỏi bộ cốc trắng trên TECNO.

Đầu vào cho lượt COLMAP tiếp theo cần ảnh nguồn có độ phân giải thực cao hơn, cùng vật thể đứng yên và nhiều chi tiết chung ở các góc liền kề. Bản nội suy đã được thử và không giải quyết bước ghép camera. Giai đoạn 3 cho vật thể này cần GLB do chính bộ ảnh tạo ra.
