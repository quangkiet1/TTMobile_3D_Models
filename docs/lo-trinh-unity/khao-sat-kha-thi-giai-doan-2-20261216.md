# Khảo sát khả thi Giai đoạn 2 sau khi hoàn thành viewer

Ngày 16/12/2026. Phạm vi: đối chiếu code/log sẵn có và tài liệu gốc; **chưa chạy thí nghiệm dựng mới trong lượt khảo sát này**. Giai đoạn 3 đã PASS độc lập với đối chứng trên TECNO; Giai đoạn 2 của bộ 8 ảnh vẫn **FAIL**. Giữ giới hạn tối đa 9 ảnh thủ công, chưa yêu cầu người dùng chụp thêm hoặc cung cấp video.

## 1. `model_viewer_plus` giải quyết phần nào?

Theo [pub.dev](https://pub.dev/packages/model_viewer_plus), gói dùng WebView và thành phần `<model-viewer>` để hiển thị GLB/glTF. Project đã khai báo `model_viewer_plus: ^1.10.0` tại `pubspec.yaml`; `LocalModelServer` tải asset `packages/model_viewer_plus/assets/model-viewer.min.js` để phục vụ trình xem WebView cục bộ. Đây là cách dùng bộ dựng hình của package, không phải dùng trực tiếp widget `ModelViewer`.

| Thành phần | Trách nhiệm thực tế |
| --- | --- |
| Flutter/camera/image_picker | Chụp/chọn ảnh hoặc một video, lưu draft và gửi dữ liệu |
| Python/FastAPI + worker | Nhận dữ liệu, chọn frames, điều phối dựng và báo lỗi |
| COLMAP hoặc bộ ước lượng camera khác | Tìm tương ứng, vị trí/hướng camera và hình học thưa |
| OpenMVS | Từ camera/ảnh phù hợp tạo dense, mesh và texture |
| Unity hoặc `model_viewer_plus` | Hiển thị GLB đã dựng được |

Các package Flutter giúp hoàn thiện đầu vào và trình xem. Cần có GLB hợp lệ trước khi dùng viewer để xem kết quả của vật thể. Unity vẫn là viewer chính theo lộ trình đã kiểm thử; nhánh WebView có nút mở riêng.

## 2. Bằng chứng xác định điểm nghẽn

Các kết quả sau là phép thử ngày 15/12, được đọc lại trong khảo sát này:

| Dữ liệu/phương pháp | Camera trong một model | Điểm thưa | Ý nghĩa |
| --- | --- | --- | --- |
| 8 ảnh, SIFT + EXIF đã sửa | 0/8 | Không có model | Chưa qua SfM |
| 8 ảnh, DSP-SIFT/guided, toàn ảnh | Hai model riêng, mỗi model 3 camera | 87 và 63 | Không được cộng hai model thành 6 camera; nền có thể chi phối |
| 8 ảnh, SIFT + LightGlue, mask vật thể | 0/8 | Không có model | Cặp 5–6 tăng 36 → 87 inlier nhưng chưa đủ camera |
| 8 ảnh, ALIKED + LightGlue, mask | 2/8 | 30 | Nội tại bị trôi mạnh; không chứng minh hình học đúng |
| ALIKED, cố định nội tại theo EXIF, incremental | 3/8 | 31 | Ảnh 5,6,8; dưới cổng hiện tại 7/8 |
| ALIKED, cố định nội tại, global mapper | 4/8 | **3** | Không đủ ràng buộc để dựng bề mặt vật thể |
| 9 ảnh Sceaux công khai, COLMAP/OpenMVS CPU | 9/9 | 4.596 | Có GLB texture mới, 99.936 tam giác; đối chứng công cụ chạy được |

Nguồn: [lượt sửa DLL/EXIF và đối chứng](kiem-thu-lai-giai-doan-2-20261215.md), [ALIKED/LightGlue](giai-doan-2-thu-bo-sung-20261215.md), [JSON phép thử](../verification/stage2-learned-20261215.json).

Bộ điện thoại đen bóng gồm nhiều góc chỉ nhìn cạnh mỏng hoặc mặt khác nhau. Phản chiếu thay đổi, vật được cầm xoay so với nền laptop/bàn. Phân tích cũ cho thấy nhiều tương ứng thuộc nền; mask làm mất phần lớn liên kết đó. Một số vùng mềm/nhiễu, nhưng chưa có căn cứ quy mọi lỗi cho ảnh mờ. [Phân tích 28 cặp và từng ảnh](phan-tich-8-anh-va-phuong-an-9-anh-video.md).

Kết luận được bằng chứng ủng hộ: chưa có đủ tương ứng nhất quán trên chính vật thể để xác định camera/hình học. Không phải lỗi viewer. Mặt khác, các phép thử chưa chứng minh tuyệt đối rằng mọi thuật toán đều thất bại với bộ này.

[COLMAP Tutorial](https://colmap.github.io/tutorial.html) khuyến nghị texture, ánh sáng ổn định, tránh phản xạ và giữ vùng chung giữa ảnh. [OpenMVS Usage](https://github.com/cdcseacave/openMVS/wiki/Usage) mô tả đầu vào gồm camera, điểm thưa và ảnh đã khử méo; có thể nhận kết quả từ bộ SfM khác. Vì vậy có thể khảo sát thay bước ước lượng camera mà vẫn giữ OpenMVS ở bước dựng bề mặt.

## 3. Các hướng khả thi và điều kiện

| Hướng | Đánh giá | Thứ tự đề xuất |
| --- | --- | --- |
| Tinh chỉnh mask trên đúng 8 ảnh + kiểm tra lại tracks | Còn một giả thuyết đáng kiểm chứng: mask hiện là polygon gần đúng có biên dư, chưa phải segmentation chuẩn. Mask tốt hơn cũng có thể làm giảm matches nếu vật thiếu texture | Thử có giới hạn trên dữ liệu hiện có |
| MASt3R để tìm tương ứng/ước lượng hình học từ ảnh | Một giả thuyết thuật toán mới, khác SIFT/ALIKED đã thử; cần kiểm tra camera và điểm trên vật, rồi mới chuyển OpenMVS | Thử tách biệt, sau khi kiểm tra tài nguyên |
| VGGT để dự đoán camera/depth/tracks, xuất COLMAP | Có đường tích hợp về OpenMVS qua định dạng camera; chưa benchmark CPU/RAM/Windows của project | Nhánh khảo sát sau, không mặc định thay pipeline |
| Một video thật quanh vật đứng yên | Bổ sung góc trung gian thật, thuận lợi hơn cho nối tracks; người dùng chỉ quay một lần | Hướng sản phẩm nên ưu tiên khi người dùng có dữ liệu này |
| Một bộ thủ công tối đa 9 góc trên vật dễ | Có thể kiểm chứng với vật nhám/có hoa văn, không bảo đảm cho mọi vật hoặc mọi mặt | Phương án kiểm chứng tùy chọn trong tương lai |

Đây là xếp hạng kỹ thuật, chưa phải xác suất thành công đã đo. Tăng tham số, đổi matcher hoặc tăng số frames không tự tạo ra thông tin bề mặt bị che.

### Thử tiếp với đúng 8 ảnh hiện có

1. Tạo mask vật thể sát hơn, loại riêng tay/nền; kiểm tra overlay ở cả 8 góc, giữ nguyên ảnh gốc và hệ tọa độ. Mask vùng đen loại keypoint theo [COLMAP FAQ](https://colmap.github.io/faq.html#mask-image-regions).
2. So sánh với baseline đã lưu, chỉ thay một yếu tố mỗi lượt. Giữ giới hạn CPU, output mới, hash và cấu hình đầy đủ. Không chạy lại vô hạn cấu hình đã thất bại.
3. Đánh giá tracks có thật trên vật: phân bố trên bề mặt, xuất hiện qua nhiều góc, camera không suy biến và nội tại hợp lý. EXIF tiêu cự là giá trị khởi tạo gần đúng, chưa thay được hiệu chuẩn camera.
4. Nếu vẫn không đủ, thử MASt3R CPU theo từng cặp/batch nhỏ trong môi trường riêng. Trước hết thử một cặp để đo RAM/thời gian; chỉ mở rộng khi khả thi. Không sửa môi trường backend đang chạy chỉ để cài thử mô hình nghiên cứu.
5. Chỉ đưa model camera qua OpenMVS nếu vượt cổng hình học. Nếu camera chỉ nối được nền hoặc model chỉ có vài điểm, ghi FAIL và dừng nhánh đó.

[MASt3R chính thức](https://github.com/naver/mast3r) có lựa chọn CPU, nhưng các script dùng matches với COLMAP/GLOMAP được tác giả mô tả là chưa kiểm thử rộng. Chưa có kết quả trên 8 ảnh này. [VGGT chính thức](https://github.com/facebookresearch/vggt) dự đoán camera/depth/tracks và hỗ trợ xuất COLMAP; tốc độ công bố không được coi là số đo trên CPU của máy này. Hai hướng sử dụng ước lượng đã học: đầu ra vẫn phải kiểm chứng đa góc bằng ảnh thật.

Máy có tổng RAM khoảng 13,69 GiB; ảnh chụp trạng thái ngày 15/12 lúc khảo sát có khoảng 3,83 GiB trống. Lượt ALIKED 1280 trước đó đạt đỉnh cây process khoảng 4.756 MiB. Chưa có số đo RAM/thời gian MASt3R/VGGT tại đây; cần đo lại tài nguyên khi bắt đầu, không hứa chạy nhanh hoặc chắc chắn đủ RAM.

### Nếu sau này kiểm chứng tối đa 9 ảnh

Vật dễ thử: khối giấy nhám in chữ/hoa văn, vo thành khối có nếp và giữ nguyên hình dạng, hoặc tượng nhám có chi tiết không lặp. Đặt đứng yên; camera di chuyển quanh vật. Một vòng 9 vị trí 0°,40°,80°,…,320°, nhìn hơi từ trên xuống khoảng 15–25°, giữ khoảng cách/lens 1×. Đây là sơ đồ thử của project; góc 40° không bảo đảm overlap cho mọi hình dạng.

Một vòng ưu tiên nối camera quanh vật; mặt đáy/vùng bị che có thể chưa đo được. Không đòi ảnh thứ 10 để che việc vượt giới hạn. Với điện thoại bóng/trơn, tối đa 9 ảnh và yêu cầu dựng đầy đủ mọi bề mặt hiện chưa có cơ sở cam kết. Chưa yêu cầu người dùng chuẩn bị bộ mới trong lượt này.

## 4. Video: đã có mã, cần kiểm chứng đúng vật thể

**Một lần quay của người dùng có thể cung cấp nhiều hơn 9 frames cho thuật toán.** Hai giới hạn phải hiển thị riêng. Code hiện tại đã có `POST /scans/video`, `backend/video.py` và worker; khảo sát này không triển khai lại hoặc mở rộng nhánh video.

Hiện có: giới hạn 60 giây/250 MiB; lấy khoảng 3 ứng viên/giây, chấm nét/phơi sáng/SIFT trong hình chữ nhật trung tâm 80%, chia khoảng thời gian rồi chọn 12–60 frames. Worker đưa frames vào pipeline chung. Tests video hiện có kiểm tra codec và chuyển động ảnh 2D; chưa phải bằng chứng dựng vật thể thật.

Các điểm cần giải quyết trước khi nghiệm thu:

- ROI chữ nhật trung tâm chưa tách được vật khỏi nền. Cần kiểm tra tương ứng trên vật, hoặc mask khi vật/nền có chuyển động khác nhau.
- Sàng lọc hiện dùng homography; nó không chứng minh parallax/hình học 3D. `firstLastMatch` mới được ghi báo cáo, chưa là điều kiện chấp nhận vòng quay.
- Độ phủ theo thời gian không chứng minh đã đi đủ vòng. Cần đánh giá sau khi có camera, và ghi rõ các vùng bề mặt nhìn thấy.
- Chọn tham lam từng khoảng thời gian có thể bỏ lỡ frames làm cầu nối. Có thể thử đồ thị ứng viên để chọn chuỗi nối được thay vì chỉ lấy ảnh nét nhất từng khoảng.
- Frame video hiện thiếu EXIF tiêu cự như ảnh gốc. Cần xét khởi tạo camera; tránh đổi lens/zoom, và kiểm tra ảnh hưởng crop/chống rung. Các frames cùng kích thước không tự chứng minh cùng nội tại.

Thiết kế kiểm chứng tiếp theo: một clip 1080p, đi chậm quanh vật nhám đứng yên; ưu tiên thử 24–40 frames tốt trong giới hạn hiện tại 12–60, rồi điều chỉnh theo tracks thực. Đây là mục tiêu thiết kế, không bắt buộc đủ số hay bảo đảm thành công. Với exhaustive matching, 30 frames có 435 cặp, 60 frames có 1.770 cặp; cần đo chi phí thay vì tự tăng lên tối đa.

Hiện người dùng chưa cung cấp video và yêu cầu chỉ giữ bộ 8 ảnh. Luồng video chưa thể được nghiệm thu bằng dữ liệu thật của người dùng. Ghép 8 ảnh cũ thành clip không bổ sung góc nhìn mới và không được dùng thay bằng chứng video quét thật.

## 5. Điều kiện để Giai đoạn 2 được PASS

| Cổng | Bằng chứng cần có |
| --- | --- |
| Nguồn | Đúng dữ liệu vật thể, hash/ảnh hoặc timestamp frames; không ảnh/model thay thế |
| Camera | Một model nhất quán; giữ cổng hiện tại 7/8 hoặc 8/9 với ảnh thủ công; xem riêng tracks và camera trên vật |
| Dense | OpenMVS chạy từ camera được xác minh; điểm tập trung đúng vật, không chỉ dựng nền |
| Mesh/texture | Nhận ra hình dạng và màu vật thể; ghi vùng khuyết, méo hoặc nền thừa; đối chiếu nhiều góc ảnh thật |
| GLB | Tự chứa texture, đúng hash/size, validator đạt, tải thật trong Unity |
| Kết luận | Không dùng reprojection error thấp, số tam giác hoặc unit tests thay cho chất lượng vật thể |

Điểm chuẩn/threshold về phân bố tracks cần hiệu chuẩn bằng dữ liệu đối chứng; chưa đặt một số điểm cố định rồi coi mọi vật đều đạt. Không gộp camera của các model rời, không hạ cổng để nhận model suy biến. Mặt khuất không được dựng suy đoán rồi báo là bề mặt đã đo.

## 6. Kết luận khảo sát và thứ tự thực hiện

**Có lộ trình kỹ thuật để tiếp tục Giai đoạn 2, nhưng chưa có bảo đảm cứu được bộ 8 ảnh cũ.** Trọng tâm hiện tại là thử có giới hạn mask/tracks tốt hơn, sau đó cân nhắc MASt3R CPU như nhánh ước lượng camera độc lập. Hướng một video có nhiều góc trung gian thật phù hợp hơn để phát triển trải nghiệm một lần thao tác khi có dữ liệu, với bộ chọn frames cần được kiểm chứng trên vật.

Chưa tải/cài MASt3R/VGGT, chưa chạy benchmark mới, chưa thay pipeline production hoặc đổi trạng thái phiên người dùng. Nghiệm thu vẫn FAIL đến khi có đủ bằng chứng các cổng trên. [JSON phạm vi khảo sát](../verification/stage2-feasibility-20261216.json).
