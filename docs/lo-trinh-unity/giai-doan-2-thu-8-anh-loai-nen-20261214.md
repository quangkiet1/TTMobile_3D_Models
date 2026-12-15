# Giai đoạn 2 — thử tiếp đúng 8 ảnh cũ, ngày 14/12/2026

**Kết quả: chưa đạt tiêu chí tạo GLB nhận ra chiếc điện thoại.** Theo chỉ đạo mới nhất, chỉ dùng đúng 8 ảnh cũ, không đề nghị chụp thêm ảnh/video và không dùng bộ công khai để thay kết quả. Đã thử giới hạn vùng tìm điểm ghép vào điện thoại, có đối chứng giữ toàn ảnh và tăng độ phân giải. Không tạo GLB, không hạ ngưỡng camera để báo thành công, chưa chuyển Unity.

## Dữ liệu và phạm vi

- TECNO vẫn có batch `batch_1797089102088221`, 8 ảnh 3048 × 4064. Không có video đã chọn trong thư mục video của app; thư mục thử `object_01`, `object_02` chưa có ảnh mới.
- Đọc lại SHA-256 từng ảnh trên điện thoại và bản sao máy tính; cả 8 khớp dữ liệu đã phân tích trước. Không sửa/xóa ảnh trên máy hoặc điện thoại.
- Chạy CLI độc lập, không gọi Flutter/FastAPI/Unity, không cài lại APK. Dữ liệu đầu vào: `local_data/backend/scans/c52724ec-d05b-4e09-b551-2a304167cc66/images`.
- Output hợp lệ của ba phép thử trong `local_data/user_checks/stage2_eight_foreground_20261214_v2/`. Thư mục không có hậu tố `_v2` là lượt chuẩn bị mask bị dừng để thay cách sinh mask chậm; không được tính vào bảng kết quả.

## Mã bổ sung

- `tools/photogrammetry/feature_masks.py`: kiểm tra và chuyển mask PNG nhị phân theo tên ảnh gốc sang tên ảnh đã chuẩn bị. Mask phải cùng kích thước ảnh gốc sau EXIF; resize nearest-neighbor, lưu hash và ánh xạ tại `feature_masks.json`. Thiếu mask, sai kích thước, không đúng 0/255 hoặc hoàn toàn đen đều báo lỗi, không âm thầm bỏ mask rồi ghép lại cả nền.
- `tools/photogrammetry/diagnose_sparse.py`: thêm `--mask-dir`; chỉ áp dụng cho trích SIFT, không phải mask dense/mesh. Không thay đổi đường chạy ứng dụng hoặc backend.
- `tools/photogrammetry/tests/test_feature_masks.py`: kiểm tra ánh xạ tên gốc/tên chuẩn bị, ảnh EXIF xoay, ảnh trùng bị bỏ qua, giữ nguyên mask nguồn, từ chối output cũ và các mask không hợp lệ. Tổng công cụ SfM **12 tests đạt trong 0,62 giây** (7 mới, 5 đã có); XML tại `local_data/test_runs/stage2_masks_final_20261214.xml`.

Mask COLMAP giữ điểm ở vùng trắng, bỏ tâm keypoint ở vùng đen; tên mask là tên ảnh cộng `.png`, theo [COLMAP FAQ](https://colmap.github.io/faq.html#mask-image-regions). Trong phép thử, đa giác vùng điện thoại dựa trên quan sát đã có, mở rộng khoảng 20 pixel gốc để giữ viền. Đây là **ROI gần đúng**, chưa phải segmentation chuẩn: có thể còn ít tay/nền hoặc phản chiếu. SIFT vẫn dùng vùng lân cận keypoint; không gọi đây là loại nền hoàn hảo.

Ảnh kiểm tra trực quan: `feature_roi_contact.jpg` trong output; phần tối là vùng loại khỏi tâm điểm ghép. Đây là ảnh chẩn đoán, không sửa ảnh nguồn và không phải kết quả dựng 3D.

## Kết quả thực tế

Cả ba lượt dùng CPU 2 luồng, tối đa 8192 features, affine/domain-size pooling (DSP-SIFT), guided matching; không ép cặp khởi tạo hoặc giả vị trí camera.

| Lượt | Cặp có inliers / 28 | Model camera được giữ | Thời gian | Peak RSS cây process lấy mẫu |
| --- | --- | --- | ---: | ---: |
| 1600 px, mask trắng toàn ảnh | 7 | Một model ảnh 5–6–7, 3/8 camera, 85 sparse points | 24,906 s | 945,67 MiB |
| 1600 px, ROI điện thoại | 1: ảnh 5–6, **22 inliers** | **Không có, 0/8** | 25,234 s | 945,40 MiB |
| 2048 px, ROI điện thoại | 1: ảnh 5–6, **37 inliers** | **Không có, 0/8** | 35,562 s | 1511,87 MiB |

Lượt đối chứng mới chỉ giữ một model 3 camera; hai model 3 camera thuộc lần thử cũ ngày 13/12. Không gộp camera của các model/lượt khác nhau. Trong lượt mới, số keypoints theo từng tên ảnh ở mask toàn trắng bằng đúng lượt cũ không mask; số inliers/model được giữ không hoàn toàn giống lượt cũ. Báo kết quả thực tế thay vì hứa tái lập từng inlier.

Số keypoints theo **ảnh gốc 1–8**, đã ánh xạ bằng tên ảnh trong database, không coi image_id là thứ tự chụp:

- Toàn ảnh 1600: 2577, 3494, 3023, 3388, 2006, 2014, 2378, 812.
- ROI 1600: 909, 1252, 847, 1117, 793, 966, 465, 315.
- ROI 2048: 1856, 1603, 1689, 1464, 1077, 1206, 639, 450.

Ở hai lượt ROI, **ảnh 1, 2, 3, 4, 7, 8 đều cô lập** trong đồ thị ghép. 27 cặp còn lại không có inliers qua kiểm chứng hình học. Ở 2048, mapper có thử cặp 5–6 nhưng loại do `bad initial pair`, kết thúc `Failed to create any sparse model`. Không có camera đủ điều kiện đưa vào OpenMVS, nên dense/mesh/texture/GLB chưa chạy. Log không có dấu hiệu hết RAM; không quy lỗi này cho CPU thiếu sức dựng hình.

Ma trận đủ 28 cặp cho từng lượt, hash, ánh xạ ảnh và thông số nằm trong `comparison.json` và [verification](../verification/giai-doan-2-8-anh-20261214.json). File `report.json`, `01_features_detail.log`, `02_matching_guided.log`, `03_sparse.log`, `database.db`, `feature_masks.json`, audit của mỗi lượt được giữ trong output riêng.

## Diễn giải và giới hạn

Kết quả ủng hộ chẩn đoán trước: nhiều điểm ghép toàn ảnh liên quan nền; khi giới hạn vào vật, không còn chuỗi tương ứng để khôi phục toàn bộ camera. Tăng độ phân giải làm tăng keypoints nhưng không nối được sáu ảnh cô lập. Điện thoại trơn/bóng, phản chiếu đổi theo góc; ảnh các cạnh/mặt khác nhau không cung cấp đủ chi tiết ổn định chung. Phản chiếu vẫn nằm trong mask điện thoại nên mask không biến chúng thành texture gắn với vật.

Đây là thất bại có log của các cấu hình đã thử, **không phải chứng minh toán học mọi thuật toán đều bất khả thi**, cũng không nói mọi bộ ≤9 ảnh đều không dựng được. Tuy nhiên, chưa có bằng chứng cho phép tạo và công nhận GLB chiếc điện thoại từ bộ này bằng pipeline đã chốt. Dựng hộp theo kích thước đoán, sinh mặt khuất hoặc đổi sang mô hình có sẵn sẽ không đáp ứng yêu cầu tái tạo từ ảnh.

## Tái chạy

Tại root project, dùng một output **mới**, không ghi đè các lượt đã có:

```powershell
& .\.venv3d\Scripts\python.exe tools\photogrammetry\diagnose_sparse.py --images local_data\backend\scans\c52724ec-d05b-4e09-b551-2a304167cc66\images --output-dir local_data\user_checks\eight_mask_rerun --mask-dir local_data\user_checks\stage2_eight_foreground_20261214_v2\object_masks --max-side 2048 --threads 2
```

Exit 1 trong lượt này là kết quả SfM không đạt, không phải tuyên bố có model. Đọc camera/cặp ảnh độc lập:

```powershell
& .\.venv3d\Scripts\python.exe tools\photogrammetry\report_sfm.py --run-dir local_data\user_checks\eight_mask_rerun --output-dir local_data\user_checks\eight_mask_rerun_audit
```

Kiểm thử công cụ:

```powershell
& .\.venv3d\Scripts\python.exe -m pytest tools\photogrammetry\tests -q -p no:cacheprovider
```

**Chốt trạng thái:** đã hoàn tất ba phép thử bổ sung trên đúng 8 ảnh cũ, thêm hỗ trợ mask và kiểm thử công cụ; ảnh giữ nguyên. Giai đoạn 2 **chưa đạt tiêu chí GLB vật thể thật**. Giữ đúng phạm vi chỉ 8 ảnh, không yêu cầu bộ mới trong lượt này, không sửa app/backend, không chuyển Unity và không đánh dấu hoàn thành giả.
