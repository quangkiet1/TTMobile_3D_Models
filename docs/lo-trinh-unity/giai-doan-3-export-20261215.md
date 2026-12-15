# Giai đoạn 3 — Export Unity Android ngày 15/12/2026

Trạng thái: **đã export và kiểm tra cấu trúc thành công**. Chưa nghiệm thu Unity runtime trên điện thoại.

## Công nghệ và cấu hình đã xác nhận

- Unity Editor **6000.3.26f1**, bản cài qua Hub tại `C:/Program Files/Unity/Hub/Editor/6000.3.26f1/Editor/Unity.exe`; license được Unity xác nhận trong log build.
- Android Build Support, SDK Build Tools **36.0.0**, NDK **27.2.12479018**, OpenJDK **Temurin 17.0.18+8**.
- Toolchain export do Unity cung cấp: **Gradle 9.3.1 / Android Gradle Plugin 9.1.1**. Đây là phiên bản trong export; chưa chứng minh tương thích với host Flutter đang dùng Gradle 9.5.0/AGP 9.3.1.
- C# runtime viewer, glTFast **6.14.1**, IL2CPP, ARM64, OpenGLES3, minimum Android API 26, target API 36, Java Activity riêng cho viewer. Không thêm Kotlin source do project quản lý.

## Cách xử lý

1. Đọc XML người dùng đã xuất: `local_data/test_runs/TestResults_20261215_081713.xml`, **Passed, total=6, failed=0**, chạy trong Editor thật; không phải kết quả test mock của Flutter.
2. Editor gốc đang mở và kết nối điều khiển cửa sổ Windows không hoạt động. Chép ba thư mục `Assets`, `Packages`, `ProjectSettings` vào workspace tạm dưới `build`, kiểm tra SHA-256 từng file trước build. Không đóng cưỡng bức Editor hoặc dùng project mở đồng thời cho batchmode.
3. Mở rộng `tools/unity/export.ps1` với `-ProjectPath`, chạy Editor batchmode bằng `Start-Process -Wait`, giới hạn hai worker và ghi log riêng. Output nằm trong thư mục mới dưới `local_data/unity_exports`; không ghi đè output cũ.
4. Lần đầu thất bại khi compile Android: `CS1069`, thiếu `UnityEngine.AndroidJNIModule`. Nhánh `UNITY_ANDROID && !UNITY_EDITOR` dùng `AndroidJavaClass/AndroidJavaObject`, nên 6 tests EditMode trước đó không bắt được.
5. Xác minh package có thật trong BuiltInPackages của Editor, thêm **`com.unity.modules.androidjni: 1.0.0`** vào manifest gốc và bản sao build. Giữ log thất bại, retry vào output mới. Lượt sau đã qua bước compile C# player.
6. Package sai `com.unity.modules.inputlegacy` đã được người dùng xóa trước lượt export. Không thêm lại package đó.
7. Kiểm tra Gradle source set phát hiện file Java trong layout `.androidlib/src/com/...` không được Unity 6 tự đưa vào source set. Chuyển `ScanUnityActivity.java` thành Java source plugin dưới `Assets/Plugins/Android`, đánh dấu platform Android trong build script. Manifest vẫn ở `.androidlib`; class được export vào `unityLibrary/src/main/java/com/example/object3d/viewer` cùng module với `UnityPlayerActivity`.
8. Biên dịch Java trực tiếp với `android-36/android.jar` và `unity-classes.jar` phát hiện API `mUnityPlayer.quit()` không còn trên class Unity 6000.3 đang dùng. Thay bằng `finish()` trên UI thread; `UnityPlayerActivity.onDestroy()` gọi `destroy()` theo lifecycle của bản này. Bản sửa đã compile Java thành công, log và file class lưu dưới `local_data/unity_logs/java_activity_source_fixed_20261215`.

## Bằng chứng và giới hạn

- Log lần lỗi: `local_data/unity_logs/export-20261215-085044.log`.
- Log retry: `local_data/unity_logs/export-20261215-085343.log`.
- Dữ liệu chuẩn bị retry: `local_data/unity_logs/prepare-retry1-20261215.json`.
- [Công cụ kiểm tra export](../../tools/unity/verify_export.py) kiểm tra Gradle/module/Activity Java/manifest process riêng/thư viện ARM64/dữ liệu player/success marker và source gốc. Package lock có thể được Unity cập nhật sau khi thêm JNI; đó không phải thay đổi ảnh hoặc scene người dùng.
- Không đưa ảnh hoặc GLB vào scene để giả kết quả. Không thay scan failed thành completed. Giai đoạn 2 vẫn chưa đạt vật thể người dùng.
- Chưa chạy Gradle assemble cho export, chưa ghép host Flutter, chưa cài APK mới lên TECNO, chưa kiểm chứng mesh/texture/orbit/zoom/Back. Export thành công không tự chứng minh các bước đó đạt.

## Kết quả cuối cùng

- Thư mục bàn giao: `local_data/unity_exports/export_20261215T020043Z`.
- Module chính: `unityLibrary`; có `launcher`, `shared`, Gradle wrapper, thư viện Unity ARM64 và dữ liệu player. Khi tích hợp cần giữ cả cấu trúc export, không chỉ một thư mục con tùy ý.
- Unity batchmode thoát **0**, log `local_data/unity_logs/export-20261215-090043.log` ghi `Build Finished, Result: Success` và `OBJECT3D_UNITY_EXPORT_OK`.
- **18/18 kiểm tra cấu trúc/nguồn/manifest/Java đạt**: `local_data/unity_logs/export-verification-final-20261215.json`. Guard source bỏ qua `.meta` do Unity tự sinh, ghi rõ trong JSON; assets và ProjectSettings gốc giữ nguyên ngoại trừ các sửa mã đóng gói được ghi ở trên.
- Java của chính output cuối compile **exit 0** với Android SDK 36 và `unity-classes.jar`: `local_data/unity_logs/java_activity_export_final_20261215/result.json`. Đây là compile Java, chưa phải Gradle assemble hoặc chạy Activity.
- Kết quả **6/6 EditMode** được người dùng chạy và xuất XML trước đó vẫn giữ nguyên tại `local_data/test_runs/TestResults_20261215_081713.xml`; không tính 18 kiểm tra export thành 18 tests renderer.

Tái kiểm tra export (PowerShell tại root project):

```powershell
.\.venv3d\Scripts\python.exe tools/unity/verify_export.py --export local_data/unity_exports/export_20261215T020043Z --log local_data/unity_logs/export-20261215-090043.log --preparation local_data/unity_logs/prepare-final-20261215.json --java-check local_data/unity_logs/java_activity_export_final_20261215/result.json --editmode-results local_data/test_runs/TestResults_20261215_081713.xml --output local_data/unity_logs/export-verification-recheck.json
```

Chọn tên output JSON mới khi chạy lại. Các lượt export trung gian được giữ để audit; **chỉ dùng bản `export_20261215T020043Z`** cho bước tích hợp tiếp theo.

Tham chiếu cách đóng gói Java source plugin: [tài liệu Unity 6000.3](https://docs.unity.com/en-us/engine/6000.3/manual/platform-specific/android/developing/plugins-for/plugin-types/java-source-plugins). Kiểm chứng thực tế nằm ở source set và kết quả `javac` của export, không chỉ dựa trên tài liệu.
