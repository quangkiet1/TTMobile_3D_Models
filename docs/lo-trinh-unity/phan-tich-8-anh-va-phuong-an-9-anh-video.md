# Phân tích 8 ảnh thật, phép thử 9 ảnh và phương án video

**Ghi chú cập nhật:** đây là báo cáo phân tích trước triển khai. Sau khi cung cấp báo cáo và người dùng yêu cầu tiếp tục, đã [triển khai giới hạn 9 ảnh và luồng video](giai-doan-2-trien-khai-9-anh-video.md). Các câu “chưa triển khai” bên dưới ghi trạng thái tại thời điểm phân tích; số liệu bộ 8 ảnh giữ nguyên.

Ngày 13/12/2026, Asia/Saigon. **Chụp thủ công tối đa 9 ảnh/vật thể**; hướng dẫn 50–70 ảnh cũ hết hiệu lực. Đây là báo cáo phân tích và đề xuất, **chưa triển khai video, chưa sửa giới hạn APK**. Giai đoạn 2 chưa đạt.

## Dữ liệu và nguồn bằng chứng

Đúng 8 ảnh gốc 3048 × 4064, tổng 51.689.786 byte, thứ tự chụp 1–8 tại `local_data/backend/scans/c52724ec-d05b-4e09-b551-2a304167cc66/images/0001.jpg` … `0008.jpg`. SHA-256 cả 8 khớp `local_data/user_checks/20261212_camera/original_manifest.json`. Không sửa ảnh gốc/dữ liệu điện thoại.

Tên ảnh chuẩn bị COLMAP bắt đầu `0000.jpg`; tên chuẩn bị `0001.jpg` là **ảnh gốc số 2**. Mọi số ảnh dưới đây dùng thứ tự gốc 1–8.

- Run mặc định: `local_data/runs/unity_stage2_user_phone_20261213/`, cạnh dài 1280, tối đa 4096 SIFT features, CPU 2 luồng. Đọc report, inputs, database read-only và `03_sparse.log`.
- Lượt chi tiết đã có: `local_data/user_checks/20261212_camera/detail_sfm/`, cạnh dài 1600, tối đa 8192 features, affine/domain-size pooling (DSP-SIFT), guided matching, CPU 2 luồng. Audit lại database và model tại `local_data/user_checks/unity_stage2_20261213/detail_audit/sfm_audit.json`.
- Phân tích bổ sung: `local_data/user_checks/eight_photo_analysis_20261213/analysis.json`, `pairs.csv`, `roi_contact.jpg`, `matches_2_3.png`, `matches_5_6.png`, `focus_crops.png`, `focus_8_edge.png`. Đây là ảnh chẩn đoán cục bộ, không phải kết quả dựng hình.

## Camera đăng ký

| Lượt | Camera trong cùng model | Điểm sparse | Reprojection trung bình |
| --- | --- | --- | --- |
| Mặc định 1280 | 0/8, không giữ model | Không có model | Không áp dụng |
| Chi tiết, model 0 | Ảnh 2, 3, 4: 3/8 | 58 | 0,955 px |
| Chi tiết, model 1 | Ảnh 5, 6, 7: 3/8 | 93 | 0,712 px |

**Hai nhóm rời không phải một model 6 camera.** Lớn nhất 3/8. Ảnh 1 không có cặp qua kiểm chứng hình học; ảnh 8 có cặp với 7 nhưng không đăng ký camera. Cổng kiểm tra project hiện cần 7/8 trong một model; đây không phải định luật rằng dưới 7 ảnh không thể dựng.

Log mặc định: `No good initial image pair found`, `Discarding reconstruction due to bad initial pair`, `Failed to create any sparse model`. Feature extraction/matching exit 0, mapper exit 1; tổng 14,547 giây, peak RSS cây process lấy mẫu 752,7 MiB. Không có dấu hiệu OOM trong run này. OpenMVS dense/mesh/texture chưa chạy do thiếu camera phù hợp; không có GLB bộ này.

## Đủ 28 cặp

Số dưới là **điểm ghép qua kiểm chứng hình học** (`two_view_geometries.rows`), không phải phần trăm overlap hoặc điểm đúng chắc chắn trên vật.

| Cặp gốc | Mặc định | Chi tiết | Cả hai điểm trong vùng điện thoại gần đúng, lượt chi tiết |
| --- | ---: | ---: | ---: |
| 2–3 | 52 | 275 | 3 |
| 2–4 | 55 | 235 | 28 |
| 3–4 | 19 | 104 | 4 |
| 5–6 | 96 | 196 | 33 |
| 5–7 | 37 | 140 | 1 |
| 6–7 | 47 | 147 | 3 |
| 7–8 | 19 | 76 | 0 |

**21 cặp còn lại bằng 0 ở cả hai lượt**, liệt kê đủ:

- 1–2, 1–3, 1–4, 1–5, 1–6, 1–7, 1–8.
- 2–5, 2–6, 2–7, 2–8.
- 3–5, 3–6, 3–7, 3–8.
- 4–5, 4–6, 4–7, 4–8.
- 5–8, 6–8.

Đồ thị ghép chia `{1}`, `{2,3,4}`, `{5,6,7,8}`; không có cầu nối giữa hai nhóm sau. Nhóm thứ ba chỉ đăng ký được 5–6–7. Guided matching có thể bổ sung tương ứng nên số inlier cuối có thể lớn hơn tentative trong bảng `matches` ban đầu. Không suy ra phần trăm overlap từ số inlier.

## Vật thể, nền và độ nét

Khoanh đa giác thủ công gần đúng trên mỗi ảnh rồi đối chiếu tọa độ keypoint với kích thước ảnh database. Đây **không phải segmentation chuẩn hoặc mask đưa vào pipeline**. Điểm trong vùng vật vẫn có thể là phản chiếu/ghép sai; ngoài vùng có thể là tay, laptop, bàn hoặc viền khoanh thiếu.

Cặp 2–3 có **269/275** điểm cả hai đầu ngoài vùng điện thoại; cặp 5–6 là **148/196**; cặp 7–8 là **73/76**, không có cặp điểm nào cả hai đầu trong vùng điện thoại. Hai hình `matches_2_3.png`, `matches_5_6.png` xác nhận nhiều đường nối qua bàn phím/laptop/nền. Tăng features không chứng minh đã tìm được hình học chiếc điện thoại.

| Ảnh | Quan sát trực tiếp và giới hạn kết luận |
| --- | --- |
| 1 | Mặt trước đen bóng, ít chi tiết ổn định, phản chiếu người chụp, nhiễu hạt; vùng loa trên hơi mềm. Cô lập hoàn toàn, nhưng không đủ bằng chứng quy hết cho rung/mờ. |
| 2 | Cạnh/nút còn phân biệt được, nhiễu hạt, diện tích vật rất hẹp; không thấy bằng chứng mờ nặng. |
| 3 | Logo rõ tương đối, phản chiếu và nhiễu; không nối nhóm 5–8, không đủ cơ sở nói mờ nặng. |
| 4 | Cạnh/nút tương đối rõ; chỉ thuộc nhóm 2–3–4. |
| 5 | Cạnh trên mềm hơn 2/4, nhiều hạt; nghi giảm độ nét nhưng chưa tách được thiếu nét/rung/tương phản thấp. Vẫn đăng ký trong nhóm nhỏ. |
| 6 | Cổng sạc nhìn được, chi tiết mềm/nhiễu; cặp 5–6 vẫn có 196 inliers nên mờ không giải thích toàn bộ thất bại. |
| 7 | Cạnh/nút phân biệt được, nền chiếm nhiều; với 5/6 chỉ 1–3 điểm cả hai đầu trong vùng vật gần đúng. |
| 8 | Góc xiên, mặt tối, phản chiếu mạnh, mép có vùng mềm. Chỉ 812 keypoints lượt chi tiết; cặp 7–8 chủ yếu ngoài vật, không đăng ký camera. Chưa đủ bằng chứng nói rung là nguyên nhân chính. |

Đã đo phương sai Laplacian sau Gaussian sigma 0,5 ở cùng kích thước 768 × 1024; vùng điện thoại co biên 5 × 5. Toàn ảnh / vùng điện thoại theo ảnh 1–8: **142,883/136,983; 142,664/182,078; 142,164/146,915; 145,334/246,424; 135,567/164,510; 136,282/206,685; 133,396/139,686; 97,857/83,623**. Đây là năng lượng cạnh bị nhiễu, texture, phản chiếu và vùng đo chi phối; không phải bộ phân loại mờ được hiệu chuẩn. Không đặt ngưỡng tùy ý để nói ảnh nào chắc chắn nét/mờ. Ảnh 8 thấp nhất không chứng minh riêng nó bị rung; nhiều nhiễu có thể đẩy điểm lên cao.

**Nguyên nhân có bằng chứng ủng hộ:** chuỗi tương ứng bị đứt; nhiều ảnh chỉ thấy cạnh mỏng hoặc mặt khác nhau, thiếu góc trung gian có chung chi tiết trên vật; điện thoại đen bóng/trơn phản chiếu thay đổi. Vật được cầm xoay trong khi laptop/bàn không quay theo, không còn một cảnh cứng đứng yên; nền có thể chi phối camera. Độ nét/nhiễu là yếu tố phụ quan sát được, chưa đủ để xếp hạng nguyên nhân tuyệt đối.

## Phép thử thủ công tối đa 9 ảnh

Vật đề xuất: **khối giấy in chữ/hoa văn không lặp, vo lỏng thành khối 3D nhiều nếp, đặt cố định**. Dùng giấy nhám không cán bóng, giữ nguyên các nếp. Đây là mẫu kiểm chứng thật có texture/bề mặt không phẳng, không phải GLB mẫu; hoặc dùng tượng nhám có hoa văn không lặp.

1. Giữ vật, bàn và ánh sáng tán đều đứng yên; người chụp di chuyển quanh vật, không cầm xoay vật.
2. Chụp **9 vị trí trên một vòng: 0°, 40°, 80°, 120°, 160°, 200°, 240°, 280°, 320°**. Chín góc liên tiếp, không chụp riêng từng mặt vuông góc; không lặp góc đầu ở 360°.
3. Camera cao hơn tâm vật, nhìn xuống khoảng 15–25°, cùng khoảng cách; vật trọn khung và chiếm khoảng 60–75%. Dùng camera 1×, cùng hướng cầm, khóa nét/phơi sáng nếu có, dừng tay khi chụp. Giữ nhiều nếp/chữ chung giữa ảnh kế tiếp và ảnh 9–1. Khoảng 40° không tự bảo đảm đủ overlap với mọi vật.
4. Không yêu cầu ảnh thứ 10. Một vòng ưu tiên nối camera quanh vật; mặt đáy và vùng bị che có thể thiếu. Không cam kết kín hoặc chính xác đo lường.

Nguyên tắc cảnh ổn định, texture và overlap phù hợp với [COLMAP Tutorial](https://colmap.github.io/tutorial.html); sơ đồ 9 góc là đề xuất kiểm chứng của project, không phải bảo đảm từ công cụ.

Khi có bộ ≤9 ảnh, kiểm chứng: hash/độ nét → toàn bộ cặp → camera trong **một** model và điểm trên vật → OpenMVS dense → mesh/texture → GLB → xoay đối chiếu vật thật. Với 9 ảnh, cổng đăng ký hiện tại đòi ít nhất 8/9; qua cổng chưa chứng minh model đạt. Cần vật nhận ra được, texture đúng, ghi rõ lỗ/méo/nền thừa và phạm vi bề mặt nhìn thấy. Không kết luận sai số cm khi chưa có đo chuẩn.

Nếu camera đứt hoặc mesh không nhận ra được vật, ghi **thất bại của bộ ≤9 ảnh**, giữ log, không tạo GLB thay thế. OpenMVS cần SfM/camera trước dense ([OpenMVS Usage](https://github.com/cdcseacave/openMVS/wiki/Usage)). Thành công cũ trên 11 ảnh Sceaux không chứng minh giới hạn 9 ảnh hoặc vật này đạt. Hiện chưa có bộ 9 ảnh để kiểm chứng OpenMVS theo yêu cầu mới; không hạ tiêu chí để chạy dense trên các nhóm nền rời rồi báo thành công.

## Video — đề xuất, chưa triển khai

**Người dùng quay một video; thuật toán có thể dùng nhiều hơn 9 khung hình trích từ video.** Giao diện/báo cáo phải hiện rõ cả số video và số frames, không gọi một video 40 frames là “9 ảnh”.

Đầu vào thử đề xuất: một clip khoảng 30–45 giây, 1080p/30 fps, camera 1×. Đi chậm quanh vật đứng yên; có thể nâng góc nhìn nhẹ cuối clip trong cùng lần quay. Giữ vật trọn khung, tránh zoom/đổi ống kính, không chỉ đứng tại chỗ xoay camera hoặc xoay vật trong tay. Chưa đo hiệu năng/tỉ lệ thành công trên TECNO.

Luồng dự kiến trên **Python/FastAPI**:

1. Nhận một clip, giới hạn thời lượng/dung lượng/độ phân giải, FFprobe kiểm tra decoder/rotation metadata. Lưu clip và hash; không cần xử lý audio.
2. FFmpeg giải mã theo luồng, lấy khoảng 2–3 frames/giây (60–135 ứng viên), cạnh dài 1280 cho lượt đầu; không nạp toàn clip vào RAM.
3. Chấm nét/phơi sáng/nhiễu trong vùng vật, loại khung trùng, dùng Python/OpenCV cho keypoints/matching. FFmpeg có [blurdetect](https://ffmpeg.org/ffmpeg-filters.html#blurdetect) và [mpdecimate](https://ffmpeg.org/ffmpeg-filters.html#mpdecimate), nhưng các bộ lọc đó không tự chứng minh đủ hình học dựng 3D.
4. Chọn khoảng **24–60 frames** theo chất lượng, tương ứng RANSAC/phân bố điểm trên vật và chuyển động giữa khung: vừa thêm góc nhìn vừa giữ cầu nối. Không chỉ lấy máy móc mỗi giây một ảnh hoặc chỉ lấy ảnh nét nhất. Timestamp không cho góc quay thật; kiểm tra phủ góc sau SfM. Đoạn mờ gây đứt phải đổi ứng viên trong clip hoặc báo lỗi, không nội suy ảnh giả.
5. COLMAP CPU 2 luồng, ưu tiên khung lân cận và ghép đầu/cuối; exhaustive tập nhỏ làm mốc so sánh. [COLMAP có sequential matching cho video](https://colmap.github.io/tutorial.html#feature-matching-and-geometric-verification); loop detection dựa vocabulary tree phải chuẩn bị riêng, project chưa bật sẵn.
6. Chỉ chuyển OpenMVS khi camera/điểm trên vật hợp lệ; dense → mesh → texture → GLB → kiểm tra như luồng ảnh. Lưu manifest timestamp/hash/điểm chất lượng/lý do chọn bỏ để tái lập.

API video nên riêng, metadata `source=video`, số frames và trạng thái giải mã/chọn khung trước dựng hình. Luồng thủ công cần khóa 9 tại camera, thư viện và server theo loại nguồn. Chỉ backend sinh/đánh dấu frames từ clip đã nhận; không cho client tự khai video để vượt giới hạn. Không hạ mọi frames nội bộ xuống 9. Đây là thiết kế, **chưa có endpoint này**.

Chưa thấy `ffmpeg`/`ffprobe` qua PATH, venv chưa có OpenCV/NumPy; chưa cài phụ thuộc hoặc viết bộ trích video. Máy RAM trống hạn chế: dự kiến một job, CPU 2 luồng, frame cap và đọc theo luồng; hiệu năng cần đo thật.

Video tăng góc gần nhau với **một lần quay**, vẫn có thể thất bại do rung, nén, rolling shutter, thiếu parallax, phản chiếu hoặc vật chuyển động. Không tạo dữ liệu cho mặt chưa nhìn thấy. Nếu giới hạn 9 áp dụng cả đầu vào thuật toán thì nhiều frames không thỏa; yêu cầu hiện tại phân biệt hai luồng.

## Trạng thái

Đã phân tích đúng 8 ảnh, 28 cặp, camera, vùng matches và độ nét; cập nhật hướng dẫn tài liệu tối đa 9 ảnh. **Chưa có model chấp nhận được từ ảnh người dùng; chưa kiểm chứng OpenMVS với 9 ảnh; chưa triển khai video.** APK hiện vẫn có giới hạn chung 150 ảnh và lời hướng dẫn 50–70 cũ; cần sửa ở lượt triển khai, không coi tài liệu là bằng chứng APK đã khóa 9. Không yêu cầu chụp bộ mới trước báo cáo này, không cài/xóa dữ liệu điện thoại, không chuyển Unity.
