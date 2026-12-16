# Giai đoạn 3 — PASS Unity độc lập trên TECNO

**Bổ sung 16/12:** [đã kiểm chứng renderer model_viewer_plus và thêm xuất GLB bằng share_plus](danh-gia-pubdev-20261216.md) trên APK mới. Unity có smoke test tải lại đối chứng B; bộ kiểm thử Unity đầy đủ dưới đây thuộc APK ngày 15/12.

Ngày 15/12/2026. **PASS trong phạm vi viewer Unity với hai GLB đối chứng có nhãn** trên TECNO CM5, Android 16/API 36. Người dùng đã đồng ý kiểm thử độc lập và giữ **Giai đoạn 2 FAIL**. Bộ 8 ảnh riêng chưa có GLB; không đổi trạng thái scan thất bại thành thành công.

## Công nghệ và cách tích hợp

Flutter 3.50.1/Dart 3.14.0 → MethodChannel → Activity Android Java riêng → Unity 6000.3.26f1/C# → glTFast 6.14.1. Build ARM64, IL2CPP, OpenGLES3; host AGP 9.3.1/Gradle 9.5.0, NDK 27.2.12479018, SDK 36 và JDK 17. Source Android của project dùng Java/Groovy, không có Kotlin do project viết; Flutter/plugin bên ngoài vẫn dùng công cụ Kotlin.

Unity chạy trong process `:unityviewer`, Activity không exported. Java và C# xác minh scan/path/size/header/SHA-256; GLB phải tự chứa tài nguyên. Runtime tải bytes từ bộ nhớ riêng của app, không đóng model cố định vào scene. APK chỉ có một launcher Flutter và không có tệp GLB mẫu. Manifest yêu cầu test framework 1.4.6; Editor này thực tế resolve bản builtin **1.6.0**, đã ghi từ packages-lock/log thực.

## Lỗi phát hiện → sửa → kiểm tra lại

1. **Canonical path:** lần mở Unity đầu báo `GLB must be inside app storage`. Java đã chuẩn hóa file nhưng root dùng bí danh `/data/data` hoặc `/data/user/0`. Sửa `ScanUnityActivity.getViewerRoot()` dùng `getCanonicalPath()`. Build/cài lại và hai scan đối chứng đều báo READY.
2. **Bố cục ngang:** thanh điều khiển tính theo chiều rộng chiếm hơn nửa màn hình và che model. Sửa scale theo cạnh ngắn; camera dùng vùng an toàn bên dưới thanh điều khiển; tính lại khoảng cách fit khi viewport đổi, giữ tỷ lệ zoom. Export/build lại, xem trực tiếp ảnh ngang/dọc và chạy lại cử chỉ.
3. **Tích hợp Gradle/manifest:** host đọc thuộc tính Unity và shared scripts từ export, giữ toolchain host đã build thực. Loại launcher Unity mặc định khỏi manifest merge; chỉ Activity riêng nhận request từ Flutter.

Các lỗi công cụ test được giữ bằng chứng riêng: Java 27 không build Gradle được, chuyển JDK 17; truyền binary bằng `adb push` rồi kiểm tra hash; từ chối UI khi máy khóa/app khác foreground; đọc focus từ `dumpsys window` trên Android 16; sửa parser aapt2 đếm chuỗi Raw lặp. Không tính các lượt không hợp lệ đó là PASS app.

## Kết quả kiểm thử

| Nhóm | Kết quả |
| --- | --- |
| Python hồi quy | **77/77 PASS** — backend, photogrammetry, kết nối dev |
| Flutter | **55/55 PASS**; Dart analyze không có lỗi |
| Java file boundary | **7/7 PASS** |
| Unity EditMode sau sửa bố cục | **6/6 PASS**, XML thật |
| Export Android | **18/18 PASS**, Java Activity compile với SDK/Unity thật |
| APK thực | **9/9 PASS**: thư viện ARM64, Player data, manifest, không GLB mẫu |
| Xoay, pinch hai chiều, reset | **PASS**; diện tích model sau zoom tăng **4.52 lần**, thu nhỏ trở lại tỷ lệ **1.00**; reset sai khác pixel vùng model **0** |
| Back → mở lại | **5/5 PASS** trên APK cuối; Flutter PID giữ nguyên |
| Home → mở từ launcher | **PASS**; cùng PID Flutter/Unity, Unity trở lại foreground |
| Mở A/B đúng phiên | **PASS**; hai UUID/hash khác nhau, tên/nhãn thử hiển thị đúng |
| File thiếu/sai hash → khôi phục → thử lại | **PASS** trên bản sao đối chứng; tệp gốc được phục hồi và Unity READY trở lại |
| Dữ liệu trước/sau | **PASS**; đúng 8 ảnh/batch/draft và 10 file lịch sử cũ giữ nguyên hash |

Hai GLB là hai lần dựng khác nhau của **cùng Sceaux**, từ 9 ảnh công khai. Chúng được thêm vào lịch sử cục bộ bằng UUID thử nghiệm, `isTestData=true`; không tạo scan mới qua API trong lượt này. Đây không phải nghiệm thu workflow Giai đoạn 6 hoặc chất lượng vật thể của bạn.

Đã xem ảnh portrait/landscape, texture rõ, không thấy shader tím; log cuối không có marker fatal/load error. PSS sau năm lượt mở lại (KiB): **287256, 299589, 286230, 286545, 293452**. Đây là năm ảnh chụp số đo, không phải đỉnh RAM hay chứng minh không rò rỉ dài hạn. Quyền xoay ban đầu của điện thoại đã khôi phục.

## Bản cài và bằng chứng

- APK đã cài: **150,500,988 bytes** (143.53 MiB), SHA-256 `5739bf389c01d80d528cff2d4a706f254609873ddb6e1a73522e35dd0bd9b23a`.
- Bản APK giữ nguyên để đối chiếu: `local_data\test_runs\stage3_unity_20261215\device_install_viewport\app-stage1-debug.apk`. Tên `app-stage1-debug.apk` do helper kiểm tra cài đặt dùng lại; nội dung là APK Unity cuối, đã đối chiếu hash APK trên máy.
- Export đang tích hợp: `local_data/unity_exports/export_viewport_20261215` → `android/unity-export`. Bản tích hợp trước sửa bố cục được lưu tại `local_data/unity_integrated_archives/pre_viewport_20261215`.
- [JSON kết quả và danh sách bằng chứng](../verification/retest-giai-doan-3-20261215.json).
- [XML Unity](../../local_data/test_runs/stage3_viewport_editmode_20261215.xml), [hồi quy phần mềm](../../local_data/test_runs/stage3_regression_20261215/result.json).
- [Màn hình ngang sau sửa](../../local_data/test_runs/stage3_unity_20261215/ui/landscape_20261215T063816Z.png), [portrait](../../local_data/test_runs/stage3_unity_20261215/ui/gestures_20261215T063732Z_baseline.png).

## Giới hạn và bước tiếp theo

**Giai đoạn 2 vẫn FAIL** với bộ 8 ảnh: [báo cáo ALIKED/LightGlue](giai-doan-2-thu-bo-sung-20261215.md). GLB công khai có vùng khuyết và artefact do dữ liệu/mesh nguồn; viewer không bổ sung mặt giả. Hướng ban đầu phụ thuộc hệ tọa độ GLB; Unity nhận cờ lật đứng đã lưu, nút đổi cờ hiện nằm trong WebView cũ.

Đã kiểm tra một điện thoại, bản ARM64 debug. Chưa kiểm thử release/thiết bị khác, hiệu năng dài hạn hoặc xác nhận mọi tính năng glTF. Lượt kiểm thử lại Giai đoạn 4–7 và kết nối USB/upload end-to-end vẫn là việc tiếp theo, không được đổi thành PASS nhờ các unit tests này.

[Hướng dẫn chạy/tự test](../huong-dan-chay-va-test.md) · [Phiếu test/việc cần làm](../kiem-thu-va-viec-can-lam.md). Báo cáo trước lượt runtime được lưu ở `local_data/test_runs/stage3_unity_20261215/docs_before_runtime`.

Tham khảo: [Unity 6000.3 as a Library Android](https://docs.unity.com/en-us/engine/6000.3/manual/platform-specific/android/developing/unityasa-library), [glTFast runtime loading](https://docs.unity3d.com/Packages/com.unity.cloud.gltfast@6.14/manual/ImportRuntime.html). Kết luận PASS dựa trên log/ảnh thiết bị của lượt này.
