# Mốc 4 — Dựng GLB thật trên CPU; chưa đạt chất lượng vật thể

Ngày **17/12/2026**, nhánh `feature/scan-pipeline`. **Mốc 3 đã kiểm thử lại PASS trước khi bắt đầu Mốc 4.** Đây là báo cáo baseline: GLB thật đã mở trên TECNO nhưng còn là vỏ hở. Lượt tiếp tục đã ghép **60/60 camera** và thử riêng bề mặt ước lượng theo sự cho phép của người dùng; xem [báo cáo tiếp tục Mốc 4](scan-pipeline-m4-refinement.md). **Chưa nghiệm thu chất lượng Mốc 4; chưa chuyển Mốc 5.** Không thay kết quả thật bằng GLB mẫu.

## Phần đã triển khai

| File | Công nghệ và cách giải quyết |
| --- | --- |
| `backend/config.py`, `.env.example` | Cấu hình chung RAM, thời gian, tỷ lệ camera, điểm sparse và reprojection error; dùng lại Python/FastAPI |
| `backend/store.py`, `worker.py` | Snapshot cấu hình theo job; chạy FFmpeg và pipeline CPU thật; giữ kết quả ở `processing / awaiting_viewer`, chưa tự báo completed |
| `backend/main.py`, `diagnostics.py` | Tải bản GLB ứng viên đã kiểm hash; API xác nhận renderer/chất lượng theo đúng SHA-256, lỗi camera/tài nguyên/visual rõ ràng |
| `tools/photogrammetry/run_pipeline.py` | COLMAP CPU → kiểm tra một sparse model → OpenMVS CPU dense/mesh/texture → nhúng texture → chỉnh hướng → GLB; exhaustive/sequential là tham số thử tường minh |
| `tools/photogrammetry/support.py` | Windows Job Object, timeout, đo RSS/CPU và dừng đúng cây tiến trình do lần chạy tạo; kiểm tra RAM trống trước mỗi native step |
| `tools/photogrammetry/orient_glb.py` | Đổi hướng hệ tọa độ theo image-up trung bình của camera COLMAP. Chỉ thêm root rotation; giữ nguyên geometry/texture bytes, không vá mặt thiếu hoặc sinh hình học mới |
| Các test backend/photogrammetry mới | Chặn sparse thiếu camera/điểm hoặc sai số lớn, timeout/RAM, khóa dựng đồng thời, xác nhận viewer theo hash, chất lượng hình chưa đạt, bảo toàn dữ liệu khi đổi hướng |
| `tools/testing/preview_glb.cjs` | Chrome headless/CDP trên loopback, profile mới, đợi load thật rồi chụp ba góc; không dùng profile trình duyệt cá nhân |

Không sửa Flutter/Java/viewer, không đổi package, không cài APK mới. Các mẫu GLB cũ, ảnh/video và log lịch sử được giữ nguyên. Nhánh chính không bị merge.

Toolchain thực tế: **COLMAP 4.2.1 no-CUDA**, **OpenMVS 2.4.0**, Python **3.12.10**, FFmpeg **9.0.2**, OpenCV **4.13.0.92**, NumPy **2.5.5**, psutil **7.2.2**, FastAPI **0.167.0**, Uvicorn **0.56.0**, pytest **9.2.0**. Khronos validator **2.0.0-dev.3.10**; Node **24.18.0**; preview JS model-viewer **4.4.0** được pin sẵn. Renderer Android hiện có vẫn là `model_viewer_plus 1.10.0`/WebView, không thay sang Unity trong mốc này. Không cloud, không API trả phí hoặc NVIDIA/CUDA.

## Chặn thành công giả và giới hạn tài nguyên

- Mặc định một model sparse phải đăng ký ≥80% ảnh, ít nhất 6 camera; ≥100 điểm 3D hữu hạn; mean reprojection error ≤4 px. Không cộng camera từ các model rời nhau. Chưa đạt thì dừng **trước OpenMVS**, giữ `sparse_quality.json` và log.
- Ảnh vào pipeline tối đa 80, cạnh dài tối đa 1600 px; dùng cấu hình nhẹ 1280 px/2 thread. COLMAP extraction/matching tắt GPU, undistort truyền `--num_threads 2`; OpenMVS dùng bản CPU/max-threads. Không giả định GPU AMD chạy CUDA.
- Ngân sách mặc định: RSS cây native 1536 MiB, RAM khả dụng trước mỗi bước ≥1024 MiB, mỗi bước ≤900 s, tổng pipeline ≤7200 s, đĩa trống ≥2 GiB. RSS lấy mẫu 0,25 s nên không phải đỉnh tuyệt đối/hard limit OS. Timeout/RAM vượt ngưỡng sẽ dừng cây tiến trình; không đóng IDE/ứng dụng người dùng.
- Worker vẫn có khóa theo data directory và hàng đợi một processing job. CLI dựng thêm khóa chung `local_data/reconstruction.lock` để không có hai lần dựng CPU đồng thời giữa các thư mục/dịch vụ. Lần thứ hai trả `RECONSTRUCTION_BUSY`, không khởi chạy native tools.
- GLB phải tự chứa mesh/texture, header glTF 2.0 hợp lệ, không rỗng, tối đa 100 MiB để phù hợp kho Android. Native `report.status=completed` chỉ nói pipeline/kiểm cấu trúc đã xong, **không phải job API đã hoàn tất/được nghiệm thu hình dạng**.
- Sau dựng thật, worker lưu `processing`, `stage=awaiting_viewer`, `finishedAt=null`, `model.viewerVerified=false`. GET model cho tải **ứng viên** với `X-Scan-Result: candidate-awaiting-viewer`. Không có native process nào còn chạy trong giai đoạn chờ xem.
- `POST /scans/{id}/viewer-review` nhận `{sha256, loaded, accepted, renderer:"android-model-viewer"}`. Chỉ completed khi đã mở và chấp nhận đúng tệp; sai hash/file hỏng bị từ chối. `loaded=false` → `VIEWER_RENDER_FAILED`; mở được nhưng `accepted=false` → `MODEL_VISUAL_REJECTED`. File/log thử vẫn giữ trên PC, không có mẫu thay thế. Chấp nhận cùng hash có thể retry; chờ review tồn tại qua restart worker.

Chỉnh hướng chỉ dùng giả định camera cầm tương đối đứng; consistency <0,7 sẽ từ chối suy ra hướng. Đây không phải gravity từ IMU hay hiệu chuẩn tỷ lệ mét. Thiếu mặt sau vẫn thiếu sau khi đổi hướng.

## Dữ liệu thật và các phép thử

Video người dùng: **76.186.784 byte, 17,67 giây, 30 fps**, SHA-256:

```text
33899cbb6d20bd81dd47c6a2a1d659c25cc3c783a2982c381ddb9e7bbbaf02c2
```

Mốc 3 kiểm thử lại với sample=6 fps/target=50/minimum=30: đúng **34 khung 720×1280**, hash khớp kết quả cũ. Nguồn gốc và manifest gốc không bị sửa. Chạy mọi trial ở thư mục mới dưới `local_data/test_runs/scan_pipeline_m4/`.

| Trial | Camera trong model lớn nhất | Điểm sparse / mean error | Kết quả |
| --- | --- | --- | --- |
| `exhaustive_01`, 34 khung Mốc 3 | **34/34**, cần 28 | **924 / 0,817 px** | Dựng được GLB thật; hình còn thiếu bề mặt |
| Job API/worker thật `bb407d8a-51b1-44f2-b16b-3385ac9efeea` | **34/34**, cần 28 | **916 / 0,803 px** | Upload, preprocessing, native pipeline, download ứng viên PASS; sau xem Android đã **reject chất lượng** |
| Tăng target 50→60, giữ sample 6 fps và các tiêu chí Mốc 3 | Chọn 39 khung, phủ 13,67 s | Chưa chạy native cho bộ này | Không bổ sung được toàn đoạn cuối; không gọi đây là cải thiện độ phủ 360° |
| `full_timeline_01`, 60 khung phân bố toàn 0–17,5 s, exhaustive | **46/60**, cần 48 | **1356 / 0,830 px** | FAIL `SFM_QUALITY_FAILED`, không chạy OpenMVS |
| `sequential_01`, cùng 60 khung, chỉ đổi matcher | **35/60**, cần 48 | **754 / 0,576 px** | FAIL `SFM_QUALITY_FAILED`, không chạy OpenMVS |

Hai lượt 60 khung là **chẩn đoán riêng** lấy các ứng viên đủ chất lượng trên toàn timeline nhưng không áp gate chuỗi 2D Mốc 3; không thay/đánh dấu lại bộ 34 khung đã nghiệm thu. Provenance ghi trong `full_timeline_frames/source.json`, gồm hash video, mốc thời gian và hash từng ảnh. Đây không phải đầu vào ngầm mới của luồng chuẩn.

Lượt exhaustive toàn timeline có hai sparse model rời 46 và 10 camera; không cộng 46+10 để báo đạt. Sequential có các model 2, 10, 35, 10 camera. Audit độc lập ở `full_timeline_audit/sfm_audit.json`. 14 khung không vào model lớn nhất nằm ở **13,83–17,50 s**; ánh xạ prepared filename về thời gian nguồn ở `unregistered_frames.json` (pipeline chuẩn hóa tên bắt đầu 0000 nên phải dùng manifest, không đoán theo tên).

Hướng optical-axis của 34 camera ở trial đầu trải khoảng **109,52°** quanh trục image-up theo phép đo chẩn đoán. Con số này không phải độ phủ vật thể chính xác, nhưng cùng ảnh renderer cho thấy thiếu góc phía sau. Bình đen, nhiều vùng trơn/phản chiếu, ít điểm theo dõi; điểm khớp 2D/nền và số camera đủ không bảo đảm bề mặt vật thể đủ. Chưa chứng minh mọi cấu hình khác đều thất bại; các lượt hiện có chưa đáp ứng nghiệm thu vật thể hoàn chỉnh.

## Kết quả GLB và máy thật

Trial đầu: **1.901.556 byte**, 24.002 vertices, 36.659 triangles, texture PNG **2048×2048** nhúng. Native CPU mất **232,907 s**; quan sát RSS lớn nhất **581,60 MiB**. Đã thấy model bị ngược do world coordinates của COLMAP, thêm đổi hướng theo camera; bản `oriented_01/model.glb` giữ nguyên buffer hình học/texture và qua validator.

Job API/worker thật (lần native độc lập, có thể khác số điểm/mesh do tính toán native): **1.901.148 byte**, **26.425 vertices / 40.320 triangles**, PNG 2048×2048 nhúng. SHA-256:

```text
ee3ca1bb1fa8a9b0c93fabd87ead05904ce9966a02ef4e462095d24f206831b6
```

Native mất **245,234 s**; dense **191,109 s**; sampled RSS lớn nhất **582,84 MiB**. Upload và chọn khung có log riêng, không gộp vào thời gian native này. Máy lúc bắt đầu trial đầu có RAM khả dụng **2,68 GiB**, tổng Windows dùng được **13,69 GiB**, đĩa trống **42,9 GiB**. Không cam kết thời gian cho mọi video.

- Khronos validator: **0 errors, 0 warnings** cho GLB trial đầu, bản upright và GLB của job thật.
- Chrome headless dùng profile thử mới đã phát sự kiện load và chụp 3 góc. Lần đầu chạy trong sandbox bị lỗi GPU; lần CLI dump-dom tiếp theo chụp quá sớm nên chưa được tính PASS. Helper CDP mới đợi `modelLoaded=true` thật rồi chụp, giữ các lượt lỗi để đối chiếu.
- **TECNO CM5 / Android 16, thiết bị thật**: nhập GLB qua USB/SAF, mở lên `Mô hình sẵn sàng`, xoay, phóng to và reset. Đã mở liên tiếp ba bản test có nhãn `CMP177_M4_…`; bản job thật là **`CMP177_M4_REAL_JOB_03`**. Đối chiếu hash file trong kho Android khớp đúng SHA-256 ứng viên API trước khi review.
- GLB mở được nhưng còn như vỏ/mặt trước, rách/thiếu lưng/đỉnh/đáy và chưa tái hiện đủ hình dạng chiếc bình. Đã gửi review thật với `loaded=true, accepted=false`; API trả **failed / MODEL_VISUAL_REJECTED**, model công bố là null, GET model sau reject trả 409. Bản thử vẫn nằm trong work directory và thư viện để xem lại.
- Đã sao lưu trước thao tác: **344.459.264 byte / 85 tệp**. **84 tệp dữ liệu người dùng cũ giữ nguyên SHA-256**; chỉ marker runtime Android `files/profileInstalled` tự thay đổi khi mở app. Ba model test là dữ liệu thêm mới. Không uninstall/clear data, không sửa file/mô hình người dùng cũ, không đổi cài đặt mạng hay hệ thống giữ sáng.

Đây là **API TestClient → worker/native thật → tải bytes thật**, rồi **USB nhập vào app hiện có**, không phải quay/upload/tự tải qua màn hình Android real end-to-end. Màn hình video hiện vẫn khóa server MOCK của Mốc 2. Không tuyên bố đã chuyển app sang backend real hoặc hoàn thành Mốc 5.

## Chạy lại

Đọc [Mốc 3](scan-pipeline-m3.md) để chuẩn bị một thư mục video mới. Dùng thư mục output chưa tồn tại, giữ nguyên các trial cũ:

```powershell
& '.venv3d/Scripts/python.exe' tools/photogrammetry/run_pipeline.py --images local_data/test_runs/scan_pipeline_m3_recheck_01/video/images --output-dir local_data/test_runs/m4_new_trial --max-side 1280 --threads 2
```

Giới hạn đặt trong process environment (file `.env.example` không tự nạp): `SCAN_RECONSTRUCTION_MEMORY_MIB=1536`, `SCAN_RECONSTRUCTION_MIN_AVAILABLE_MIB=1024`, `SCAN_RECONSTRUCTION_STEP_TIMEOUT_SECONDS=900`, `SCAN_MIN_REGISTERED_RATIO=0.8`, `SCAN_MIN_SPARSE_POINTS=100`, `SCAN_MAX_REPROJECTION_ERROR=4`, `SCAN_TIMEOUT_SECONDS=7200`. Matcher chỉ đổi tường minh bằng `--matcher sequential`; không hạ ngưỡng camera chỉ để báo PASS.

Backend thật khi thử riêng cần `SCAN_PIPELINE_MODE=real`, data directory riêng chưa chứa job MOCK, cùng cấu hình API/worker, `SCAN_VIDEO_SAMPLE_FPS=6`, `SCAN_MAX_VIDEO_FRAMES=50`. Chạy API một worker Uvicorn và một `python -m backend.worker`. Không đổi server MOCK đang dùng trên cổng 8012; app hiện sẽ từ chối server real đúng thiết kế Mốc 2.

## Kiểm thử và phần còn lại

```powershell
& '.venv3d/Scripts/python.exe' -m pytest backend/tests tools/photogrammetry/tests -q
```

Báo cáo có cấu trúc: [scan-pipeline-m4.json](verification/scan-pipeline-m4.json). **Kiểm thử cuối PASS 143/143 trong 124,32 s** trên backend và công cụ photogrammetry; `git diff --check` PASS. Nhóm kiểm tra mới gồm gate camera/points/reprojection, timeout/RAM/dừng decoder, khóa một lần dựng, root rotation không đổi geometry/texture, preview/download/review theo hash, reject model thiếu chất lượng và phục hồi chờ review sau restart. Cờ `image_undistorter --num_threads 2` cũng đã chạy độc lập thành công bằng COLMAP đang cài. Các test điều khiển dùng fixture/mock có nhãn; không coi 143 tests này là bằng chứng mọi video đều scan được.

Không build/analyze Flutter lại trong mốc này vì không đổi mã Flutter/Java/dependency. Native tools, endpoint review và Android import đã được kiểm tra như mô tả, không suy diễn thành kiểm thử UI real end-to-end. Đây là **checkpoint Mốc 4 chưa đạt chất lượng**, không phải commit tuyên bố nghiệm thu xong mốc.

Theo chỉ đạo sau báo cáo baseline, tiếp tục **chỉ video hiện có** và cho phép thử bề mặt ước lượng có nhãn để xoay xem quanh vật. Các bản quan sát/ước lượng giữ riêng và ghi provenance, không trình bày phần khuất là bề mặt đo được. Chi tiết, kết quả mới và giới hạn nằm trong [báo cáo tiếp tục Mốc 4](scan-pipeline-m4-refinement.md). Chỉ khi nghiệm thu Mốc 4 mới chuyển sang Mốc 5.
