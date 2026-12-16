# Mốc 3 — Tiền xử lý video thật

Ngày kiểm thử: **17/12/2026**. Nhánh `feature/scan-pipeline`. Mốc này xuất ảnh JPEG và báo cáo; **chưa dựng 3D, chưa có GLB scan thật**. App/server đang chạy vẫn thuộc luồng MOCK của Mốc 2. Không đổi viewer hoặc cài lại app trong mốc này.

## Công nghệ và thay đổi

Dùng lại Python **3.12.10**, FFmpeg **9.0.2** từ `imageio-ffmpeg 0.8.2`, `opencv-python-headless 4.13.0.92`, NumPy **2.5.5**, psutil **7.2.2**, pytest **9.2.0**. Backend FastAPI **0.167.0**, Uvicorn **0.56.0**. Không thêm dependency, cloud, API trả phí hoặc CUDA.

| File | Thay đổi |
| --- | --- |
| `backend/config.py`, `.env.example` | Gom cấu hình tài nguyên và tiêu chí chọn khung; mặc định 40 khung, trần 80, cạnh dài 1280 px, tối đa 1600 px |
| `backend/video.py` | FFmpeg xuất JPEG bằng argv, không qua shell; giữ autorotation, không phóng lớn ảnh nhỏ; SIFT/homography và đồ thị chuỗi khung theo thời gian; kiểm tra chất lượng, khung trùng, độ phủ thời gian; báo cáo lỗi và giữ bằng chứng |
| `backend/store.py`, `worker.py` | Lưu cấu hình video theo job và chuyển đúng cấu hình cho subprocess; chỉ chuyển sang pipeline kế tiếp khi đủ ảnh; MOCK tiếp tục tách biệt |
| `backend/tests/test_video.py` | Kiểm thử codec, số/thứ tự khung, provenance, các giới hạn, lỗi, tài nguyên và đồ thị chọn khung |
| `README.md`, báo cáo này | Cách chạy độc lập và phân biệt chọn khung với dựng mô hình |

Git trong phiên: bắt đầu từ `de44596` với working tree sạch. Commit `c967d2d` đã xuất hiện trong lúc triển khai, chứa phần đầu của Mốc 3; giữ nguyên commit đó và hoàn tất phần kiểm thử/tài liệu trong commit bàn giao tiếp theo. Không sửa lịch sử/merge main.

## Luồng chọn khung

1. Đọc `source.video` và `inputs.json` của thư mục job **mới**; đối chiếu SHA-256 trước xử lý. Giới hạn video gốc 250 MiB, tối đa 60 giây, cạnh ngắn ≥320 px, tối đa 4K. Probe có timeout và kiểm tra một khung giải mã được.
2. Từ chối clip dưới 6 giây ở bước tiền xử lý. Lấy mẫu đều bằng FFmpeg, mặc định 4 fps; tối đa 6 fps. FFmpeg chỉ dùng CPU, không lấy audio/subtitle/data. Lưu chính xác `ffmpeg_command.json` và stderr `ffmpeg.log` theo job.
3. Phân tích vùng giữa 80% ảnh, ở cạnh dài ≤640 px: Laplacian để ước lượng độ rõ, sáng/cháy sáng và SIFT. Loại khung thiếu chất lượng; so thumbnail toàn chuỗi để giảm khung lặp gần như giống hệt nhau. Đây là heuristic, **không tách vật khỏi nền**.
4. Chia video thành tối đa 40 ô thời gian theo cấu hình; mỗi ô chọn tối đa một khung. Xét cạnh nối các khung cách nhau ≤3 giây: ≥12 inlier, vùng phân bố điểm ≥3% ROI, dịch chuyển trung vị ≥2,5 px ở ảnh phân tích. Tìm đường đi qua đồ thị thay vì chọn tham lam rồi mắc kẹt ở khung khó khớp. Lưu các cặp đã thử và kết quả vào `incomingMatches`.
5. Mặc định yêu cầu ≥30 khung trong cùng chuỗi và trải ≥60% thời lượng. Không đủ thì `failed`, `selectedCount=0`, kèm `provisionalSelectedCount` và lý do loại từng khung. Ảnh ứng viên vẫn được giữ trong `video_candidates/`; không công bố `images/` khi chất lượng fail.
6. Khi đạt, sao chép vào `images_tmp/`, kiểm tra lại hash nguồn rồi công bố `images/0001.jpg…`, cập nhật manifest ảnh với SHA-256, dung lượng, kích thước và mốc thời gian. Kết quả là `frames_ready`, `outputKind=selected_frames`, `reconstructionStatus=not_run`; không tạo GLB.

Ngân sách mặc định: 2 thread, 180 giây, RSS của tiến trình tiền xử lý và cây con 1024 MiB. Deadline được kiểm tra giữa các bước/cặp khớp; RSS lấy mẫu tối đa 5 lần/giây, nên `peakTreeRssMiB` là đỉnh **quan sát được**, không phải đỉnh tuyệt đối hay hard limit của OS. Worker có deadline ngoài và Windows Job Object để dừng cây tiến trình. CLI cũng dừng decoder do chính nó tạo nếu timeout/lỗi. Không đóng ứng dụng người dùng. Tệp ứng viên/log được giữ để chẩn đoán; chỉ dọn thư mục `images_tmp` do lần chạy đó tạo nếu chưa công bố được.

## Cấu hình và chạy độc lập

`.env.example` là tài liệu; chương trình không tự nạp `.env`. Đặt biến môi trường của PowerShell hoặc truyền CLI. Mặc định:

```dotenv
SCAN_MAX_VIDEO_FRAMES=40
SCAN_MIN_VIDEO_FRAMES=30
SCAN_VIDEO_SAMPLE_FPS=4
SCAN_MIN_VIDEO_SECONDS=6
SCAN_MAX_VIDEO_SECONDS=60
SCAN_MAX_SIDE=1280
SCAN_THREADS=2
SCAN_VIDEO_TIMEOUT_SECONDS=180
SCAN_VIDEO_MEMORY_MIB=1024
```

Có thể thử mục tiêu 30–50 khung, tối đa 80; sample fps 1–6, cạnh dài 640–1600 px. Không hạ tiêu chí chỉ để báo PASS. Clip tổng hợp nhỏ trong kiểm thử lịch sử dùng minimum=12 tường minh; nghiệm thu video người dùng dùng minimum=30. Các ngưỡng chất lượng nằm trong `VideoQuality` ở `backend/config.py`.

Để thử một video mới, chạy từ root project. Thay `$sourceVideo` bằng đường dẫn video gốc; chọn thư mục output chưa tồn tại. Không chạy vào job MOCK đã hoàn thành hoặc thư mục chứa bằng chứng cũ.

```powershell
$sourceVideo = 'C:\duong_dan\video.mp4'
$jobFolder = Join-Path $PWD 'local_data/test_runs/m3_user_01'
if (Test-Path -LiteralPath $jobFolder) { throw 'Output da ton tai; chon thu muc moi' }
New-Item -ItemType Directory -Path $jobFolder | Out-Null
Copy-Item -LiteralPath $sourceVideo -Destination (Join-Path $jobFolder 'source.video')
$hash = (Get-FileHash -LiteralPath $sourceVideo -Algorithm SHA256).Hash.ToLowerInvariant()
$manifest = @{ source='video'; video=@{sha256=$hash}; images=@() }
[IO.File]::WriteAllText((Join-Path $jobFolder 'inputs.json'), ($manifest | ConvertTo-Json -Depth 5), [Text.UTF8Encoding]::new($false))
& '.venv3d/Scripts/python.exe' -m backend.video --folder $jobFolder
```

CLI ghi `VIDEO_…` và exit code 1 khi fail; exit 0 chỉ xác nhận chọn ảnh đạt tiêu chí. Hoặc thay lệnh cuối ở trên bằng cấu hình thử sau, khi thư mục vừa chuẩn bị **chưa được xử lý**:

```powershell
& '.venv3d/Scripts/python.exe' -m backend.video --folder $jobFolder --max-frames 50 --min-frames 30 --sample-fps 6 --max-side 1280 --threads 2
```

Dùng **thư mục mới cho mỗi lần chạy**. CLI từ chối ghi đè kết quả cũ. Không bật worker real để thử riêng Mốc 3: worker real lịch sử còn nối sang dựng hình, thuộc nghiệm thu Mốc 4.

## Video thật hiện có

Dùng đúng video mới người dùng đã upload từ điện thoại, job gốc `c9eae7a8-be8b-4c50-b718-5ad2fa4f89fa`: **76.186.784 byte, 17,67 giây, 30 fps**. Stream metadata 2560×1440, có xoay dọc; ảnh giải mã đúng chiều 720×1280. SHA-256:

```text
33899cbb6d20bd81dd47c6a2a1d659c25cc3c783a2982c381ddb9e7bbbaf02c2
```

Chỉ chạy trên bản sao mới trong `local_data/test_runs/scan_pipeline_m3/`. Video gốc, manifest và job MOCK cũ giữ nguyên. Có kiểm tra lại hash nguồn sau thử. Các kết quả mẫu của job cũ không được dùng làm bằng chứng dựng hình.

| Lượt | Lấy mẫu / mục tiêu / tối thiểu | Ứng viên | Chuỗi tạm tốt nhất | Khoảng thời gian phủ | Kết quả |
| --- | --- | ---: | ---: | ---: | --- |
| Bộ chọn cũ, `baseline_video` | 3 fps / 40 / 12 | 53 | 15 | 7,33 s | FAIL `VIDEO_POOR_COVERAGE` |
| Bản mới, `final_default` | 4 fps / 40 / 30 | 71 | 17 | 7,50 s | FAIL `VIDEO_INSUFFICIENT_VIEWS` |
| Chỉ tăng mật độ, `sample_fps_6` | 6 fps / 40 / 30 | 106 | 26 | 13,33 s | FAIL `VIDEO_INSUFFICIENT_VIEWS` |
| Giữ 6 fps, tăng mục tiêu, `sample_fps_6_target_50` | 6 fps / 50 / 30 | 106 | **34** | **13,83 s** | **PASS tiền xử lý**, `frames_ready` |

Bản mặc định hoàn tất chẩn đoán trong **14,36 s**, RSS cây tiến trình quan sát **127,84 MiB**; 6 fps mất **18,828 s**, RSS **128,31 MiB**. Đây là số đo trên máy hiện tại, không cam kết thời gian cho mọi clip.

Lượt đạt với mục tiêu 50 mất **20,141 s**, RSS quan sát **127,70 MiB**. Các ngưỡng độ rõ, inlier, spread, motion, minimum=30 và độ phủ giữ nguyên so với lượt 6 fps / 40; chỉ tăng mục tiêu, làm các ô thời gian hẹp hơn để giữ thêm góc nhìn. Đã kiểm tra **34/34 ảnh** tồn tại, hash khớp manifest và khác nhau, JPEG giải mã được 720×1280; mọi cạnh nối trong chuỗi đạt ngưỡng. `images/` có đúng 34 ảnh, không còn `images_tmp`, không có GLB. Đã xem ảnh contact sheet đại diện: vật thể vẫn trong khung, có thay đổi góc nhìn; không suy ra camera/geometry 3D từ quan sát này.

Bằng chứng cụ thể ở lượt mặc định:

- Hai khung 7,75 s và 8,75 s có sharpness **8,11 / 8,28**, dưới ngưỡng tương đối **10,2035**.
- Khung 9,00 s có cặp tốt nhất 29 inlier nhưng spread **0,0238 <0,03**; 9,25 s là 26 inlier, spread **0,026**. Điểm chỉ tập trung trên vùng nhỏ nên không đủ điều kiện nối.
- Khung 10,50 s chỉ 10 inlier, 12,25 s chỉ 8; từ 14,00–15,00 s cặp tốt nhất có 5–11 inlier, dưới ngưỡng 12. Cặp đã thử có thể xem đầy đủ ở `incomingMatches` trong report.
- Video cho thấy bình đen có vùng trơn/phản chiếu, nền thay đổi. Đây là yếu tố rủi ro nhìn thấy; chưa chứng minh vật thể không thể dựng được. Phép đo hiện tại là tương ứng **2D của ROI có cả nền**, chưa phải kết quả ghép camera 3D.

Không chạy COLMAP/OpenMVS, không tạo GLB, không thay GLB mẫu vào video bị từ chối. Giữ ảnh ứng viên để Mốc 4/chẩn đoán có thể đối chiếu. Dữ liệu mới chưa đạt cấu hình mặc định 4 fps / 40, nhưng đã đạt **tiền xử lý với 6 fps / 50**; không tuyên bố hoàn thành scan vật thể thật. Bộ 34 ảnh này là đầu vào sẵn có để thử Mốc 4 sau khi người dùng duyệt. Cấu hình mặc định chưa bị đổi ngầm; thử job thật tiếp theo với video này cần đặt tường minh `SCAN_VIDEO_SAMPLE_FPS=6`, `SCAN_MAX_VIDEO_FRAMES=50` ở cả API/worker để snapshot đúng cấu hình.

## Kiểm thử và phạm vi bàn giao

Các lệnh kiểm thử dùng dữ liệu tạm độc lập, không đụng dữ liệu TECNO hoặc SQLite job đang chạy:

```powershell
& '.venv3d/Scripts/python.exe' -m pytest backend/tests -q --basetemp local_data/test_runs/scan_pipeline_m3/pytest_all --junitxml=local_data/test_runs/scan_pipeline_m3/pytest_all.xml
```

**PASS 104/104** trong **121,65 s** trên mã bàn giao. Kết quả có cấu trúc: [scan-pipeline-m3.json](verification/scan-pipeline-m3.json). Bằng chứng thô ở `local_data/test_runs/scan_pipeline_m3/`, không commit video, JPEG, GLB hay log vào Git. Những lần chạy fail cũ được giữ nguyên. Không build/cài APK mới và không chạy lại thử nghiệm giao diện trên điện thoại trong Mốc 3 vì không thay mã Flutter/Java/viewer.

| Nhóm kiểm tra | Kết quả |
| --- | --- |
| Tiền xử lý video (`test_video.py`) | **23 PASS**: codec thật, thứ tự/hash/kích thước, không upscale, default 30–40 khung; dữ liệu quá ngắn/mờ/hỏng/tĩnh, thiếu tương ứng, khung lặp, giới hạn 80/1600, timeout dừng decoder, RAM, cấm ghi đè, cấu hình job, API và worker |
| Video MOCK (`test_video_mock.py`) | **21 PASS**, truyền nhận mẫu vẫn có nhãn, không bị đổi thành scan thật |
| API/backend lịch sử (`test_backend.py`) | **31 PASS** bằng fixture/mock riêng |
| Lưu trữ (`test_filesystem.py`) | **6 PASS** |
| Meshy lịch sử (`test_meshy.py`) | **23 PASS** bằng mock; không gọi cloud/tiêu credits |
| `pip check` | PASS, không dependency hỏng; không cài gói mới |
| `git diff --check` | PASS |
| Video thật, nguồn giữ nguyên | SHA-256 gốc không đổi; job cũ vẫn `mock/completed` |

**Kết luận: Mốc 3 PASS trong phạm vi tiền xử lý.** Bộ 34 khung thật ở `local_data/test_runs/scan_pipeline_m3/sample_fps_6_target_50/images/`; báo cáo cùng thư mục là `video_report.json`. Scan/dựng GLB thật chưa nghiệm thu.

Giới hạn: chọn khung đạt tiêu chí không chứng minh người quay đi đủ 360°, vật đứng yên, có parallax 3D hoặc vật thể được tách nền. Video phẳng/pan có thể vượt selector; fixture pan 2D chỉ kiểm tra thuật toán/codec. Camera đăng ký, geometry, texture và mở GLB thật phải kiểm chứng riêng ở **Mốc 4**. Dừng sau báo cáo và commit Mốc 3, chờ người dùng duyệt.

## Kiểm thử lại trước khi bắt đầu Mốc 4

Theo yêu cầu tiếp theo của người dùng, đã kiểm thử lại commit **`645083c`** trước khi viết mã/chạy dựng hình Mốc 4: backend **104/104 PASS trong 122,38 s**. Chạy lại video thật vào thư mục mới chọn đúng **34 ảnh 720×1280**, toàn bộ manifest/hash từng ảnh khớp lần bàn giao. Thời gian tiền xử lý **19,484 s**, RSS cây tiến trình quan sát **128,09 MiB**. Video và manifest gốc không đổi; không tạo GLB trong phép thử Mốc 3. [Kết quả kiểm thử lại](verification/scan-pipeline-m3-retest.json). Bằng chứng local: `local_data/test_runs/scan_pipeline_m3_recheck_01/`.
