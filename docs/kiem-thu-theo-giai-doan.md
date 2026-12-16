# Workflow kiểm thử từng giai đoạn

Áp dụng từ 15/12/2026 theo yêu cầu người dùng.

**Trọng tâm hiện tại (16/12): quay lại khảo sát Giai đoạn 2 sau khi Giai đoạn 3 đã PASS độc lập.** [Khảo sát khả thi](lo-trinh-unity/khao-sat-kha-thi-giai-doan-2-20261216.md); chưa có thí nghiệm dựng mới trong lượt khảo sát, trạng thái nghiệm thu Giai đoạn 2 giữ FAIL.

1. Chốt tiêu chí và dữ liệu của giai đoạn trước khi chạy.
2. Chạy các kiểm thử tương ứng, lưu log và bằng chứng.
3. Nếu sai kết quả mong đợi: ghi **FAIL**, sửa nguyên nhân, chạy lại ca lỗi và kiểm tra hồi quy liên quan. Giữ bằng chứng lượt lỗi.
4. Khi toàn bộ tiêu chí bắt buộc có bằng chứng đạt: ghi **PASS**.
5. Nếu thiếu thiết bị/dữ liệu hoặc có giới hạn chưa thể khắc phục: ghi rõ điều kiện còn thiếu, không đổi tiêu chí hoặc giả kết quả để PASS.

Ca thử lỗi đầu vào có thể PASS nếu ứng dụng từ chối và báo lỗi đúng như mong đợi. PASS của một giai đoạn không thay cho nghiệm thu các giai đoạn khác.

| Giai đoạn theo lộ trình Unity | Trạng thái lượt kiểm thử lại | Bằng chứng/điều kiện |
| --- | --- | --- |
| 1 — App Flutter mở trên Android, hai nút trang chủ | **PASS** | [Báo cáo 15/12](lo-trinh-unity/kiem-thu-lai-giai-doan-1-20261215.md), [JSON](verification/retest-giai-doan-1-20261215.json) |
| 2 — GLB thật từ dữ liệu người dùng | **FAIL tại SfM với 8 ảnh hiện có** | Đã sửa DLL/PATH và mất EXIF; ALIKED/LightGlue + global mapper lớn nhất 4/8 camera nhưng chỉ 3 điểm. [Báo cáo bổ sung](lo-trinh-unity/giai-doan-2-thu-bo-sung-20261215.md) |
| 3 — Unity tải/xoay/zoom đúng GLB trên Android | **PASS độc lập trên TECNO với đối chứng** | [Báo cáo](lo-trinh-unity/giai-doan-3.md): A/B đúng scan/hash, xoay/zoom/reset, 5 lần mở lại, lifecycle, lỗi file và giữ nguyên dữ liệu. Giai đoạn 2 vẫn FAIL |
| 4 — Camera và thư viện | Chưa bắt đầu lượt kiểm thử lại | Cần thử riêng hai nhánh, quyền và lưu/khôi phục dữ liệu |
| 5 — FastAPI và worker | Chưa bắt đầu lượt kiểm thử lại | Cần kiểm tra API đúng endpoint, hàng đợi, dữ liệu và lỗi |
| 6 — Workflow tới đúng model trong Unity | Chưa bắt đầu lượt kiểm thử lại | Cần phiên hoàn thành thực và đúng GLB theo scan |
| 7 — Hoàn thiện, lịch sử, chất lượng, tài liệu | Chưa bắt đầu lượt kiểm thử lại | Cần nghiệm thu các điều kiện còn thiếu và kiểm tra tổng hợp |
