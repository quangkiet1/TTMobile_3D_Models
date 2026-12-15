# Giai đoạn 0 — Khảo sát theo yêu cầu Flutter–FastAPI–OpenMVS–Unity

Ngày khảo sát: **12/12/2026**, Asia/Saigon. Yêu cầu mới được đọc từ file người dùng gửi trong cuộc trò chuyện. Tiếp tục project hiện có, không tạo lại ứng dụng, không xóa code/ảnh/model, không triển khai các giai đoạn tiếp theo trong lượt này.

## Kết luận

Flutter và Android toolchain đang sẵn sàng, TECNO CM5 đã kết nối. OpenMVS Windows CPU đã có cùng pipeline Python/COLMAP hỗ trợ SfM. **Chưa tìm thấy Unity Hub/Editor**, nên chưa kiểm tra được Android Build Support, glTFast hoặc build/chạy Unity thật. Viewer hiện có là WebView/model-viewer, **không phải Unity** và không đáp ứng phần viewer của yêu cầu mới.

Giai đoạn 0 hoàn tất việc khảo sát, không có nghĩa các tiêu chí Unity hoặc dựng vật thể người dùng đã đạt. Chờ người dùng nhắn **tiếp tục** để sang Giai đoạn 1 theo lộ trình mới.

## Môi trường đã kiểm tra thực tế

| Thành phần | Kết quả |
| --- | --- |
| Hệ điều hành | Windows 11, build 26300.10248 |
| CPU/RAM | Ryzen 7 7735HS, 16 CPU logic; 13,69 GiB RAM; khoảng 2,20 GiB còn khả dụng tại lúc đo |
| Dung lượng | Khoảng 78,36 GiB trống trên ổ chứa workspace tại lúc đo |
| Flutter | **3.50.1 stable**, revision `ae9b586f34` |
| Dart | **3.14.0** |
| Android SDK | Đã có; doctor báo Android toolchain đạt, SDK 36.0.0, platform android-37.0, Build Tools 36.0.0 |
| Java Flutter sử dụng | Temurin **21.0.12**, cấu hình JDK riêng của Flutter |
| License Android | Doctor xác nhận đã chấp nhận |
| Thiết bị | **TECNO CM5**, serial `138412552J008284`, arm64, Android 16/API 36; xuất hiện ở `adb devices -l` và `flutter devices` |
| Python venv | **3.12.10**, FastAPI 0.167.0, uvicorn 0.56.0, Pillow 13.0.0, psutil 7.2.2 |
| Git | 2.55.0.windows.3; thư mục hiện tại **chưa là Git repository** |
| Gradle/AGP project | **9.5.0 / 9.3.1**, Gradle Groovy, MainActivity Java |
| Unity Hub/Editor | Không tìm thấy trong PATH, registry uninstall HKLM/HKCU hoặc các vị trí cài thông dụng đã kiểm tra |
| Unity Android Build Support | Chưa xác định được vì chưa tìm thấy Editor |

`flutter doctor -v` có một nhóm cảnh báo Visual Studio cho build **Windows desktop**. Nó không làm Android toolchain thất bại và không phải lý do bắt cài Android Studio. Doctor còn cảnh báo hai bản ADB: SDK chính và bản đi kèm scrcpy; nên dùng SDK ADB rõ đường dẫn khi chẩn đoán. Chưa sửa PATH/JDK/SDK toàn máy.

Đã kiểm tra Unity ở Program Files, Program Files (x86), LocalAppData Programs, thư mục Hub Editor thông dụng, các vị trí C:/Unity và D:/Unity, PATH, registry và metadata danh sách Editor của Hub nếu có. Không có kết quả; không khẳng định đã quét mọi thư mục portable trên mọi ổ đĩa.

## Code có thể giữ lại và phần còn thiếu

- Có trang chủ, camera thủ công, chọn nhiều ảnh, màn hình kiểm tra chung, lưu bản sao ảnh, cấu hình backend, upload/retry/poll/download có kiểm tra hash, lịch sử và viewer cục bộ.
- Backend đã có `/health`, `POST /scans`, `GET /scans/{id}`, tải GLB, SQLite và một worker CPU. Giữ tiếp từ mã này.
- `lib/screens/model_viewer_screen.dart` và `lib/services/local_model_server.dart` là viewer WebView hiện tại. Giữ để đối chiếu, không đổi tên thành Unity hoặc coi đây là tiêu chí Unity đã đạt.
- Chưa có scene Unity, C# runtime loader, `unityLibrary`, plugin Unity trong pubspec hoặc cơ chế Flutter truyền đúng GLB sang Unity.
- Hai nguồn ảnh đang dùng package camera/image_picker có sẵn. Chưa cài/đổi dependency trong Giai đoạn 0; sẽ kiểm tra lại trước thay đổi tại giai đoạn tương ứng.
- Ảnh riêng, model, portable tools và build nằm trong các thư mục đã có rule loại khỏi Git. Chưa khởi tạo repository trong lượt khảo sát.

Các báo cáo Giai đoạn 0–7 trước đây thuộc **lộ trình cũ**. Lộ trình mới có Unity ở Giai đoạn 3 và hoàn thiện ở Giai đoạn 7; không suy ra rằng Giai đoạn 3/7 mới đã hoàn thành từ tên các tài liệu cũ.

## OpenMVS CPU và bằng chứng hiện có

Đã có các công cụ portable đã ghim ở `tools/photogrammetry/toolchain.json`:

- COLMAP **4.2.1**, bản Windows no-CUDA. Chạy `--help` thực tế trả 0 và ghi rõ không hỗ trợ GPU.
- OpenMVS **2.4.0**, archive `OpenMVS_Windows_x64.zip`; archive trên máy khớp SHA-256 `0c31660c15c9ebc4c106873cf67564d9570d404aef7a6403451da1b6178b2167`.
- `InterfaceCOLMAP`, `DensifyPointCloud`, `ReconstructMesh`, `TextureMesh` đều chạy được trợ giúp và ghi phiên bản v2.4.0 vào log native. Bản này ghi help ra file và thoát mã 1; đã kiểm tra có nội dung usage/options, không coi mã help này là lỗi dựng hình. Không chạy lại tái tạo đầy đủ trong Giai đoạn 0 mới.

Trang [Usage của OpenMVS](https://github.com/cdcseacave/openMVS/wiki/Usage) xác nhận có binary Windows với/không CUDA và cần camera poses/sparse từ SfM. Vì thế giữ COLMAP CPU để khớp ảnh/ước lượng camera rồi chuyển qua OpenMVS; đây là phần hỗ trợ OpenMVS đã có, không âm thầm thay OpenMVS bằng công nghệ khác. [Release v2.4.0](https://github.com/cdcseacave/openMVS/releases/tag/v2.4.0) là nguồn archive đã ghim. Không tải bản `_CUDA.7z` cho máy Radeon này.

Pipeline đang có: ảnh → COLMAP CPU → camera/sparse → `InterfaceCOLMAP` → OpenMVS dense/mesh/texture → GLB → nhúng texture/kiểm tra. Python chỉ điều phối công cụ, không tự viết thuật toán tái tạo. Wiki cũng có script `MvgMvsPipeline.py`, nhưng portable archive hiện không kèm script `.py`; không thay pipeline đã đo bằng một script nhánh mới chưa đối chiếu phiên bản.

**Bằng chứng từ lượt trước, không phải kết quả dựng mới của Giai đoạn 0 này:**

- 11 ảnh **Sceaux công khai** đã tạo GLB mới bằng CPU; lượt backend có 99.932 tam giác, 6.256.348 bytes, khoảng 277 giây. Xem [số liệu cũ](../verification/giai-doan-6.json). Đây là kiểm tra công cụ bằng ảnh tham khảo, **không chứng minh quét được vật của người dùng**.
- Bộ **8 ảnh điện thoại người dùng chụp** vẫn failed. Thử DSP-SIFT/guided matching tạo hai nhóm rời, mỗi nhóm 3 camera; chưa có GLB hợp lệ. Xem [báo cáo kiểm tra đúng bộ ảnh](../giai-doan-7-xu-ly-loi.md).
- Chưa có bằng chứng làm sạch/tách nền ổn định cho vật thể riêng; chưa kiểm thử Rubik theo tiêu chí mới. Không coi Giai đoạn 2 mới đã đạt.

Ở Giai đoạn 2 sẽ cần một vật mẫu đứng yên, nhám/có họa tiết, nhiều ảnh chồng lấp và vài vòng độ cao; giữ ảnh gốc. Cần kiểm tra riêng nền/mặt bàn, camera đăng ký, mesh, texture và hình dáng thực. Chưa yêu cầu người dùng chụp thêm trong lượt khảo sát này.

## Phương án Flutter–Unity được khảo sát

**Ưu tiên cho yêu cầu toàn màn hình:** xuất Unity thành `unityLibrary`, Flutter gọi cầu nối Android Java để mở Activity Unity toàn màn hình, truyền một định danh phiên cùng đường dẫn GLB đã tải/kiểm tra; C# tải GLB lúc runtime bằng glTFast. Unity hỗ trợ tích hợp [Unity as a Library trên Android](https://docs.unity.com/en-us/engine/6000.3/manual/platform-specific/android/developing/unityasa-library); cần kiểm chứng lifecycle và quay về Flutter trước khi chọn làm bản chính.

Đã khảo sát thêm plugin cộng đồng **flutter_embed_unity 2.2.1** như phương án thử tại Giai đoạn 3. Metadata trực tiếp từ pub.dev xác nhận Dart `>=3.9.0 <4.0.0`, Flutter `>=3.44.0` và Android implementation `flutter_embed_unity_6000_0_android ^2.2.1`; Flutter/Dart hiện tại đáp ứng ràng buộc đó. Package hỗ trợ Unity 6 LTS nhưng việc nhúng widget dùng workaround và không được Unity hỗ trợ trực tiếp; không coi đọc tài liệu là đã test tích hợp. [Nguồn package](https://pub.dev/packages/flutter_embed_unity).

| Thành phần | Bộ phiên bản dự kiến để thử | Trạng thái |
| --- | --- | --- |
| Flutter/Dart | 3.50.1 / 3.14.0 | Đã có, đáp ứng ràng buộc package |
| Unity | **6000.3.26f1** (6.3 LTS) làm mốc thử có release chính thức | Chưa cài; chưa khẳng định tương thích end-to-end |
| glTFast | **com.unity.cloud.gltfast 6.14.1** | Tài liệu runtime đã kiểm tra, chưa cài/resolve trong Unity |
| Plugin nếu cần | **flutter_embed_unity 2.2.1**, Android implementation tương ứng | Chỉ khảo sát, chưa thêm pubspec |
| Gradle/AGP của Unity mốc này | **9.3.1 / 9.1.1** | Theo bảng Unity; khác project đang dùng 9.5.0 / 9.3.1 |

[Unity 6000.3.26f1](https://unity.com/releases/editor/whats-new/6000.3.26f1) có release chính thức. [Bảng tương thích Unity](https://docs.unity.com/en-us/engine/6000.3/manual/platform-specific/android/introducing/gradle-overview/version-compatibility) cho biết từ mốc này dùng Gradle 9.3.1/AGP 9.1.1; Unity 6000.3.1–16 vẫn dùng Gradle 8.13/AGP 8.10 nên không lấy các mốc cũ đó cho host hiện tại. Mã kiểm tra version trong Flutter cài trên máy yêu cầu tối thiểu Gradle 9.3.1/AGP 9.1.1, vì vậy có bộ phiên bản giao nhau để thử. Chưa hạ/đổi cấu hình host trong Giai đoạn 0.

[glTFast 6.14.1 runtime loading](https://docs.unity3d.com/Packages/com.unity.cloud.gltfast@6.14/manual/ImportRuntime.html) hỗ trợ tải từ URL/file/bytes và tạo scene lúc chạy. Sau này phải truyền đúng file của scan completed, kiểm tra cả hình/texture và giải phóng model cũ. Không chỉ import GLB cố định vào Editor rồi coi là runtime loading.

Rủi ro cần kiểm chứng ở Giai đoạn 3: manifest/Activity và Back, pause/resume, EGL/render surface, IL2CPP/NDK/JDK, native libraries arm64, Gradle/AGP/namespace, R8 và shader stripping khiến GLB thiếu vật liệu. Thêm Unity sẽ tăng APK, RAM và thời gian build. Hiện RAM khả dụng chỉ khoảng 2,2 GiB, nên nên đóng bớt tác vụ khi thử Unity/IL2CPP; chưa có số đo Unity thật trên máy này. Không thêm AR.

## Cài Unity khi đến bước chuẩn bị cần thiết

Chưa cài trong lượt khảo sát. Khi chuẩn bị Giai đoạn 3:

1. Cài Unity Hub từ nguồn Unity; chọn Editor 6.3 LTS đúng mốc thử đã thống nhất hoặc bản vá cùng nhánh được kiểm tra lại.
2. Trong Modules chọn **Android Build Support**, kèm **Android SDK & NDK Tools** và **OpenJDK**. Theo [tài liệu Unity](https://docs.unity.com/en-us/engine/6000.3/manual/platform-specific/android/getting-started/sdksetup), đây là các thành phần cần cho Android.
3. Dùng VS Code để sửa Dart/C#/Java. Unity Editor dùng tạo scene, cấu hình và export Android; không cần Android Studio làm trình soạn thảo.
4. Unity đăng nhập/kích hoạt nếu yêu cầu sẽ cần người dùng thao tác. Sau cài phải kiểm tra đúng đường dẫn Editor và module thực có; chưa có bằng chứng license hay module hiện tại.

Không mặc định SDK/JDK/NDK đã có cho Flutter sẽ phù hợp với phiên bản Unity. Kiểm tra bộ do Unity Hub cấp trước, tránh đổi toolchain Flutter đang hoạt động.

## Lệnh khảo sát và cách tự kiểm tra

Trong PowerShell tại thư mục project:

```powershell
flutter --version
flutter doctor -v
flutter devices
& .\.venv3d\Scripts\python.exe --version
git --version
git status --short
& 'C:\Android\Sdk\platform-tools\adb.exe' devices -l
```

Kết quả cần thấy là Android toolchain đạt và TECNO CM5 được nhận. `git status` hiện báo chưa phải repository, đúng trạng thái đã khảo sát. Doctor không yêu cầu cài lại Android SDK trong môi trường này.

Có thể xem công cụ CPU mà không dựng lại ảnh:

```powershell
& .\.tools\colmap-4.2.1\bin\colmap.exe --help
& .\.tools\openmvs-2.4.0\vc17\x64\Release\DensifyPointCloud.exe --help
```

OpenMVS có thể ghi file log vào thư mục làm việc và thoát 1 khi in help; đọc log tìm v2.4.0 và Available options. Bằng chứng của lượt này đã chuyển vào `local_data/surveys/unity_stage0_20261212/`, không để log mới lẫn trong root project.

Nếu đến Giai đoạn 2 muốn tái chạy độc lập, lệnh có sẵn là:

```powershell
& .\.venv3d\Scripts\python.exe tools\photogrammetry\run_pipeline.py --images local_data\photos\object_01 --max-side 1280 --threads 2
```

Chỉ chạy khi thư mục đó chứa riêng bộ ảnh phù hợp; lượt khảo sát **không chạy lệnh tái tạo này**. Bộ public, ảnh người dùng và kết quả cũ được giữ riêng.

## File tạo/sửa trong Giai đoạn 0 mới

- Tạo báo cáo này và `docs/verification/giai-doan-0-unity.json`.
- README bổ sung yêu cầu Unity cùng trạng thái hiện tại.
- Log/metadata khảo sát nằm trong `local_data/surveys/unity_stage0_20261212/`, ngoài Git.
- Không thay mã app/backend/pipeline, không đổi dependency, không cài APK, không chạy dựng mới hoặc xóa dữ liệu trong lượt này. Các số test/build trước đây không được tính là test Unity.

Các mốc tiếp theo theo yêu cầu mới: Giai đoạn 1 rà soát/tái sử dụng app Flutter hiện có; Giai đoạn 2 chứng minh GLB từ vật mẫu phù hợp và làm sạch; Giai đoạn 3 kiểm chứng Unity runtime trên Android; sau đó mới hoàn thiện thu ảnh, API, workflow và bàn giao theo từng giai đoạn. Dừng sau khảo sát, chờ **tiếp tục**.
