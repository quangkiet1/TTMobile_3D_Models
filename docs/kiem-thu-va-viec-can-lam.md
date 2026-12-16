# Kết quả kiểm thử và việc cần làm

**Cập nhật gói 16/12:** đã dùng renderer `model_viewer_plus 1.10.0`, thêm EXIF camera (`exif 3.3.0`) và xuất GLB (`share_plus 13.3.1`). 63/63 Flutter tests, analyze, 9/9 kiểm tra APK và các ca native TECNO được chọn đạt; 8 ảnh/13 file lịch sử không đổi. [Báo cáo và giới hạn phép thử](lo-trinh-unity/danh-gia-pubdev-20261216.md) · [JSON](verification/pubdev-packages-20261216.json). Chưa thử giao tệp thật cho ứng dụng nhận; chưa chạy lại toàn bộ pipeline backend/Unity trên APK mới.

**Ưu tiên theo yêu cầu mới 16/12: trở lại Giai đoạn 2.** Đã [khảo sát các hướng khả thi](lo-trinh-unity/khao-sat-kha-thi-giai-doan-2-20261216.md); phần thử nghiệm tiếp theo trên 8 ảnh và đánh giá MASt3R chưa chạy. `model_viewer_plus` đã có trong project, thuộc phần hiển thị GLB.

Cập nhật 15/12/2026. **Giai đoạn 1 PASS; Giai đoạn 2 FAIL; Giai đoạn 3 PASS độc lập với hai GLB đối chứng có nhãn.** Các giai đoạn 4–7 chưa chạy lại trong workflow hiện tại.

[Hướng dẫn tự chạy](huong-dan-chay-va-test.md) · [Báo cáo công nghệ/cách sửa/bằng chứng](lo-trinh-unity/giai-doan-3.md) · [JSON kết quả](verification/retest-giai-doan-3-20261215.json).

## Phiếu kiểm thử đã chốt

| ID | Ca thử | Kết quả ngày 15/12 |
| --- | --- | --- |
| U01 | Flutter → Unity, đúng tên/nhãn/texture | PASS trên TECNO, hai GLB Sceaux |
| U02 | Xoay một ngón | PASS, ảnh vùng model thay đổi |
| U03 | Pinch hai chiều và reset | PASS, zoom 4,52 lần diện tích; thu về 1,00; reset sai khác pixel 0 |
| U04 | Back → mở lại 5 lần | PASS trên APK cuối; Flutter PID giữ nguyên |
| U05 | Hai scan/file/hash khác nhau | PASS; hai lần dựng cùng Sceaux, không phải hai vật thể riêng |
| U06 | File thiếu, sai hash, phục hồi và mở lại | PASS trên bản sao đối chứng; hash gốc khôi phục đúng |
| U07 | Home → launcher và ngang/dọc | PASS sau sửa viewport; PID Unity/Flutter giữ nguyên khi resume; tùy chọn xoay hệ thống được khôi phục |
| U08 | Mở GLB cục bộ khi app báo chưa kết nối backend | PASS; không tạo scan/API upload trong lượt viewer |
| U09 | Native log/texture/RAM | PASS trong vòng thử ngắn; không thấy fatal/load error/shader tím; có năm snapshot PSS |
| D01 | Backup → install-r → so dữ liệu | PASS: 8 ảnh/draft và 10 file lịch sử cũ không đổi |
| S01 | Python | 77/77 PASS |
| S02 | Flutter/analyze | 55/55 PASS; No issues found |
| S03 | Java file validation | 7/7 PASS |
| S04 | Unity EditMode/export/APK | 6/6, 18/18 và 9/9 PASS |
| C01 | Khởi động/recover backend USB sau APK Unity | Chưa chạy lại trên thiết bị trong lượt này; có unit tests kết nối |
| C02 | Rút/cắm USB và khôi phục reverse | Chưa chạy lại trên APK Unity |
| P01 | Camera/thư viện/quyền/lưu khôi phục ảnh | Thuộc lượt kiểm thử lại Giai đoạn 4, chưa chốt |
| P02 | Dựng được vật thể thật từ 8 ảnh | FAIL tại SfM; global model tối đa 4 camera nhưng chỉ 3 điểm; không có GLB vật thể |

## Đã hoàn tất Giai đoạn 3

- [x] Cài/license/toolchain Unity, resolve/compile và XML EditMode.
- [x] Export và build host Flutter với Unity thật; kiểm tra manifest/native data/không GLB đóng sẵn.
- [x] Sửa canonical path và bố cục ngang, chạy lại ca lỗi.
- [x] Kiểm tra U01–U09/D01 trong phạm vi đối chứng trên TECNO.
- [x] Giữ nguyên 8 ảnh và các phiên thất bại; lưu log lượt lỗi lẫn lượt đạt.
- [x] Ghi báo cáo công nghệ, cách xử lý, bằng chứng và file hướng dẫn.

## Việc cần làm tiếp theo

- [ ] Giai đoạn 2: chỉ nghiệm thu khi có hình dạng/màu vật thể thật đạt; giữ bộ 8 ảnh hiện có, không hạ ngưỡng hoặc tạo model giả.
- [ ] Giai đoạn 4: kiểm thử lại hai nhánh camera/thư viện, giới hạn 9 ảnh, quyền, xóa/chọn lại, khôi phục sau mở app.
- [ ] Giai đoạn 5: kiểm thử API/worker, hàng đợi, lỗi đầu vào, idempotency và tự kết nối USB thực trên APK cuối.
- [ ] Giai đoạn 6: upload → dựng → tải → kiểm tra hash → đúng GLB trong Unity; không dùng bản fixture cục bộ để thay nghiệm thu luồng này.
- [ ] Giai đoạn 7: hoàn thiện lịch sử/lỗi, tối ưu UI hướng model, hiệu năng dài hạn, release và kiểm tra thêm thiết bị.

PASS Giai đoạn 3 xác nhận viewer ở phạm vi đã thử. Nó không chứng minh chất lượng model người dùng, độ kín bề mặt, mọi đặc tả glTF hoặc toàn bộ đồ án đã xong.
