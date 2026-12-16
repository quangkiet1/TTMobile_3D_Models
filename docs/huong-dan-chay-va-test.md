# Hướng dẫn chạy và tự kiểm thử

Luồng Meshy AI có trong bản Android mới. Từ **Kiểm tra bộ ảnh → Xác nhận bộ ảnh**, chọn 1–4 ảnh và đặt mặt trước đầu tiên. Bật API key và quyền dùng credits ở backend khi sẵn sàng chạy thật. [Cấu hình và kết quả kiểm thử Meshy v2](lo-trinh-unity/giai-doan-2-meshy-v2.md)

Cập nhật 16/12/2026. [Giai đoạn 3 PASS với đối chứng](lo-trinh-unity/giai-doan-3.md); Giai đoạn 2 với 8 ảnh riêng vẫn FAIL. [Phiếu test và việc cần làm](kiem-thu-va-viec-can-lam.md). Bản mới đã [tích hợp/kiểm thử model_viewer_plus, exif và share_plus](lo-trinh-unity/danh-gia-pubdev-20261216.md).

## Chức năng mới đã kiểm tra trên TECNO

**Xem ngay trong ứng dụng:** Lịch sử phiên quét → chọn phiên thành công có GLB → Mở mô hình 3D. Nếu Unity mở, bấm Back một lần để về Flutter → **Xem 3D ngay trong ứng dụng**. Chờ **Mô hình sẵn sàng**, dùng nút xoay/thu/phóng/đặt lại góc nhìn. Renderer và GLB đều nằm trên điện thoại; không cần máy chủ đang chạy để xem bản đã tải.

**Thông tin ảnh:** từ trang chủ, cuộn đến bộ ảnh đang chuẩn bị → **Kiểm tra bộ ảnh** → chạm ảnh → nút ⓘ **Thông tin camera**. Với 8 ảnh hiện có: TECNO CM5, 5,56 mm, tương đương 23 mm. Ảnh không có EXIF sẽ được thông báo và vẫn được giữ. Bước này không chỉnh sửa ảnh.

**Xuất tệp:** Lịch sử → phiên thành công đã tải → **Xuất GLB**. App xác minh lại file rồi mở bảng Android; tự chọn đích lưu/ứng dụng nhận phù hợp hoặc Back để hủy. Phép thử tự động mới chỉ mở và hủy, chưa gửi thật sang đích. Phiên thất bại không có GLB để xuất. Hai phiên Sceaux có nhãn là dữ liệu đối chứng.

## Xem Unity trên TECNO

1. Mở app → đồng hồ **Lịch sử phiên quét**.
2. Chọn **Đối chứng Sceaux A - GĐ3** hoặc **Đối chứng Sceaux B - GĐ3** → **Mở mô hình 3D**.
3. Kiểm tra tên và nhãn **DU LIEU THU - SCEAUX** trong Unity toàn màn hình. Hai tệp này từ ảnh công khai, được đưa cục bộ vào lịch sử để kiểm tra viewer.
4. Kéo một ngón trên model để xoay; tách/chụm hai ngón để phóng to/thu nhỏ; bấm **Dat lai goc nhin** để reset.
5. Xoay ngang/dọc, đưa app xuống nền rồi mở lại, thử Back và đổi sang phiên đối chứng còn lại.

GLB đã lưu xem được khi app chưa kết nối backend. Upload/dựng mới/tải kết quả cần API và worker. Các đối chứng không phải kết quả bộ 8 ảnh điện thoại và không xác nhận lại workflow upload/hàng đợi.

Hướng ban đầu phụ thuộc tọa độ GLB. Cờ lật đứng đã lưu được truyền sang Unity; nút đổi cờ nằm trong **Xem 3D ngay trong ứng dụng**. GLB công khai có phần khuyết/artefact nguồn, viewer giữ nguyên hình học.

## Chạy backend và app qua USB

Mở PowerShell tại root project:

```powershell
.\start-dev.ps1
```

Giữ terminal chạy, cắm cáp dữ liệu, bật USB debugging và xác nhận máy tính nếu được hỏi. Trong VS Code chọn TECNO, F5 → **Android + backend tu dong**. Watcher bật/reuse API/worker và khôi phục ADB reverse. Debug mặc định `http://127.0.0.1:8001`; địa chỉ đã lưu trong app được ưu tiên. [Chi tiết tự kết nối](tu-dong-ket-noi-khi-test.md).

Không cần bật server chỉ để xem GLB đã tải. Khi test API, xem endpoint tại `http://127.0.0.1:8001/docs`; không dùng tên file Python làm URL.

## Chạy các kiểm tra phần mềm

```powershell
.\.venv3d\Scripts\python.exe tools/testing/check_all.py --output local_data/test_runs/my_checks_01 --jdk "C:/Program Files/Unity/Hub/Editor/6000.3.26f1/Editor/Data/PlaybackEngines/AndroidPlayer/OpenJDK"
```

Chọn thư mục output mới. Script chạy Python, phụ thuộc, Dart analyze, Flutter và 7 ca Java về file GLB; không cài/xóa app hoặc gửi scan. `softwareChecksPassed=true` chỉ xác nhận nhóm đó. Kiểm chứng Unity thật có báo cáo thiết bị riêng. Không truyền `--unity-editor` thì EditMode là **not_requested_in_this_run**.

Editor đang dùng: `C:\Program Files\Unity\Hub\Editor\6000.3.26f1\Editor\Unity.exe`; source project `unity/Viewer`. Muốn chạy EditMode, đóng project tương ứng trước hoặc dùng bản copy riêng để tránh khóa Editor. Không thêm lại package không tồn tại `com.unity.modules.inputlegacy`. glTFast resolve 6.14.1; Test Framework yêu cầu 1.4.6 được Editor resolve builtin 1.6.0.

## Export/build/cài bản có Unity

Export đã dùng: `local_data/unity_exports/export_viewport_20261215`; bản tích hợp `android/unity-export` được gitignore. [Báo cáo export ban đầu](lo-trinh-unity/giai-doan-3-export-20261215.md). Source nằm ở `unity/Viewer`; không sửa C++ sinh tự động để thay mã C#.

Trên máy mới: cài Editor cùng Android Build Support/SDK/NDK/OpenJDK, export mới rồi tích hợp:

```powershell
.\.venv3d\Scripts\python.exe tools/unity/integrate_export.py --export local_data/unity_exports/TEN_EXPORT_MOI
```

Helper yêu cầu `android/unity-export` chưa tồn tại, sao chép và kiểm tra hash, ghi provenance. Khi cập nhật, lưu bản tích hợp cũ trước; helper từ chối ghi đè. Host đọc thuộc tính Unity từ export nhưng giữ AGP 9.3.1/Gradle 9.5.0 đã build thực.

```powershell
& "C:/Users/new pc/Flutter/flutter/bin/cache/dart-sdk/bin/dart.exe" "C:/Users/new pc/Flutter/flutter/bin/cache/flutter_tools.snapshot" build apk --debug --no-pub --target-platform android-arm64 --dart-define=BACKEND_URL=http://127.0.0.1:8001
```

APK: `build/app/outputs/flutter-apk/app-debug.apk`. Trước mỗi lần cài, sao lưu `app_flutter`, đối chiếu 8 ảnh và chỉ dùng **install -r**. Không uninstall, clear data hoặc dùng runner tự gỡ app. `tools/testing/stage1_device_check.py` thực hiện backup → install-r → so hash ảnh/APK → hai lần mở; cần xem ảnh bằng chứng trước khi chốt phần giao diện.

## Công cụ kiểm thử thiết bị

`tools/testing/stage3_*.py` cấu hình cho TECNO của lượt này và hai UUID trong `fixtures_push/fixtures.json`; không chạy trực tiếp cho thiết bị/phiên khác mà chưa đổi cấu hình và sao lưu. Helper từ chối UI máy khóa hoặc app khác foreground. Ca GLB thiếu/hỏng chỉ sửa bản sao đối chứng, khôi phục trong `finally`.

APK gesture Java riêng nằm ở `android/viewer-gesture-test`, chỉ include với Gradle `-PincludeViewerGestureTest`, không đóng vào APK chính. Build riêng phải dùng JDK 17; Java 27 mặc định gây `Unsupported class file major version 71`.

Khi FAIL: giữ log/ảnh lỗi → sửa nguyên nhân → chạy lại ca lỗi và hồi quy liên quan. Khi dữ liệu chưa đủ chứng minh chất lượng, giữ FAIL và ghi giới hạn. Không dùng GLB hộp/mẫu để biến scan thất bại thành thành công.
