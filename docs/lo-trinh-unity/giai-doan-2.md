# Giai đoạn 2 — Tái tạo từ ảnh thật: chưa đạt

**Bộ cốc sọc do người dùng cung cấp:** 9 PNG gốc 128 × 128. Pipeline mặc định chặn ở ngưỡng 320 px. Chẩn đoán riêng bằng SIFT và ALIKED/LightGlue vẫn không đăng ký được camera và chưa sinh GLB. [Báo cáo thử bộ cốc sọc](kiem-thu-coc-soc-20261216.md)

**Lượt kiểm thử tiếp theo ngày 16/12:** bộ 8 ảnh gốc vẫn FAIL. Bộ 9 ảnh công khai dựng được GLB mới và luồng Meshy mock qua USB trên TECNO đã lưu đúng tệp. [Kết quả và bằng chứng kiểm thử](kiem-thu-giai-doan-2-luot-moi-20261216.md)

**Meshy v2:** đã thêm luồng AI chọn 1–4 ảnh từ bộ tối đa 9 ảnh. Đã kiểm thử bằng mock, chưa xác nhận tạo GLB thật. [Báo cáo CMP177 và cách cấu hình backend](giai-doan-2-meshy-v2.md)

**Bổ sung gói 16/12:** đã [thêm đọc EXIF camera/tiêu cự bằng exif 3.3.0 và thử trên cả 8 ảnh](danh-gia-pubdev-20261216.md). Chức năng chỉ đọc thông tin ảnh; không thay pipeline ghép camera và không đổi trạng thái FAIL.

**Khảo sát lại 16/12/2026 sau Giai đoạn 3:** [phương án khả thi, giới hạn 8–9 ảnh, video và vai trò model_viewer_plus](khao-sat-kha-thi-giai-doan-2-20261216.md). Giai đoạn 2 vẫn FAIL; phép thử bổ sung lớn nhất 4 camera nhưng chỉ 3 điểm. Giai đoạn 3 đã PASS độc lập với đối chứng. Các mốc bên dưới là lịch sử.

**Kiểm thử lại 15/12/2026:** đã sửa helper DLL/PATH bị Unity portable làm phình và lỗi mất EXIF tiêu cự khi resize. **75 tests Python đạt**, đối chứng COLMAP/OpenMVS 9 ảnh dựng GLB mới đạt kiểm tra cấu trúc. Bộ 8 ảnh người dùng vẫn **FAIL tại SfM**: nhóm lớn nhất 3/8 camera; mask vật thể 2048 px giữ 0 camera. [Báo cáo và bằng chứng lượt mới](kiem-thu-lai-giai-doan-2-20261215.md). Không thay thế bằng model đối chứng.

## Báo cáo tổng hợp công nghệ, cách giải quyết và kiểm thử

Cập nhật ngày 14/12/2026 theo yêu cầu ghi báo cáo từng giai đoạn. **Trạng thái nghiệm thu: chưa đạt GLB nhận ra vật thể người dùng.** Phần mã và công cụ đã có bằng chứng kiểm thử; không dùng số tests đạt để thay tiêu chí chất lượng dựng hình.

| Công nghệ thực sự đã dùng | Mục đích |
| --- | --- |
| Python 3.12.10 | Điều phối CLI, ghi manifest/hash, log/thời gian/RAM và kiểm tra đầu ra |
| COLMAP 4.2.1 Windows CPU/no-CUDA | SIFT/DSP-SIFT, guided matching, camera và sparse reconstruction |
| OpenMVS 2.4.0 Windows CPU | Nhận camera từ COLMAP, tạo dense cloud, mesh và texture khi đủ điều kiện |
| Pillow 13.0.0 | Hướng EXIF, bản sao resize, kiểm tra ảnh và mask nhị phân |
| SQLite/struct | Đọc database matches và model camera, không sửa dữ liệu nguồn |
| psutil 7.2.2 | Đo RSS cây tiến trình và kiểm soát tài nguyên |
| GLB/glTF 2.0 và Khronos validator | Đóng gói texture, kiểm tra cấu trúc mô hình đã dựng |

Flutter/FastAPI/Unity không tham gia dựng trong các thí nghiệm CLI độc lập của giai đoạn này. Luồng video bổ sung dùng FFmpeg/OpenCV trên backend, đã báo riêng tại [báo cáo triển khai 9 ảnh/video](giai-doan-2-trien-khai-9-anh-video.md); chưa có video vật thể thật để nghiệm thu.

| Vấn đề | Cách đã giải quyết/thử | Kết quả có bằng chứng |
| --- | --- | --- |
| Cần chứng minh bộ công cụ CPU chạy được | Tái dựng mới đúng 9 JPG Sceaux công khai, không dùng camera/mesh có sẵn | 9/9 camera, OpenMVS hoàn tất, GLB 99.880 tam giác; Khronos 0 errors/0 warnings. Chỉ là đối chứng công cụ |
| Bộ 8 ảnh người dùng thất bại ở camera | Đối chiếu hash; audit đủ 28 cặp; không cộng camera của các model rời | Cấu hình mặc định 0 camera; lượt chi tiết cũ có hai model 3 camera, không có model đủ điều kiện |
| Nghi điểm ghép bị nền laptop/bàn chi phối | Thêm mask SIFT và đối chứng mask trắng; ROI điện thoại có biên dư, giữ nguyên ảnh gốc | 1600 px chỉ cặp 5–6 có 22 inliers, 0 camera; đối chứng toàn ảnh giữ 3 camera |
| Nghi mất chi tiết do resize | Tăng ROI run lên 2048 px, giữ DSP-SIFT/guided matching và CPU 2 luồng | Cặp 5–6 tăng thành 37 inliers nhưng vẫn 0 camera; sáu ảnh cô lập |
| Tránh nhầm nền/cảnh công khai là vật thể người dùng | Tách nguồn dữ liệu và kết quả, giữ model=null cho phiên failed | Không xuất GLB thay thế; không đưa nhóm camera sai/thiếu vào dense để báo thành công |
| Tránh mất ảnh trong quá trình thử | Chỉ đọc ảnh, output mới cho mỗi lượt, hash trên máy và TECNO | Cả 8 hash giữ nguyên; không gỡ app hoặc xóa ảnh để chạy CLI |

**Kiểm thử liên quan:** 12 tests công cụ SfM/mask đạt; ba lượt bổ sung trên đúng 8 ảnh được audit độc lập. Các số 61 Python/50 Flutter của bản tự kết nối là kiểm thử phần mềm toàn project, không phải 61/50 lần dựng vật thể thành công. Không có kiểm thử Unity thành công ở Giai đoạn 2.

**Số đo quan trọng:** ROI 1600 px 25,234 s, peak RSS cây process lấy mẫu 945,40 MiB; ROI 2048 px 35,562 s, 1511,87 MiB. Không có dấu hiệu OOM trong hai lượt này. Chi tiết nguồn dữ liệu, ma trận matches, giới hạn của mask và lệnh tái chạy nằm tại [phép thử 8 ảnh](giai-doan-2-thu-8-anh-loai-nen-20261214.md), [verification](../verification/giai-doan-2-8-anh-20261214.json).

**Điều kiện còn thiếu:** một model camera và bề mặt/texture hợp lệ từ chính dữ liệu vật thể người dùng. Với phạm vi hiện vẫn chỉ 8 ảnh cũ, chưa có bằng chứng đạt điều kiện này. Không tự đổi tiêu chí nghiệm thu. Cập nhật 14/12: người dùng đã yêu cầu triển khai Giai đoạn 3 và kiểm thử; [báo cáo Giai đoạn 3](giai-doan-3.md) ghi source viewer riêng bằng dữ liệu đối chứng có nhãn, không đổi trạng thái Giai đoạn 2 thành đạt.

---

**Mới nhất 14/12/2026:** người dùng yêu cầu chỉ tiếp tục với 8 ảnh cũ. Đã [thử mask vùng điện thoại và tăng độ phân giải](giai-doan-2-thu-8-anh-loai-nen-20261214.md), không có model camera đủ dùng. Chưa tạo GLB vật thể; không yêu cầu chụp thêm trong lượt này và không chuyển Unity.

**Cập nhật yêu cầu 13/12/2026: chụp thủ công tối đa 9 ảnh.** Đã phân tích đủ 28 cặp của bộ 8 ảnh trong [báo cáo bổ sung](phan-tich-8-anh-va-phuong-an-9-anh-video.md). Sau khi báo cáo, đã [triển khai giới hạn ảnh và luồng một video](giai-doan-2-trien-khai-9-anh-video.md), kiểm thử và cài bản mới. Đối chứng 9 ảnh thật công khai qua OpenMVS; bộ người dùng chưa dựng được. Các log lịch sử dưới đây giữ nguyên kết quả thật; chưa chuyển Unity.

Ngày 13/12/2026, Asia/Saigon. **Chưa đạt tiêu chí hoàn thành Giai đoạn 2 mới.** Đã kiểm tra/chạy lại đúng bộ 8 ảnh điện thoại người dùng cung cấp; chưa có GLB hợp lệ từ bộ này. Không coi mô hình Sceaux công khai là kết quả quét vật thể người dùng và không chuyển sang Giai đoạn 3 Unity.

## Việc đã thực hiện trong lượt này

- Đọc manifest trên TECNO: vẫn là 8 ảnh gốc đã chụp trước, không có ảnh bổ sung. Đối chiếu hash với dữ liệu đã lưu; không thay ảnh trên thiết bị.
- Chạy công cụ dòng lệnh độc lập từ bản sao 8 ảnh, **không gọi Flutter, API hoặc Unity để dựng hình**. Ảnh nguồn đang nằm trong thư mục scan cũ nhưng được đọc như một thư mục ảnh; không tạo/chỉnh trạng thái tác vụ server.
- Giữ OpenMVS Windows CPU 2.4.0 đã xác minh; COLMAP 4.2.1 no-CUDA cung cấp SfM/camera. Không cài lại hay đổi công nghệ dựng hình.
- Thêm `tools/photogrammetry/report_sfm.py` để đọc database và các model sparse, xuất ảnh bị cô lập, cặp matches, nhóm camera, số điểm sparse và reprojection error. Database nguồn mở bằng SQLite URI read-only; chuyển model sang text bằng chính COLMAP vào thư mục output mới. Không cộng số camera ở hai model rời để báo thành công.
- Thêm `tools/photogrammetry/tests/test_sfm_report.py`: **5 tests đạt**, bao gồm ID không liên tục, tên ảnh có khoảng trắng, dữ liệu thiếu/hỏng, giữ nguyên database và từ chối ghi đè output.

## Lệnh thực tế và kết quả

Chạy tại root project bằng PowerShell:

```powershell
& .\.venv3d\Scripts\python.exe -u tools\photogrammetry\run_pipeline.py --images local_data\backend\scans\c52724ec-d05b-4e09-b551-2a304167cc66\images --name unity_stage2_user_phone_20261213 --max-side 1280 --threads 2
```

Tên run đã tồn tại thì công cụ từ chối, không ghi đè. Muốn chạy lại dùng tên run mới. Lần này exit 1, log ở `local_data/runs/unity_stage2_user_phone_20261213/`:

Tổng thời gian run **14,547 giây**, peak RSS cây process lấy mẫu **752,7 MiB**; đây không phải toàn bộ RAM hệ thống hoặc giới hạn RAM cứng.

| Bước | Kết quả thực tế |
| --- | --- |
| Chuẩn bị | Đọc 8 ảnh gốc, tạo bản sao cạnh dài tối đa 1280 px; không sửa ảnh nguồn |
| 01_features | Exit 0, 6,594 giây; peak RSS cây process lấy mẫu 752,7 MiB |
| 02_matching | Exit 0, 3,015 giây |
| 03_sparse | Exit 1, 0,562 giây; không tìm được cặp khởi tạo phù hợp, không có sparse model được giữ |
| Dense/mesh/texture/GLB | Chưa chạy vì thiếu model camera hợp lệ |

Đây là thất bại trước OpenMVS dense, không phải bằng chứng máy CPU thiếu khả năng dựng 3D. Không đề xuất mua GPU hay chuyển máy mạnh chỉ dựa trên lỗi này.

Kiểm tra camera của run mặc định mới và thử nghiệm nâng cấu hình đã có:

```powershell
& .\.venv3d\Scripts\python.exe tools\photogrammetry\report_sfm.py --run-dir local_data\runs\unity_stage2_user_phone_20261213 --output-dir local_data\user_checks\unity_stage2_20261213\default_audit
& .\.venv3d\Scripts\python.exe tools\photogrammetry\report_sfm.py --run-dir local_data\user_checks\20261212_camera\detail_sfm --output-dir local_data\user_checks\unity_stage2_20261213\detail_audit
```

Output audit cũng phải là thư mục mới. Run mặc định không giữ camera nào. Thử nghiệm DSP-SIFT/guided matching trước đó giữ hai model 3 camera, nhóm ảnh 2–3–4 và 5–6–7; ảnh 1 không có cặp ghép được kiểm chứng, ảnh 8 có matches nhưng chưa đăng ký camera. Nhóm lớn nhất 3/8 thấp hơn ngưỡng 7/8 hiện tại. Reprojection error của một nhóm nhỏ không chứng minh hình dạng đầy đủ của cả vật thể.

Kiểm thử công cụ báo cáo:

```powershell
& .\.venv3d\Scripts\python.exe -m pytest tools\photogrammetry\tests -q -p no:cacheprovider
```

Lượt thực tế dùng basetemp riêng trong `local_data/test_runs/unity_stage2_sfm_audit_20261213`; **5 passed in 0.28s**. Không chạy lại suite Flutter/backend vì không sửa mã ứng dụng/API trong giai đoạn này.

## Nền/mặt bàn và hướng xử lý

Đã đối chiếu trợ giúp của đúng OpenMVS binary 2.4.0 trên máy: DensifyPointCloud có `--mask-path`, `--ignore-mask-label`, `--estimate-segmentation`, `--estimate-roi`, `--crop-to-roi`; ReconstructMesh có crop-to-ROI và loại thành phần rời/spikes. Đây là các cách có thể thử để tập trung vào vật thể **sau khi có camera/model phù hợp**. Chưa áp dụng hoặc kiểm chứng hiệu quả tách nền cho bộ 8 ảnh này; mask không tự bổ sung góc mặt trước bị thiếu tương ứng và không sửa được chuyển động không nhất quán giữa vật và nền.

Khi có bộ ảnh phù hợp và dựng được model, sẽ cần kiểm tra nền/mặt bàn thật, chọn ROI/mask thích hợp, dựng lại phần liên quan và so sánh ảnh/model. Không tự tuyên bố mesh sạch chỉ vì flag crop mặc định đã bật, không bịt kín mặt khuất rồi gọi đó là bề mặt đã đo.

## Bộ ảnh cần để tiếp tục đạt tiêu chí

Nên chọn giày có hoa văn hoặc tượng nhỏ bề mặt nhám/chi tiết không lặp. Bộ điện thoại đen bóng cầm xoay hiện tại không phải vật mẫu dễ.

1. Đặt vật thể cố định, trong khu vực có thể đi quanh. Giữ ánh sáng tán đều, nền đứng yên.
2. Dùng camera thường trên điện thoại để chụp **bộ mới riêng**, giữ 8 ảnh đang có trong app. Giữ cùng camera 1×, mức zoom/hướng cầm, nét và phơi sáng; không dùng chân dung/xóa phông/filter.
3. Giới hạn **tối đa 9 ảnh thủ công**. Phép thử đề xuất là một vòng 0°, 40°, 80°, 120°, 160°, 200°, 240°, 280°, 320°, nhìn xuống nhẹ, giữ chi tiết chung giữa góc kế tiếp. Không yêu cầu ảnh thứ 10; không bảo đảm đủ overlap hoặc kín mọi bề mặt. Xem [hướng dẫn cập nhật](../chup-anh-3d.md).
4. Không xoay/cầm vật thể và thay bố trí giữa các ảnh. Mặt đáy hoặc mặt không xuất hiện sẽ không được tái tạo đáng tin cậy.
5. Giữ ảnh gốc, copy riêng bộ mới vào `local_data/photos/object_02/` đã chuẩn bị, hoặc cung cấp đường dẫn thư mục khác. Không trộn với ảnh cũ/vật khác.

Hướng dẫn phù hợp với [khuyến nghị thu ảnh của COLMAP](https://colmap.github.io/tutorial.html). Số ảnh là gợi ý thực hành của project, không bảo đảm thành công. [Hướng dẫn chụp đầy đủ](../chup-anh-3d.md).

Sau khi có ảnh mới sẽ chạy độc lập:

```powershell
& .\.venv3d\Scripts\python.exe tools\photogrammetry\run_pipeline.py --images local_data\photos\object_02 --name object02_first_cpu --max-side 1280 --threads 2
```

Chỉ chạy lệnh này khi đã có ảnh. Sẽ kiểm tra theo thứ tự: cặp ảnh → camera/điểm sparse → dense → mesh → texture → GLB hợp lệ → mở xem và đối chiếu vật thật → xử lý nền/ROI. Chỉ sau khi đủ bằng chứng nhận ra vật thể mới báo Giai đoạn 2 đạt.

## File và bằng chứng

Tạo công cụ báo cáo SfM, 5 tests của nó, báo cáo này và `docs/verification/giai-doan-2-unity.json`; README cập nhật trạng thái đang chờ ảnh phù hợp. Log, bản sao ảnh, database và model trung gian trong `local_data/`, ngoài Git. Cấu trúc COLMAP đã đối chiếu với [tài liệu format](https://colmap.github.io/format.html).

Không tạo Unity project, không cài APK, không gửi thêm ảnh qua API, không xóa ảnh hay dùng GLB công khai thay cho bộ người dùng. **Giai đoạn 2 đang chờ bộ ảnh phù hợp, chưa hoàn tất.**
