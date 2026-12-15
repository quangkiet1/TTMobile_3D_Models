# Giai đoạn 0 — Kiểm tra môi trường

Ngày kiểm tra: 10/12/2026, múi giờ Asia/Saigon.

Kết luận: môi trường Android và kết nối điện thoại đã sẵn sàng để thử build/chạy ở Giai đoạn 1. Chưa kiểm chứng build mới, khởi chạy app hoặc dựng mô hình 3D trong lần kiểm tra này.

## Dự án hiện tại

- Đã có project Flutter `object_3d_scanner`; không cần tạo lại.
- `lib/main.dart`: app đếm số mẫu, import `material_ui`.
- `test/widget_test.dart`: bài kiểm tra app đếm số mẫu.
- Có `android/`, `ios/`, `web/`, `windows/`, `linux/`, `macos/`.
- `pubspec.yaml` yêu cầu Dart `^3.14.0`, khai báo `material_ui`, `cupertino_icons`, `camera`, `image_picker`, `dio`, `path_provider`, `model_viewer_plus`.
- Đã có `pubspec.lock`, `.dart_tool/` và sản phẩm build cũ.
- Có APK debug cũ khoảng 94,908,196 byte. Sự tồn tại của file này không chứng minh lần kiểm tra hiện tại build hoặc chạy thành công.
- `git status --short` báo `not a git repository`; Git đã cài nhưng thư mục hiện tại chưa thuộc repository.
- Không tìm thấy `AGENTS.md` trong project hoặc các thư mục cha đã kiểm tra.
- Chưa thay đổi source, dependency hoặc cấu hình Android.

## Kết quả kiểm tra thực tế

| Thành phần | Kết quả |
| --- | --- |
| Flutter | 3.50.1, stable, revision `ae9b586f34` |
| Dart | 3.14.0 — khớp yêu cầu SDK trong project |
| Windows | Windows 11, build 10.0.26300.10248 |
| Android SDK | `C:\Android\Sdk`; doctor đánh dấu đạt |
| SDK platforms | Có API 35, 36 và 37.0; Flutter mặc định compile/target API 36 |
| Build Tools | 36.0.0 |
| Command-line Tools | 22.0 |
| Platform Tools | 37.0.3 |
| NDK | 28.2.13676358, khớp mặc định Flutter cài trên máy |
| Android licenses | Doctor xác nhận đã chấp nhận đầy đủ |
| JDK Flutter sử dụng | Eclipse Adoptium 21.0.12.1, đã được cấu hình riêng trong Flutter |
| Java mặc định terminal | Oracle JDK 27.0.1.0.3; `JAVA_HOME` trỏ JDK 27 |
| Gradle wrapper | `gradlew.bat --version` thành công: Gradle 9.5.0 với JDK 21 |
| Cấu hình project | AGP 9.3.1, Kotlin plugin 2.4.20; chưa xác minh build mới |
| Điện thoại | TECNO CM5, Android 16/API 36, android-arm64 |
| ADB | SDK ADB liệt kê điện thoại ở trạng thái `device`, đã được cấp quyền debug |
| Git | 2.55.0.windows.3 |
| Python | `python --version`: 3.12.10; import `venv`, `ensurepip` thành công |
| Python launcher | `py -0p`: No installed Pythons found; dùng `python`, chưa cần sửa launcher |
| CPU | AMD Ryzen 7 7735HS with Radeon Graphics; 16 luồng hệ điều hành báo cáo |
| RAM | 13.69 GiB máy báo cáo |
| GPU | AMD Radeon(TM) Graphics; truy vấn không liệt kê NVIDIA |
| Ổ C | Trống khoảng 89.30 GiB tại thời điểm kiểm tra |
| Mạng theo doctor | Các tài nguyên mạng doctor kiểm tra đều truy cập được |

Các lệnh đã chạy gồm `flutter --version`, `flutter doctor -v`, `flutter devices`, `git --version`, `git status --short`, `python --version`, `py -0p`, SDK `adb devices -l`, `java -version`, Gradle `--version`; ngoài ra đọc cấu hình project/SDK và truy vấn phần cứng, dung lượng ổ đĩa.

Lần gọi Flutter đầu tiên trong sandbox không trả kết quả vì cơ chế khóa/cache nằm ngoài vùng ghi cho phép. Đã dừng tiến trình kiểm tra đó và chạy lại ngoài sandbox: cả ba lệnh Flutter hoàn tất. Truy vấn CIM phần cứng trong sandbox ban đầu cũng bị từ chối; chạy lại ngoài sandbox đã đọc được RAM/GPU. Đây là giới hạn của phiên công cụ, không phải lỗi cần cài lại Flutter.

## Các điểm còn lại

1. **Không phát hiện thiếu thành phần Android qua doctor.** Chưa cần cài Android Studio hoặc cài lại SDK. Chứng minh build/chạy app thuộc Giai đoạn 1.
2. Doctor có một nhóm cảnh báo: thiếu MSVC/CMake/Windows SDK cho ứng dụng Windows desktop. Không chặn mục tiêu Android; chỉ cần xem lại công cụ C++ nếu sau này phải biên dịch OpenMVS từ source.
3. Doctor phát hiện hai bản ADB: bản trong Android SDK và bản kèm scrcpy. Chưa có lỗi kết nối thực tế; dùng đường dẫn SDK ADB rõ ràng khi chẩn đoán. Không dừng ADB hoặc chỉnh PATH toàn máy trong giai đoạn này.
4. Flutter đang dùng đúng JDK 21 riêng, mặc dù terminal dùng JDK 27. Nếu gọi Gradle trực tiếp thì đặt `JAVA_HOME` của phiên terminal về JDK 21 như lệnh bên dưới. Không thay cấu hình Java toàn máy.
5. Chưa tìm thấy `colmap`, `InterfaceCOLMAP`, `DensifyPointCloud`, `ReconstructMesh`, `RefineMesh`, `TextureMesh`, `TransformScene`, `blender`, `cmake`, `cl` qua PATH của phiên kiểm tra. Điều này không loại trừ bản portable ở vị trí khác. Chưa cài hoặc chạy bộ dựng 3D.
6. Các package đã có chỉ mới được kiểm kê; chưa kết luận toàn bộ tương thích lúc build. Kiểm tra tài liệu và yêu cầu Android theo đúng phiên bản trước khi tích hợp ở từng giai đoạn.

## Lựa chọn pipeline để thử ở Giai đoạn 2

Ưu tiên đánh giá **COLMAP SfM chạy CPU → OpenMVS chạy CPU → mesh có texture → GLB**. Cả nhánh camera và chọn ảnh sau này phải tạo cùng một bộ ảnh đầu vào cho pipeline này.

- COLMAP hỗ trợ trích đặc trưng SIFT trên CPU và dựng sparse. FAQ nêu dense reconstruction tích hợp cần CUDA; không chọn dense COLMAP cho Radeon trên máy này. Các tùy chọn CPU và giới hạn kích thước ảnh/luồng phải lấy từ `--help` của bản cài thực tế, tránh dùng tên cờ cũ không tương thích.
- OpenMVS có chế độ CPU và tùy chọn build `OpenMVS_USE_CUDA=OFF`. Tài liệu hiện tại mô tả densify, reconstruct, refine, texture và xuất GLB. Khả năng của tài liệu/wiki phải đối chiếu với binary thực tế, không mặc định bản tải về có toàn bộ tính năng của nhánh mới nhất.
- Chưa có thử nghiệm trên ảnh thật nên **chưa xác nhận pipeline hoạt động, thời gian chạy, RAM đỉnh hoặc chất lượng**. CPU có thể chậm; 13.69 GiB RAM đòi hỏi bắt đầu với bộ ảnh nhỏ, giảm độ phân giải và giới hạn số luồng. Đây là cấu hình thử, chưa phải cam kết hiệu năng.
- Nếu chưa có bản OpenMVS Windows chạy CPU phù hợp: xác minh lỗi DLL/binary trước; cân nhắc build tắt CUDA hoặc môi trường WSL sau khi kiểm tra yêu cầu thực tế. Nếu COLMAP gặp vấn đề, đánh giá frontend SfM khác như OpenMVG, vẫn phải dựng từ ảnh thật. Chưa cài thêm phương án dự phòng trong Giai đoạn 0.
- Nếu binary không xuất GLB trực tiếp: thử chuyển OBJ/texture bằng công cụ phù hợp, kiểm tra texture và hình học sau chuyển đổi. Chỉ đạt khi có mesh mới từ chính ảnh đầu vào; point cloud hoặc mô hình mẫu không đủ.

Nguồn chính thức đã tra cứu:

- [COLMAP FAQ — CPU, GPU và giới hạn bộ nhớ](https://colmap.github.io/faq.html)
- [OpenMVS Usage — pipeline CPU, mesh, texture và GLB](https://github.com/cdcseacave/openMVS/wiki/Usage)
- [OpenMVS v2.4.0 — tùy chọn build CUDA](https://github.com/cdcseacave/openMVS/blob/v2.4.0/CMakeLists.txt)
- [Android SDK command-line tools](https://developer.android.com/tools/sdkmanager) — SDK có thể quản lý bằng công cụ dòng lệnh, không bắt buộc dùng IDE Android Studio.
- [Flutter Android setup và thiết bị thật](https://docs.flutter.dev/platform-integration/android/setup)

## Các mốc kiểm chứng

| Giai đoạn | Bằng chứng cần đạt trước khi chuyển giai đoạn |
| --- | --- |
| 0 | Kiểm kê project, toolchain, thiết bị, phần cứng và tính khả thi theo tài liệu — đã thực hiện |
| 1 | Giữ project hiện có; trang chủ hai nút; `flutter analyze` đạt; build và khởi chạy trên TECNO hoặc chỉ rõ trở ngại ngoài khả năng xử lý |
| 2 | Bộ ảnh thật được giữ ngoài Git; khóa phiên bản công cụ; kiểm tra binary CPU; ghi lệnh/log/thời gian/RAM; sparse → dense → mesh có texture → GLB; kiểm tra hình học và texture |
| 3 | Chọn nhiều ảnh thật, xem/xóa ảnh, dữ liệu đầu vào thống nhất; thử trên điện thoại |
| 4 | Chụp thủ công nhiều góc, quyền camera, vòng đời, dùng lại màn hình kiểm tra ảnh; thử điện thoại |
| 5 | API upload/status/model, tác vụ nền, thư mục riêng, kiểm tra file và lỗi; thử API độc lập với pipeline Giai đoạn 2 |
| 6 | Upload có tiến độ, theo dõi trạng thái và phục hồi lỗi mạng; kiểm tra điện thoại truy cập backend qua LAN |
| 7 | Mở GLB kết quả, xoay/zoom, lịch sử thật có trạng thái thành công/thất bại |
| 8 | Hai luồng chạy đầu-cuối trên máy thật, các trường hợp ảnh/mạng lỗi, analyze/test/APK và tài liệu demo |

## Người dùng kiểm tra lại bằng VS Code

Mở thư mục project trong VS Code, chọn **Terminal → New Terminal**, dùng PowerShell:

```powershell
flutter --version
flutter doctor -v
flutter devices
& 'C:\Android\Sdk\platform-tools\adb.exe' devices -l
python --version
git --version
```

Kết quả thiết bị mong đợi: TECNO CM5 trong Flutter và trạng thái `device` trong ADB. Chưa cần thao tác bật USB debugging vì kết nối hiện tại đã được xác nhận.

Nếu cần kiểm tra Gradle riêng, đặt JDK cho phiên terminal hiện tại:

```powershell
$env:JAVA_HOME = 'C:\Program Files\Eclipse Adoptium\jdk-21.0.12.101-hotspot'
Push-Location android
.\gradlew.bat --version
Pop-Location
```

Đường dẫn máy trong tài liệu này là thông tin chẩn đoán cục bộ, không được đưa thành đường dẫn hardcode trong source ứng dụng.

## Thay đổi và điểm dừng

Chỉ tạo `docs/giai-doan-0.md`. Không sửa app, package hay cấu hình hệ thống; công cụ Flutter/Gradle có thể ghi cache phục vụ chẩn đoán. Chưa chạy `flutter analyze`, `flutter test`, `flutter build` hoặc `flutter run` trong giai đoạn này. Chưa tạo mô hình 3D.

Dừng sau Giai đoạn 0. Chỉ bắt đầu Giai đoạn 1 khi người dùng nhắn “tiếp tục”.
