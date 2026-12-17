# Mốc 4 — Tiếp tục với đúng video hiện có

Ngày 17/12/2026, nhánh `feature/scan-pipeline`. **Chưa nghiệm thu chất lượng Mốc 4; chưa bắt đầu Mốc 5.** Người dùng chỉ cho tiếp tục với video hiện có, sau đó cho phép bề mặt thiếu được ước lượng, có nhãn, để xoay xem quanh vật. Không coi đây là yêu cầu xuất bản in 3D chính xác.

## Kết quả và giới hạn

Đã ghép **60/60 camera trong một sparse model**, dựng dense cloud/mesh thật, sửa đóng gói GLB nhiều buffer và tách phần lớn nền. Bản chỉ chứa các mặt quan sát được vẫn hở lớn. Đã tạo riêng các bản **hình học ước lượng từ silhouette**, dùng đúng camera/khung hình của video, rồi phủ texture bằng OpenMVS. Không dùng GLB mẫu, cloud, Meshy, API trả phí, máy khác hoặc CUDA.

Ứng viên mới nhất: `local_data/test_runs/scan_pipeline_m4_refine_01/estimated_textured_03/model.glb`, **4.815.032 byte, 90.488 tam giác**, texture PNG 2048² tự chứa. SHA-256:

```text
994579d8f6d37a6708ca3e0ef2b68c151ebccd5e88223fcfc709d725fb397a41
```

Khronos validator: **0 lỗi, 0 cảnh báo**. Audit sau hàn đường UV: **0 cạnh hở, 0 cạnh nonmanifold, 0 mặt suy biến**. Chrome headless đã đợi renderer load thật và chụp các góc 0°/90°/180°. **Lưới kín và mở được không chứng minh hình dạng đúng**: thân/nắp vẫn méo, texture đứt/vá và mặt sau có phần không quan sát được. Chưa tự chấp nhận chất lượng hoặc đổi job thật sang `completed`.

Toàn bộ mesh silhouette là **ước lượng**, không chỉ vài mặt sau. Hình bóng không khôi phục chính xác phần lõm, chi tiết khuất hoặc tỷ lệ milimét. Màu xanh xám `#506878` đánh dấu vùng OpenMVS không tìm được ảnh phủ texture; đó không phải màu đo được của vật. Các vùng còn lại dùng ảnh thật, nhưng vẫn có lỗi phép chiếu. Không tuyên bố sẵn sàng in 3D.

## Bằng chứng từ cùng đầu vào

Video gốc giữ nguyên, SHA-256 `33899cbb6d20bd81dd47c6a2a1d659c25cc3c783a2982c381ddb9e7bbbaf02c2`, 76.186.784 byte/17,67 s. Khung chuẩn hóa 720×1280, thread native 2, không đổi ngưỡng cuối: ≥80% camera trong một model, ≥100 điểm sparse, mean error ≤4 px.

| Lượt thử | Camera / điểm sparse / mean error | Kết quả |
| --- | --- | --- |
| SIFT exhaustive 60 khung, lượt cũ | 46/60 · 1356 · 0,830 px | FAIL trước OpenMVS |
| Chỉ đổi camera sang PINHOLE | 46/60 · 1381 · 0,832 px | FAIL; không chạy dense |
| SIFT guided matching | 48/60 · 2990 · 1,179 px | Đủ gate; mesh thật vẫn là vỏ hở |
| Chỉ hạ absolute-pose inliers 30→20 trên bản DB riêng | 48/60 · 2959 · 1,178 px | Không cải thiện đáng kể; không chạy dense |
| SIFT + LightGlue, sequential, CPU | **60/60 · 4533 · 1,231 px** | Một sparse model; dùng để dựng mới |

SIFT + LightGlue dùng ONNX local có hash được kiểm tra, **không gọi dịch vụ AI**. Matching 393,328 s, mapper 54,921 s, tổng trial 449,828 s; RSS cây native cao nhất quan sát khi matching **1373,86 MiB**, dưới ngân sách 1536 MiB. File model local `sift-lightglue.onnx` SHA-256 `e0500228472b43f92b3d36881a09b3310d3b058b56187b246cc7b9ab6429096e`. Không cài thêm Python/package pub.dev trong lượt này.

Độ trải hướng optical-axis chẩn đoán tăng từ khoảng 109,52° ở bộ cũ lên **177,60°**. Đây không phải phép đo độ phủ bề mặt thực của vật hay bằng chứng đã quay đủ 360°.

OpenMVS trên sparse mới: dense **876,875 s**, RSS quan sát **349,58 MiB**, **141.053 điểm dense**, mesh **99.774 mặt**. Native exporter tạo 2 buffer hình học và 2 atlas; packer cũ từ chối nên report gốc vẫn ghi failed. Không sửa report lịch sử để giả vờ cả lượt đã thành công. Chỉ chạy lại đóng gói vào output mới.

Packer mới gộp buffer, cập nhật byteOffset và đọc lại bounds POSITION từ float32 thực. Nguyên nhân 6 lỗi validator ở bản đóng gói đầu: OpenMVS khai báo bounds toàn mesh cho accessor của một tập material. **Không di chuyển đỉnh/UV để chữa validator**. Lượt `lightglue_packed_02` giữ nguyên bytes của các view hình học, nhúng ảnh và qua validator.

## Tách nền và ước lượng bề mặt

1. `isolate_object.py masks`: ROI thô được đánh dấu theo 8 khung mốc của **riêng video này**, nội suy rồi GrabCut. Có contact sheet và ảnh review từng frame. Một số mask còn lọt nền nên không được mô tả là phân đoạn tự động hoàn hảo.
2. `isolate_object.py crop`: chiếu các đỉnh mesh thật qua camera, giữ mặt có cả ba đỉnh được ≥90% camera nhìn thấy ủng hộ là foreground. Bản `object_observed.glb` còn **32.993 mặt**, không sinh đỉnh/mặt mới, không khép lỗ. Renderer xác nhận vẫn thiếu nhiều mặt.
3. `silhouette_hull.py`: chỉ chạy khi có `--allow-estimated-surface`. Carve thể tích từ các silhouette/camera thực; lấy thành phần liên thông lớn nhất. Miền tìm kiếm hữu hạn được ghi lại, **0 voxel chạm biên cắt nhân tạo** ở các bản thử. Marching tetrahedra nhất quán thay cách lấy biên voxel ban đầu vốn sinh 92 cạnh nonmanifold. Bản mới không còn lỗi đó.
4. Ngưỡng đồng thuận 97% cho bản đầu bị ép dẹt. Đổi riêng ngưỡng về 90% làm thân đầy hơn; sau đó đổi riêng số vòng Taubin smoothing 10→50 để giảm răng cưa. Không hạ gate sparse để báo PASS. Đây là thay đổi **hình học ước lượng**, được ghi trong provenance.
5. `texture_estimate.py`: copy scene/ảnh đã hiệu chỉnh sang thư mục mới, chạy OpenMVS TextureMesh CPU, pack và orient. Bản cuối texturing **25,172 s**, RSS quan sát **320,52 MiB**; trạng thái `awaiting_visual_review`, không tự cập nhật job API.

Đây là **các công cụ chẩn đoán độc lập có hỗ trợ ROI thủ công**, chưa phải luồng ước lượng tự động trong worker/app cho video bất kỳ. Luồng real chuẩn vẫn trả lỗi/chờ review khi thiếu chất lượng; không có fallback bí mật sang hull hoặc GLB mẫu.

## Mã đã bổ sung/sửa

| Nhóm file | Thay đổi |
| --- | --- |
| `backend/config.py`, `store.py`, `worker.py`, `.env.example` | Snapshot profile matcher/pairing/guided/selector theo job; mặc định bảo thủ không bị đổi ngầm |
| `backend/video.py`, `diagnostics.py` | Selector timeline tùy chọn vẫn lọc chất lượng/trùng; native SfM phải xác minh camera; retry báo cáo atomic khi Windows tạm khóa file; lỗi lưu trữ riêng `VIDEO_STORAGE_ERROR` |
| `run_pipeline.py`, `support.py`, `refine_sparse.py` | CPU LightGlue local được pin hash; DB sao chép read-only; tái dùng sparse có đối chiếu hash toàn bộ JPEG, không tái dùng GLB/mesh cũ; giữ gate tài nguyên/chất lượng |
| `pack_glb.py` | Gộp nhiều buffer, kiểm đường dẫn/data URI, bảo toàn bytes geometry/UV, sửa metadata bounds theo dữ liệu thật |
| `mesh_quality.py`, `isolate_object.py`, `silhouette_hull.py`, `texture_estimate.py` | Audit topology, tách nền và các thử nghiệm bề mặt ước lượng có provenance/nhãn |
| `preview.py` | Cờ hiển thị cảnh báo bề mặt ước lượng, tránh câu mô tả “chỉ bề mặt đã chụp” sai ngữ cảnh |
| `backend/tests/`, `tools/photogrammetry/tests/` | Profile/snapshot, selector, I/O, checkpoint, CPU flags, nhiều buffer, nguyên vẹn geometry, phép chiếu/tách nền và topology ước lượng |

Không thay Flutter/Java/viewer/APK/dependency. Các ảnh/video/GLB và log cũ được giữ nguyên; không merge nhánh chính.

## Kiểm thử và cấu hình thử lại

Backend và công cụ: **179/179 PASS trong 143,35 s**, JUnit và log ở `local_data/test_runs/scan_pipeline_m4_refine_01/pytest_completion.*`. Sau thay tham số làm mượt và màu phủ vùng không có ảnh: kiểm lại nhóm hình học **10/10 PASS trong 0,54 s**, validator bản cuối 0/0, renderer load thật như trên. Bằng chứng số liệu: [JSON tổng hợp](verification/scan-pipeline-m4-refinement.json).

Profile nghiên cứu tương ứng bộ 60 khung đã kiểm chứng:

```powershell
$env:SCAN_PIPELINE_MODE='real'
$env:SCAN_FEATURE_MATCHER='sift_lightglue'
$env:SCAN_SFM_PAIRING='sequential'
$env:SCAN_GUIDED_MATCHING='0'
$env:SCAN_VIDEO_SELECTION='quality_timeline'
$env:SCAN_VIDEO_SAMPLE_FPS='6'
$env:SCAN_MAX_VIDEO_FRAMES='60'
$env:SCAN_MIN_VIDEO_FRAMES='30'
$env:SCAN_THREADS='2'
$env:SCAN_MAX_SIDE='1280'
$env:SCAN_RECONSTRUCTION_STEP_TIMEOUT_SECONDS='1800'
```

Chỉ đặt các biến này trong process/thư mục data thử mới; không đổi server MOCK đang chạy cổng 8012. Step timeout 1800 s là cấu hình đề xuất cho thử tiếp vì dense thật đã sát mặc định 900 s; không đổi budget RAM hoặc cam kết thời gian. File `.env.example` không tự được nạp.

Selector mới chạy lại cùng video và cho đúng 60 ảnh có hash **trùng từng byte** với đầu vào trial LightGlue. Đã kiểm riêng preprocessing thật → matching/sparse thật → sparse checkpoint kiểm hash → OpenMVS thật. **Chưa chạy lại trọn một API job mới bằng profile LightGlue này.** Job API baseline thật cũ vẫn bị reject vì chất lượng, không bị sửa trạng thái. Màn hình quay/upload Android hiện vẫn là M2 MOCK; việc import ứng viên qua USB là thử viewer riêng, không phải Mốc 5 end-to-end.

## Thiết bị và điểm chờ nghiệm thu

Đã sao lưu trước thao tác mới: `phone_estimated/phone-before.tar`, **350.175.744 byte / 95 tệp**. Tệp mới trên Download là `UOC_LUONG_M4_Binh_360_04.glb`; hash trên điện thoại khớp bản PC. Đã nhập qua SAF vào thư viện và mở bằng viewer hiện có trên **TECNO CM5 / Android 16**, màn hình báo “Mô hình sẵn sàng”. Các kết quả kiểm điều khiển và bảo toàn dữ liệu được ghi thêm vào JSON tổng hợp sau khi chạy xong.

Kiểm điều khiển thật: 16 lần xoay trái, mỗi lần 22,5°, camera ghi nhận các góc −90°/−180°/−270°/−360°. Sai lệch cả vòng khoảng 0,00000131 rad; zoom radius ×0,8, thu nhỏ trở lại ×1, đặt lại theta=0/radius ban đầu: **PASS**. Chụp ảnh từng góc, giữ `viewer_controls.json`. Đối chiếu **94/95 tệp cũ giữ nguyên SHA-256**, không thiếu tệp; chỉ `shared_prefs/AwOriginVisitLoggerPrefs.xml` của WebView đổi khi truy cập viewer. Không mất/thay ảnh, video hay model người dùng.

## Thử bổ sung giả định thân bình tròn

Sau khi thấy thân hull còn gợn, `regularize_bottle.py` thử riêng giả định **phần thân dưới gần tròn và có bán kính không đổi**. Đây là prior cho chiếc bình trong video, không áp dụng tự động cho vật bất kỳ. Bán kính được fit từ **32 tiết diện của chính hull dữ liệu này**, trung vị 0,69398 đơn vị SfM; không hard-code kích thước bình và không biết tỷ lệ mm. Giữ nguyên phần trên từ 76% chiều cao (nắp/quai); chuyển tiếp dần ở thân/đáy. Không thêm vertex hoặc thay topology; displacement trung bình 0,02978, lớn nhất 0,26435 đơn vị SfM. Đó là sửa hình học ước lượng, không tuyên bố giữ nguyên geometry.

Bản `estimated_bottle_textured_01/model.glb`: **4.584.520 byte / 90.488 tam giác**, SHA-256 `6f79572a494df8f0079a19f3b02d22097a1b2f8a38bfab3b7dfc365c1ab7a26a`. Texturing CPU 45,344 s / RSS quan sát 329,91 MiB. Validator 0 lỗi/0 cảnh báo, topology kín, renderer PC mở và chụp ba góc. Thân tròn/mượt hơn, nhưng **nắp và texture mặt sau vẫn lỗi**, nên chưa nghiệm thu chất lượng. Ba test prior: bảo toàn phần nắp, không sửa input/không thêm đỉnh, fit bán kính từ dữ liệu, từ chối vật không có trục dài và xử lý trục song song Z: **3/3 PASS, 0,51 s**. Đây là nhóm test bổ sung sau bộ 179; không ghi gộp thành một lượt 182 test chưa chạy.

Đã nhập thêm bản này qua SAF, tên **`UOC_LUONG_M4_Than_tron_05`**, mở thành công trên TECNO, hash file trong kho app khớp chính xác bản PC. Đang giữ bản 05 để người dùng xem, bản 04 và mọi model cũ vẫn còn. Sau import cuối, 94/95 tệp trước thử vẫn nguyên hash, chỉ WebView runtime preference nói trên đổi. Lượt kiểm hình học/prior sau dọn helper voxel cũ: **6/6 PASS, 0,67 s**. Không chạy lại các ca điều khiển giống hệt trên bản 05; vòng 360°/zoom/reset có bằng chứng trên bản 04, còn bản 05 xác nhận import/hash/render thực.

Mốc 4 chỉ được nghiệm thu chất lượng khi bản dựng đạt yêu cầu hình dạng đã thống nhất. Hiện ứng viên giúp xem đủ quanh một bề mặt kín **ước lượng**, nhưng không phục hồi chính xác chiếc bình. Không coi việc tạo thêm mesh kín hoặc pass test là hoàn thành yêu cầu chất lượng; chưa chuyển Mốc 5.
