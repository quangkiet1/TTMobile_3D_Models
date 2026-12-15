# Giai đoạn 2 — Dựng mesh có texture từ ảnh thật trên CPU

Ngày kiểm chứng: 10/12/2026, Asia/Saigon.

Đã dựng được mô hình mới từ **11 ảnh chụp thật công khai Sceaux Castle**, bằng COLMAP CPU → OpenMVS CPU → đóng gói GLB. Không tải hoặc dùng camera poses, sparse/dense cloud hay mesh dựng sẵn của dataset. Theo yêu cầu mới của người dùng, việc thử bộ ảnh vật thể riêng do người dùng thực hiện sau; chưa tuyên bố chất lượng với vật thể nhỏ hoặc ảnh điện thoại đã được kiểm chứng.

## Bằng chứng và kết quả

| Hạng mục | Kết quả đo thực tế |
| --- | --- |
| Nguồn ảnh | [openMVG/ImageDataset_SceauxCastle](https://github.com/openMVG/ImageDataset_SceauxCastle), Pierre MOULON, Copyright 2012 |
| Revision ảnh | `fde7f5faba555e3c54700477c304488613346a19` |
| Đầu vào | 11 JPG gốc 2832×2128; bản sao tính toán có cạnh dài 1280 px |
| Công cụ | COLMAP 4.2.1 Windows no-CUDA; OpenMVS 2.4.0 Windows CPU, portable |
| Camera đăng ký | 11/11 |
| Sparse | 5.071 điểm |
| Dense | 88.615 điểm; depth maps khoảng 640×472 |
| Mesh GLB cuối | 56.059 vertex (có bản sao tại đường nối UV), 99.952 tam giác |
| Texture | 1 PNG 2048×2048 nhúng trong GLB |
| File cuối | `local_data/runs/demo_sceaux_cpu_02/model.glb`, 6.120.976 byte (~5,84 MiB) |
| SHA-256 | `9dcb8459e691089d53ceb87245b7fc05bb82774ef8b27a3efbe61f58f2c93bf7` |
| Thời gian lượt full | 249,281 giây (~4 phút 9 giây), trước khi sửa lỗi màu bằng chạy lại bước export |
| Texturing/packing sửa lại | 13,531 + 0,640 giây; tổng thời gian xử lý đã đo gồm lượt export sửa khoảng 263,452 giây |
| RAM đo được | Đỉnh RSS cây tiến trình của một bước khoảng 756,32 MiB; lấy mẫu mỗi 0,25 giây |
| Cấu hình CPU | 2 luồng; trích SIFT và matching tắt GPU; dense dùng binary không CUDA |
| Khronos glTF Validator | 0 errors, 0 warnings, 0 infos, 0 hints |
| Xem thực tế | GLB/texture tải được trong model-viewer 4.4.0 trên Edge, phục vụ cục bộ qua loopback |

Các thời gian không tính tải/cài công cụ, điều tra lỗi, thao tác trình duyệt hoặc thử UV không được đo riêng. Không chạy lại SfM/dense sau khi sửa texturing: đã chạy lại đúng các bước xuất thay đổi trên mesh mới dựng của lượt full. Đây là số đo của bộ ảnh thử này, không phải cam kết thời gian cho 50–70 ảnh điện thoại. RSS trên không phải tổng RAM máy, không gồm mọi chi phí hệ điều hành/Python/browser và không phải giới hạn RAM cứng.

Xem [bản ghi kiểm chứng dạng JSON](verification/giai-doan-2.json) để lấy số đo từng bước. Log đầy đủ và mọi lệnh thực thi nằm trong `local_data/runs/demo_sceaux_cpu_02/report.json`, `01_features.log` đến `13_embed_final.log`, cùng log gốc OpenMVS. Ảnh nguồn có `source.json` lưu SHA-256 từng file, được đối chiếu Git blob khi tải.

## Chất lượng quan sát được và giới hạn

Đã thấy hình học mặt tiền/mái công trình cùng màu ảnh thật trên trình xem cục bộ. Mesh còn biên gồ ghề, lỗ và mảng cam tại các mặt không có ảnh quan sát. Bộ ảnh chỉ phủ các mặt nhìn thấy nên kết quả là bề mặt một phần, không phải khối kín 360°, không thể dùng để suy ra kích thước thật theo cm. Trục của mô hình do SfM chọn, chưa tự căn đúng hướng lên hoặc góc nhìn đẹp nhất.

Chưa tách riêng vật thể khỏi nền/bàn. Chưa kiểm chứng vật thể nhỏ, Rubik, ảnh mờ, ảnh thiếu góc hoặc bộ ảnh người dùng. Chưa tích hợp pipeline vào Flutter/backend. Trang chủ Android vẫn ở phạm vi Giai đoạn 1.

Bản thử mặc định chia sẻ camera intrinsics nếu ảnh cùng kích thước, phù hợp bộ ảnh chụp cùng camera/lens/zoom theo hướng dẫn. Chưa bảo đảm bộ ảnh trộn nhiều điện thoại hoặc nhiều lens. Chỉ loại được ảnh trùng file hoàn toàn theo SHA-256; ảnh gần trùng hoặc cùng ảnh mã hóa lại chưa được tự nhận diện. Tối thiểu 8 ảnh khác nhau và 80% camera đăng ký là điều kiện kiểm tra ban đầu, không đảm bảo mô hình đẹp.

## Lỗi thực tế đã xử lý

1. **Tải binary chậm/đứng:** chuyển từ urllib sang curl có timeout, giới hạn tốc độ tối thiểu và đường download tránh cache. Chỉ giải nén sau khi SHA-256 khớp digest của release. Cả hai bộ công cụ đã tải và chạy được, không phải kết luận từ tài liệu.
2. **OpenMVS `--help` không in stdout:** binary Windows ghi trợ giúp trong log và trả mã 1 cho yêu cầu help. Script probe đã thu lại log; không coi riêng mã 1 của help là lỗi DLL. `CreateStructure` không có trong binary này, dù wiki mới có mô tả; pipeline đã dùng COLMAP thực tế.
3. **GLB còn texture bên ngoài:** OpenMVS xuất `textured.glb` kèm PNG. `pack_glb.py` gói đúng bytes ảnh vào buffer GLB, không đổi vertex, indices hoặc UV. `validate_glb.py` từ chối file chưa nhúng texture, file bị cắt hoặc không có tam giác/UV hợp lệ.
4. **Texture đen dù validator cấu trúc đạt:** kiểm tra hình ảnh cho thấy mặc định seam leveling tạo các mảng đen trong vùng mặt mesh trên lượt này. Thử đổi trục V không sửa được và đã loại bỏ hoàn toàn giả thuyết đó khỏi source cuối. Thử texturing với `--global-seam-leveling 0 --local-seam-leveling 0` tạo atlas màu đúng; đã áp dụng cho pipeline, chạy lại export, kiểm tra bytes hình học/UV không đổi, và quan sát mô hình có màu trên trình duyệt. Đổi lại, các đường nối màu có thể thấy rõ hơn.
5. **Viewer native không đọc được GLB trong lần thử:** không dùng nó làm bằng chứng đầu ra hỏng hoặc thành công. Dùng model-viewer cục bộ và validator Khronos độc lập để kiểm tra. Browser connector không khả dụng; quan sát được thực hiện qua cửa sổ Edge trên Windows, không upload mô hình.

Lượt `demo_sceaux_cpu_01` giữ trạng thái failed vì lỗi texture nhúng. Trong lượt `demo_sceaux_cpu_02`, các file `model_before_uv_fix.glb`, `model_uv_trial.glb` và atlas cũ chỉ là bằng chứng điều tra, **không dùng làm kết quả**. Chỉ dùng `model.glb` cuối đã xác minh hash ở trên.

## Công cụ và tệp đã tạo/sửa

- `.gitignore`: loại `local_data/`, `.tools/`, `.venv3d/` khỏi Git.
- `tools/photogrammetry/toolchain.json`: phiên bản, URL release và SHA-256 của hai bộ công cụ.
- `bootstrap.py`: tải, kiểm tra hash và giải nén công cụ portable cục bộ.
- `requirements.txt`: Pillow 13.0.0 và psutil 7.2.2 trong môi trường Python riêng.
- `fetch_demo.py`: chỉ tải ảnh thật của revision đã khóa, ghi nguồn và hash; không tải mô hình hay dữ liệu camera.
- `probe.py`: kiểm tra binary và thu trợ giúp từ log thực tế.
- `support.py`: chuẩn bị bản sao ảnh, loại trùng file và đo subprocess.
- `run_pipeline.py`: SfM CPU → undistort → OpenMVS dense CPU → mesh → texture → GLB nhúng → kiểm tra.
- `pack_glb.py`, `validate_glb.py`: đóng gói và kiểm tra kết quả; không dùng mô hình mẫu thay đầu ra.
- `self_check.py`: kiểm tra ảnh rỗng, ảnh trùng hoàn toàn, JPEG lỗi, GLB bị cắt, texture bên ngoài và bytes hình học/UV không đổi khi đóng gói.
- `check_gltf.cjs`: kiểm tra tùy chọn bằng validator Khronos chính thức, chạy offline sau cài.
- `preview.py`: trình xem phục vụ riêng thư mục kết quả trên 127.0.0.1, dành cho phát triển.
- `docs/chup-anh-3d.md`, tài liệu này, `docs/verification/giai-doan-2.json` và README.

Không sửa mã Dart hoặc thêm dependency Flutter ở giai đoạn này. Các kiểm tra Python đều đạt; không chạy lại analyze/build Flutter vì mã app không thay đổi.

## Chạy thử ngay trên máy hiện tại

Trong VS Code → **Terminal → New Terminal → PowerShell**, tại thư mục project:

```powershell
# Chạy lại từ bộ ảnh công khai; tên thư mục kết quả được tạo theo thời gian.
& .\.venv3d\Scripts\python.exe tools\photogrammetry\run_pipeline.py --images local_data\photos\demo_sceaux
```

Script in đường dẫn `report.json` và `model.glb` của lần chạy. Nếu muốn đặt tên, thêm `--name ten_lan_thu_moi`; tên đã tồn tại sẽ bị từ chối để tránh ghi đè bằng chứng cũ.

Để xem kết quả đã dựng sẵn **từ ảnh thật ở giai đoạn này** (không tính lại mô hình):

```powershell
& .\.venv3d\Scripts\python.exe tools\photogrammetry\preview.py local_data\runs\demo_sceaux_cpu_02\model.glb --label 'Dữ liệu thử công khai — Sceaux Castle'
```

Mở [trang xem cục bộ](http://127.0.0.1:8765/preview.html) bằng Edge/Chrome trên máy tính. Kéo trong vùng mô hình để xoay, lăn chuột để zoom. Nếu báo port 8765 đang dùng, server kiểm tra có thể vẫn đang chạy: mở link đó luôn hoặc thêm `--port 8766` rồi mở URL tương ứng. Ctrl+C trong terminal chạy preview để dừng server. Đây chưa phải màn hình xem 3D trong Flutter.

Kiểm tra lại các trường hợp lỗi và kết quả cuối:

```powershell
& .\.venv3d\Scripts\python.exe tools\photogrammetry\self_check.py --model local_data\runs\demo_sceaux_cpu_02\model.glb --raw local_data\runs\demo_sceaux_cpu_02\textured_fixed.glb
node tools\photogrammetry\check_gltf.cjs local_data\runs\demo_sceaux_cpu_02\model.glb
```

## Khi tự thử ảnh vật thể của bạn

Chụp/chép ảnh theo [hướng dẫn chụp ảnh 3D](chup-anh-3d.md). Đặt riêng bộ ảnh vào `local_data\photos\object_01`, rồi chạy:

```powershell
& .\.venv3d\Scripts\python.exe tools\photogrammetry\run_pipeline.py --images local_data\photos\object_01 --max-side 1280 --threads 2
```

Sau khi script thành công, thay đường dẫn `model.glb` mới vào lệnh preview. Nếu thất bại, đọc `error` trong `report.json` và log bước bị lỗi. Không dùng GLB hoặc mesh dở dang để coi phiên thất bại là thành công. Chưa bắt buộc bạn thử trong lượt làm việc này.

## Cài lại khi chuyển máy hoặc mất thư mục công cụ

Chạy trên Windows x64 có Python 3.12 và curl.exe (máy hiện tại đã đáp ứng):

```powershell
python -m venv .venv3d
& .\.venv3d\Scripts\python.exe -m pip install -r tools\photogrammetry\requirements.txt
python tools\photogrammetry\bootstrap.py
python tools\photogrammetry\fetch_demo.py
& .\.venv3d\Scripts\python.exe tools\photogrammetry\probe.py
```

Không cần activate venv hoặc đổi ExecutionPolicy. Công cụ nằm trong project, không thêm PATH toàn máy, không cài CUDA hay compiler C++/Android Studio cho pipeline portable đã thử.

Trình xem phát triển cần tải module cố định một lần; script preview kiểm tra SHA-256 đã thử:

```powershell
New-Item -ItemType Directory -Force -Path .tools\preview | Out-Null
curl.exe --fail --location --output .tools\preview\model-viewer-4.4.0.min.js 'https://unpkg.com/@google/model-viewer@4.4.0/dist/model-viewer.min.js'
```

Validator Khronos là công cụ kiểm chứng bổ sung; cần Node/npm, không cần cho pipeline Python chính:

```powershell
npm.cmd install --prefix .tools\gltf-check --ignore-scripts --no-audit --no-fund gltf-validator@2.0.0-dev.3.10
```

Sau tải/cài ban đầu, pipeline chính và trình xem dùng tài nguyên cục bộ. `--dense-method sgm` là lựa chọn dự phòng có trong CLI nhưng **chưa kiểm chứng** trong lượt này; cấu hình đã chạy thành công là PatchMatch CPU mặc định.

## Điểm dừng

Đã kiểm chứng khả năng kỹ thuật dựng mesh có texture và GLB mới từ ảnh thật công khai trên phần cứng hiện tại. Phần kiểm thử bộ ảnh vật thể riêng được để người dùng thực hiện theo chỉ dẫn mới. Dừng ở Giai đoạn 2, chưa bắt đầu Giai đoạn 3 cho đến khi người dùng nhắn **“tiếp tục”**.

Tài liệu đối chiếu: [COLMAP CPU/GPU FAQ](https://colmap.github.io/faq.html), [OpenMVS Usage](https://github.com/cdcseacave/openMVS/wiki/Usage), [COLMAP release 4.2.1](https://github.com/colmap/colmap/releases/tag/4.2.1), [OpenMVS release v2.4.0](https://github.com/cdcseacave/openMVS/releases/tag/v2.4.0), [Khronos glTF Validator](https://github.com/KhronosGroup/glTF-Validator), [model-viewer](https://modelviewer.dev/).
