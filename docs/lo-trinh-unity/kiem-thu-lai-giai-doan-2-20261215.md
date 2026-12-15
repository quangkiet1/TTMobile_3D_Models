# Kiểm thử lại Giai đoạn 2 — chưa PASS vật thể người dùng

Bổ sung: [ALIKED/LightGlue và hai mapper](giai-doan-2-thu-bo-sung-20261215.md) vẫn FAIL; model global 4 camera chỉ có 3 điểm, không đủ dựng vật thể. Người dùng đã chọn kiểm thử Giai đoạn 3 độc lập, giữ Giai đoạn 2 FAIL.

Ngày 15/12/2026, Asia/Saigon. **Kết quả nghiệm thu: FAIL tại SfM với đúng 8 ảnh hiện có.** Hai lỗi mã/môi trường đã sửa và kiểm thử lại thành công; mô hình vật thể thật vẫn chưa tạo được. Không đổi tiêu chí để biến kết quả đối chứng thành kết quả người dùng.

## Dữ liệu và tiêu chí

- Đúng 8 JPG trong scan `c52724ec-d05b-4e09-b551-2a304167cc66`, so từng SHA-256 với backup điện thoại của lượt Giai đoạn 1. Thứ tự 0001–0008 khớp thứ tự bộ ảnh trên TECNO.
- Đã đối chiếu lại hash trên máy và điện thoại sau lượt thử: cả 8 ảnh giữ nguyên. Không chụp thêm, không nhập ảnh mới/video, không thay ảnh hoặc đổi trạng thái scan trong backend.
- Pipeline chạy độc lập với Flutter/FastAPI/Unity: COLMAP 4.2.1 CPU → OpenMVS 2.4.0 CPU → GLB texture nhúng.
- Yêu cầu giữ nguyên: mô hình nhận ra hình dạng và màu của vật thể từ dữ liệu thật. Ngưỡng hiện tại cần một model thống nhất ít nhất **7/8 camera**; không cộng các model rời, không hạ ngưỡng, không dựng hộp/sinh mặt khuất hoặc lấy GLB mẫu thay thế.

## Test → phát hiện lỗi → sửa → test lại

### 1. Môi trường DLL/PATH

Lượt chuẩn đầu tiên dừng trước feature extraction: COLMAP `feature_extractor --help` trả mã **3221225495 (0xC0000017)**, không có output. Helper trước đây quét toàn bộ `.tools/**/*.dll`; sau khi có Unity portable, PATH tăng lên **44.978 ký tự** và chứa nhiều DLL không thuộc photogrammetry.

Sửa `probe.tool_environment()` chỉ thêm thư mục DLL của **đúng bản COLMAP/OpenMVS đã ghim**. PATH của phép thử còn **2.373 ký tự**; cùng binary chạy help exit **0**, có 3623 byte output. Sau sửa, feature extraction/matching và pipeline đối chứng đầy đủ đều chạy được. Không thay PATH hệ thống, không cài lại Windows hoặc quy mã lỗi này thành bằng chứng máy không đủ sức dựng 3D.

Bổ sung hai tests: loại Unity/DLL ngoài phạm vi và phiên bản không ghim; không thay environment của tiến trình gọi.

### 2. Mất EXIF tiêu cự khi resize

8 ảnh gốc có camera TECNO CM5, tiêu cự **5,56 mm**, quy đổi 35 mm **23 mm**. `prepare_images()` trước đây lưu JPEG mà bỏ EXIF, khiến COLMAP dùng tiêu cự đoán.

Sửa `support.camera_metadata()`/`prepare_images()`:

- Chỉ giữ Make, Model, FocalLength và FocalLengthIn35mmFilm; loại GPS, thời gian và maker notes khỏi bản xử lý.
- Chuẩn hóa orientation sau khi xoay pixel bằng EXIF để không bị xoay hai lần; làm sạch ký tự NUL trong tên camera.
- Bỏ qua tiêu cự sai/NaN hoặc IFD thiếu; không tạo metadata giả cho ảnh không có EXIF.
- Chỉ chia sẻ camera khi cả kích thước và metadata camera phù hợp; bộ khác tiêu cự không bị ép chung intrinsics.
- Ảnh gốc không bị ghi lại.

Kiểm tra trên database COLMAP thật, cùng ảnh resize **960×1280**:

| Trường | Trước sửa EXIF | Sau sửa EXIF |
| --- | --- | --- |
| Focal length khởi tạo | 1536,00 px | 850,47 px |
| `prior_focal_length` | 0 | 1 |
| Camera EXIF trong JPEG xử lý | Rỗng | TECNO/TECNO CM5, 5,56 mm, 23 mm |

COLMAP hỗ trợ dùng EXIF để suy ra intrinsics; ở đây tác dụng của bản sửa được xác nhận bằng database, không chỉ từ tài liệu. [Tài liệu COLMAP](https://colmap.github.io/tutorial.html).

Bổ sung 6 tests về focal hints, GPS/thời gian, orientation, tiêu cự khác nhau, ảnh không EXIF và metadata lỗi. Một lượt test ban đầu bắt lỗi xử lý IFD của Pillow; đã sửa và chạy lại toàn suite.

## Kết quả chạy lại đúng 8 ảnh

Thư mục lượt thử: `local_data/test_runs/stage2_retest_20261215T032122Z`.

| Phép thử | Kết quả | Thời gian | Peak RSS lấy mẫu |
| --- | --- | --- | --- |
| Sửa DLL, giữ tiền xử lý cũ, SIFT 1280 | 0 camera, mapper không giữ model | 12,407 s | 752,61 MiB |
| Sửa DLL + EXIF, SIFT 1280 | 0 camera, mapper không giữ model | 12,516 s | 753,00 MiB |
| EXIF + DSP-SIFT 8192 features + guided matching, 1600 | Hai model rời 3 camera; nhóm lớn nhất **3/8** | 23,469 s | 933,13 MiB |
| EXIF + DSP-SIFT/guided + mask vùng vật thể, 2048 | **0 camera**; chỉ cặp 5–6 có 36 inliers | 34,735 s | 1511,77 MiB |

RSS là giá trị lấy mẫu cây tiến trình của bước lệnh, không phải RAM toàn máy hoặc giới hạn RAM cứng.

Hai model của lượt chi tiết:

- Ảnh **2–3–4**: 3 camera, 63 điểm sparse, reprojection error trung bình 0,969 px.
- Ảnh **5–6–7**: 3 camera, 87 điểm sparse, reprojection error trung bình 0,778 px.
- Ảnh 1 không có cặp kiểm chứng; ảnh 8 có matches nhưng không đăng ký được camera trong model trên. Không cộng 3+3 thành một model 6 camera.

Các cặp toàn ảnh có inliers: **2–3: 280; 2–4: 233; 3–4: 104; 5–6: 203; 5–7: 140; 6–7: 147; 7–8: 102**. 21 cặp còn lại bằng 0. Khi giới hạn vùng vật thể, chỉ **5–6: 36**, 27 cặp còn lại bằng 0; ảnh 1,2,3,4,7,8 cô lập.

Ánh xạ dựa trên **tên ảnh prepared và manifest**, không dùng `image_id` làm số thứ tự vì COLMAP có thể gán ID khác thứ tự chụp. JSON báo cáo giữ đủ ma trận 28 cặp của mỗi lượt và thông số camera.

## Nguyên nhân chất lượng còn thất bại

Đã xem lại contact sheet của chính bộ ảnh có cùng hash: điện thoại bóng, ít hoa văn bề mặt, phản chiếu thay đổi theo góc; vật thể được cầm/đổi hướng trên nền laptop/bàn. Khi bỏ phần lớn nền, chuỗi điểm tương ứng qua các mặt còn quá ít để dựng camera thống nhất.

Không kết luận mọi ảnh đều mờ. Mask là đa giác xấp xỉ đã có từ lượt trước, có biên dư và có thể giữ tay/nền/phản chiếu; không coi nó là segmentation ground truth. Kết quả này cũng không chứng minh mọi thuật toán hoặc mọi bộ tối đa 9 ảnh đều thất bại. Nó cho thấy các cấu hình đã thử **chưa** tạo được GLB vật thể được phép nghiệm thu từ bộ 8 ảnh hiện tại.

Dense/mesh/texture/GLB của vật thể người dùng **chưa chạy**, vì không có model camera đủ điều kiện. Không tạo GLB thay thế để né lỗi camera.

## Đối chứng kỹ thuật độc lập — không phải vật thể người dùng

Để kiểm tra đường chạy OpenMVS sau sửa helper chung, đã tái dựng mới từ **9 ảnh Sceaux công khai vốn có trên máy**, không tải bộ khác, không dùng camera/mesh dựng sẵn:

- 9/9 camera, **4596 điểm sparse**.
- DensifyPointCloud, ReconstructMesh, TextureMesh và đóng gói GLB đều exit 0.
- Tổng **189,532 giây**; GLB **5.342.296 bytes**, **99.936 tam giác**, texture nhúng.
- Khronos validator: **0 errors, 0 warnings**.
- Run `public_control_9_after_fixes` được tách nguồn rõ ràng. Chưa review chất lượng hình ảnh/coverage của model đối chứng mới; cấu trúc hợp lệ không tự chứng minh chất lượng vật thể.

Đối chứng xác nhận công cụ chạy được sau sửa. Nó **không** làm Giai đoạn 2 của vật thể người dùng thành PASS và không được đưa vào scan failed của người dùng.

## Kết quả kiểm thử và bàn giao

- **75 Python tests PASS**: backend 45, công cụ photogrammetry 20, dev/USB 10. Log XML: `local_data/test_runs/stage2_full_regression_20261215.xml`.
- Trạng thái phần mềm/công cụ: **PASS**. Tiêu chí dựng vật thể từ 8 ảnh: **FAIL tại SfM**.
- [Kết quả máy đọc được và ma trận matches](../verification/retest-giai-doan-2-20261215.json).
- Logs, database, camera text, manifest và hashes giữ riêng cho mọi lượt, gồm lượt lỗi trước sửa; các output mới không ghi đè lịch sử.
- Chỉ dùng 8 ảnh theo phạm vi người dùng đã chốt; không yêu cầu chụp thêm trong lượt này. Chưa bắt đầu kiểm thử lại Giai đoạn 3.

Lệnh tái chạy pipeline sau sửa (đổi tên output sang thư mục mới):

```powershell
.\.venv3d\Scripts\python.exe tools/photogrammetry/run_pipeline.py --images local_data/backend/scans/c52724ec-d05b-4e09-b551-2a304167cc66/images --output-dir local_data/test_runs/stage2_manual_retry --name stage2_manual_retry --max-side 1280 --threads 2
```

Exit 1 do không giữ được sparse model là kết quả không đạt của phép dựng này; không đổi sang exit 0 để báo thành công. Tiêu chí PASS vẫn cần GLB vật thể thật có hình dạng và màu nhận ra được.
