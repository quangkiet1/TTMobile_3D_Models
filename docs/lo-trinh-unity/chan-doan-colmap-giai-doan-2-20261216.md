# Chẩn đoán có kiểm soát pipeline COLMAP/OpenMVS Giai đoạn 2 (16/12/2026)

**Trạng thái nghiệm thu Giai đoạn 2: CHƯA NGHIỆM THU (FAIL trên 8 ảnh gốc; chưa có video vật thể thật; đã kiểm thử Meshy bằng mock, chưa xác nhận tạo GLB thật).**

Bằng chứng lượt thử mới nằm tại `local_data/test_runs/stage2_colmap_diag_20261216/`. Không chỉnh sửa 8 ảnh gốc (`c52724ec-d05b-4e09-b551-2a304167cc66`), lịch sử quét, dữ liệu trên TECNO hoặc các báo cáo đã chốt.

## 1. Xác định điểm lỗi trên bộ 8 ảnh gốc

Lỗi **không** nằm ở trích đặc trưng SIFT đơn thuần và **không** chạy đến bước chuyển sang OpenMVS (`05_undistort` → `07_import_mvs` chưa được chạy vì không có sparse model hợp lệ). Điểm gãy nằm ở **ghép cặp trên bề mặt vật thể (`02_matching`)** dẫn đến **khởi tạo camera thất bại (`03_sparse`)**:

1. **Nguyên nhân vật lý/dữ liệu trên bộ 8 ảnh gốc** (đã kiểm tra contact sheet `local_data/user_checks/20261212_camera/contact.jpg`): vật thể là điện thoại đen bóng được **cầm và xoay trên tay**, trong khi bàn/bàn phím laptop ở nền giữ nguyên. Do vật thể và nền chuyển động tương đối khác nhau, cảnh không còn là một khối cứng (rigid scene).
2. **Hậu quả trong `database.db` của lượt baseline (`00_baseline_default`)**:
   - `01_features`: `SIMPLE_RADIAL`, `960x1280`, `f_prior = 850.47 px` (`prior_focal_length = 1`), trích được 525–2.471 keypoints/ảnh (`0007.jpg` thấp nhất: 525).
   - `02_matching` (`exhaustive_matcher`): chỉ 7/28 cặp vượt kiểm chứng hình học (`0004–0005`: 104–111, `0001–0002`: 61, `0001–0003`: 55–56, `0005–0006`: 55, `0004–0006`: 45, `0006–0007`: 23, `0002–0003`: 20). Trong đó 4/7 cặp có `two_view_geometries.config = 6` (`PLANAR_OR_PANORAMIC`) do điểm khớp nằm chủ yếu trên mặt bàn/bàn phím phẳng; `0000.jpg` cô lập hoàn toàn (`0000–0001`: 24 raw matches, 0 inliers, `config = 1`).
   - `03_sparse` (`mapper`): thử cặp `#6–#7`, `#6–#8`, `#2–#3` sau khi nới lỏng điều kiện khởi tạo nhưng đều bị loại (`Discarding reconstruction due to bad initial pair`), kết thúc `Failed to create any sparse model` (exit 1).

## 2. Bảng thử nghiệm thay từng tham số đơn lẻ (trước/sau)

Toàn bộ thử nghiệm chạy COLMAP 4.2.1 CPU (2 luồng, cạnh dài 1280 px) trên bản sao bộ 8 ảnh gốc:

| Thử nghiệm | Thay đổi duy nhất so với baseline | Cặp có inliers | Camera đăng ký | Điểm sparse | Nhận xét |
| --- | --- | ---: | ---: | ---: | --- |
| `00_baseline_default` | Baseline (`SIMPLE_RADIAL`, `single_camera=1`, `exhaustive`, `mapper` mặc định) | 7 | 0/8 | 0 | `Failed to create any sparse model` |
| `01_seq_matcher_overlap3` | Đổi matcher sang `sequential_matcher --SequentialMatching.overlap 3` | 7 | 2/8 (`0005, 0006`) | 30 | Chỉ ghép 2 ảnh nền; `f` trôi 850,47 → 1051,49 px |
| `02_camera_pinhole` | Đổi camera model `SIMPLE_RADIAL` → `PINHOLE` | 7 | 0/8 | 0 | Vẫn `bad initial pair` |
| `03_camera_per_image` | Đặt `--ImageReader.single_camera 0` | 7 | 0/8 | 0 | COLMAP vẫn gộp 1 camera do cùng EXIF/kích thước |
| `03b_camera_single_per_image` | Đặt `--ImageReader.single_camera_per_image 1` (tạo 8 camera riêng) | 7 | 0/8 | 0 | Xác nhận tách 8 camera không khắc phục được đứt cặp |
| `04_mapper_fixed_k` | Cố định nội tại (`ba_refine_focal_length=0`, `ba_refine_extra_params=0`) | 7 | 0/8 | 0 | Không phải lỗi trôi tiêu cự khi khởi tạo |
| `05_mapper_relaxed_init` | Nới ngưỡng `mapper` (`init_min_num_inliers=25`, `init_min_tri_angle=4`, `abs_pose_min_num_inliers=15`, `abs_pose_min_inlier_ratio=0.15`) | 7 | 2 nhóm rời: 3/8 + 3/8 | 33 / 18 | Nhóm `{0004,0005,0006}` (`f=1195,67`) và `{0001,0002,0003}` (`f=575,39`) tách rời |
| `06_mapper_relaxed_fixed_k` | Nới ngưỡng `mapper` + cố định nội tại `850,47 px` | 7 | 2 nhóm rời: 3/8 + 3/8 | 33 / 18 | Giữ đúng tiêu cự EXIF nhưng 2 nhóm vẫn đứt cầu nối (`0003–0004` = 0 inliers) |
| `07_matching_ratio085_guided` | Đổi matcher (`guided_matching=1`, `SiftMatching.max_ratio=0.85`) | 8 | 3/8 (`0004, 0005, 0006`) | 86 | Nối thêm `0000–0001` (74 inliers) nhưng cầu `0003–0004` vẫn 0 inliers; `f` trôi xuống 585,92 px |
| `08_object_mask_relaxed` | Mask vùng điện thoại (`object_masks`) + affine/DSP-SIFT 8192 + nới matching + nới `mapper` + cố định `f` | 1 (`0004–0005`, 48 inliers) | 0/8 | 0 | Loại nền xong chỉ còn 1 cặp có inliers trên điện thoại |

**Đối chứng ảnh liên tiếp hợp lệ (`sceaux9_seq_overlap3`):** chạy cùng `sequential_matcher --SequentialMatching.overlap 3` trên 9 ảnh Sceaux công khai (`local_data/photos/control_sceaux_9_20261213`) đạt **20/20 cặp có `config=2` (CALIBRATED, 502–2.689 inliers/cặp)**, đăng ký **9/9 camera** trong 1 model với **4.378 điểm sparse** (`mean_reproj_px = 0.3528 px`). Cùng bộ 9 ảnh Sceaux này đã được pipeline dựng thành GLB (`stage2_recheck_20261216_131850/public9-new/model.glb`, 5.301.204 byte, 99.892 tam giác, Khronos 0 lỗi / 0 cảnh báo).

## 2b. Kiểm tra bộ 9 ảnh cốc hiện có trong draft trên TECNO (`tecno_mug9_default`)

Kiểm tra read-only bộ 9 ảnh đang nằm trong `app_flutter/photo_draft/photos` trên TECNO (`batch_1797089102088221`, kích thước `1536x2048`, thêm lúc `12:19` ngày 16/12/2026, không làm thay đổi dữ liệu trên điện thoại):

- **Thông số ảnh:** Cả 9 ảnh đều thiếu EXIF (`camera_metadata: {}`) nên COLMAP dùng `Focal Length: 1536.00px`.
- **Kết quả `run_pipeline.py` (1280 px, 2 luồng):** `01_features` exit 0 (12,594s; 2.738–10.182 SIFT features), `02_matching` exit 0 (35,75s; 13 cặp có inliers), `03_sparse` exit 0 (3,015s) tạo **2 model rời mỗi model 4/9 camera**, cổng pipeline chặn: `FAILED: Only 4/9 cameras registered; require 8`.
  - Model 0 (`0002, 0003, 0004, 0005`, 516 điểm sparse, `reproj=0,658 px`, `f=1335,48 px`): khớp theo nền bàn/ghế phía phòng (`0002` đã lật cốc nằm ngang nhưng vẫn ghép vào nền).
  - Model 1 (`0000, 0006, 0007, 0008`, 907 điểm sparse, `reproj=0,260 px`, `f=1029,40 px`): khớp theo nền phía cửa sổ (`0007–0008` gần như cùng góc nhìn, 2.707 inliers).
  - `0001.jpg` (chụp thẳng từ trên xuống) cô lập hoàn toàn (`0` inliers).
- **Nguyên nhân:** (1) Cốc bị xoay/lật vị trí tương đối so với nền (ví dụ `0002` lật đáy, `0003` và `0006` cùng thấy logo bên trái nhưng nền đổi từ ghế sang cửa sổ); (2) Thân cốc gốm trắng trơn bóng ít đặc trưng nên SIFT chủ yếu bám vào mặt bàn da và phòng phía sau; (3) Ảnh không có EXIF gốc. OpenMVS không chạy do chưa đạt cổng 8/9 camera thống nhất.

## 3. Kiểm thử phần mềm, mock và dữ liệu giữ nguyên

- **Python (`pytest backend/tests tools/photogrammetry/tests tools/dev/tests`):** 100/100 PASS (49,36 giây, `--basetemp=local_data/test_runs/_pytest_baseline_20261216`).
- **Dart analyze (`lib test integration_test`):** No issues found.
- **Flutter (`flutter test --no-pub`):** 66/66 PASS (23 giây).
- **Meshy mock (`tools/testing/meshy_reference_smoke.py`):** PASS với 0 paid requests (`local_data/test_runs/stage2_colmap_diag_20261216/meshy_mock/result.json`, trả đúng GLB Sceaux 5.301.204 byte khớp SHA-256). **Đã kiểm thử bằng mock, chưa xác nhận tạo GLB thật** do chưa có `MESHY_API_KEY` (`False`) và chưa có xác nhận dùng credits (`MESHY_ALLOW_CREDITS` chưa bật).
- **Toàn vẹn dữ liệu:** 8 ảnh gốc `c52724ec` giữ nguyên 8/8 SHA-256; APK đang cài trên TECNO `138412552J008284` có SHA-256 `d5dc9a4c648ead02f82c295bc83dc67b9bd6da288044746c3ac79b8a176ca373` khớp `build/app/outputs/flutter-apk/app-debug.apk`.

## 4. Thiếu dữ liệu & yêu cầu cụ thể cho bước tiếp theo

Chưa thực hiện được phần **"chạy pipeline trên một bộ khung hình mới trích từ video"** vì trong workspace và thư mục app chưa có video vật thể thật (chỉ có 2 fixture 2D `moving.mp4`/`static.mp4` trong temp của pytest).

Để tiếp tục nghiệm thu Giai đoạn 2 theo một trong hai nhánh:

1. **Nhánh COLMAP/OpenMVS (video hoặc bộ ≤9 ảnh mới):**
   - **Vật thể:** Chọn vật có kết cấu/hoa văn rõ, không bóng/phản chiếu gương, đặt **đứng yên** trên nền cố định có chi tiết (không cầm xoay trên tay).
   - **Video (khuyến nghị):** 1 clip 1080p/30 fps, dài ~25–45 giây, ≤250 MiB, camera 1× (không zoom/đổi ống kính), đi bộ chậm một vòng quanh vật thể (nghiêng xuống ~15–25°), giữ vật thể trọn khung hình. Gửi clip hoặc đặt vào `local_data/photos/object_01/`.
   - **Hoặc bộ ảnh thủ công (≤9 ảnh):** Chụp 8–9 góc đều quanh vòng 360° (0°, 40°, …, 320°) quanh vật thể đứng yên.
2. **Nhánh Meshy v2 (1–4 ảnh):**
   - Cấu hình `MESHY_API_KEY` trong môi trường terminal backend và xác nhận cho phép dùng credits cho **1 lượt chạy thật** với 1–4 ảnh (ảnh mặt trước ở vị trí 1), sau đó kiểm tra GLB tải về và mở bằng Unity trên TECNO.
