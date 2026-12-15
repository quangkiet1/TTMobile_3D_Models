# Yêu cầu Java và hướng xử lý dựng/xem 3D

Ngày 12/12/2026. Người dùng bổ sung yêu cầu chỉ dùng Java, không Kotlin. Phạm vi cần xác định: toàn bộ ứng dụng Android phải là Java native, hay chỉ mã Android trong project Flutter. Backend trước đó được yêu cầu Python/FastAPI; chưa thay backend khi chưa xác định lại phạm vi.

Cập nhật sau trao đổi: người dùng đồng ý tiếp tục project hiện tại và yêu cầu xử lý Giai đoạn 7. Tiếp tục Flutter/Dart, Android host Java/Gradle Groovy, backend Python/FastAPI; không triển khai chuyển toàn bộ app sang Java native trong lượt này. Dependency/toolchain Kotlin vẫn là giới hạn đã giải thích.

## Đã chuyển trong project hiện tại

- Thay `android/app/src/main/kotlin/com/example/object_3d_scanner/MainActivity.kt` bằng `android/app/src/main/java/com/example/object_3d_scanner/MainActivity.java`.
- Đổi `android/build.gradle.kts`, `android/settings.gradle.kts`, `android/app/build.gradle.kts` sang các file `.gradle` dùng Groovy. Xóa khối cấu hình compiler Kotlin ở app và khai báo plugin Kotlin ở settings.
- Giữ nguyên applicationId, namespace, version, API level, Java 17, quyền, cấu hình mạng, cách ký debug và đường dẫn dữ liệu. Chưa cài bản chuyển đổi này lên điện thoại.
- Bỏ tham chiếu Kotlin trong cấu hình IDE Android và loại cache `.kotlin` khỏi Git.

Trong source Android do project quản lý hiện không còn file `.kt`/`.kts`. Đây **chưa phải app chỉ viết bằng Java**: `MainActivity.java` vẫn kế thừa FlutterActivity; giao diện/controller ở `lib/` vẫn là Dart. Kiểm kê các dependency hiện tại cho thấy plugin camera, image_picker, WebView và một số plugin khác có Kotlin trong cache thư viện bên ngoài. Flutter/Gradle cũng sử dụng công cụ Kotlin. Không chỉnh sửa hay xóa cache SDK/thư viện để che giấu điều này.

Nếu môn học yêu cầu app Java native, đổi Activity là chưa đủ. Cần chuyển các màn hình, camera, chọn ảnh, client API, lưu phiên, tải file, viewer và lịch sử sang Java; không tiếp tục thêm tính năng Dart rồi gọi đó là đồ án Java.

Đã kiểm chứng `flutter build apk --debug --target-platform android-arm64 --dart-define=BACKEND_URL=http://127.0.0.1:8001` build thành công (240,6 giây). `javap` xác nhận class Activity có `SourceFile: MainActivity.java`, bytecode Java 17. Build có cảnh báo Kotlin 2.4.10 do chuỗi công cụ Flutter/dependency; chưa loại Kotlin khỏi chuỗi công cụ hoặc binary. Không thay dependency SDK chỉ để tắt cảnh báo. Không chạy lại suite Dart vì không đổi mã Dart trong lượt này; lượt trước 35 tests đạt. Không cài bản chuyển đổi này lên điện thoại nên 8 ảnh camera hiện tại không bị tác động bởi lượt chuyển đổi.

## Phương án app Android Java native

Phương án dự kiến, chưa triển khai khi phạm vi chưa được xác định:

| Chức năng | Phương án Java |
| --- | --- |
| Màn hình và thao tác | Activity/Fragment Java, layout XML; Gradle Groovy |
| Camera nhiều ảnh | Camera2 qua API Java, quản lý lifecycle và quyền |
| Chọn ảnh | Photo Picker/ContentResolver qua Java; sao chép và kiểm tra ảnh |
| Kết nối backend | Client Java chạy ngoài UI thread, multipart, polling, retry giữ request UUID |
| Tải GLB | Ghi file tạm, SHA-256, kiểm tra GLB trước đổi file chính |
| Lịch sử | SQLiteOpenHelper hoặc JSON bằng Java, giữ trạng thái/metadata/model cache |
| Viewer | Activity Java điều khiển WebView với renderer GLB đóng gói cục bộ |

Viewer WebView có thể điều khiển bằng Java theo [tài liệu Android](https://developer.android.com/develop/ui/views/layout/webapps/webview). Renderer web vẫn là HTML/JavaScript/thư viện 3D; không nên gọi là renderer viết hoàn toàn bằng Java. Nếu quy định cấm cả renderer JavaScript thì phải chọn renderer có Java API và kiểm tra dependency cụ thể, hoặc tự triển khai bằng OpenGL ES Java; phạm vi đó khác với chỉ cấm Kotlin. Chưa kết luận dependency toàn bộ ứng dụng/binary không có Kotlin.

Khi chuyển, giữ bản sao project hiện tại và backup 8 ảnh camera; không uninstall/xóa storage. Chỉ cập nhật lên thiết bị sau khi kiểm chứng việc đọc dữ liệu cũ và build bản mới.

## Vấn đề được gọi là “giai đoạn 7”

Giai đoạn 7 là viewer và lịch sử. Nó đã mở được GLB Sceaux thật từ file đã tải, có xoay/zoom và phân biệt phiên thất bại. Bộ 8 ảnh camera mới không có GLB vì pipeline phía máy chủ thất bại ở `03_sparse`, trước bước xem. Đổi Flutter/Kotlin/Java không bổ sung được thông tin hình học thiếu trong ảnh và không tự làm bộ ảnh này dựng thành công.

Log của bộ ảnh điện thoại ghi `No good initial image pair found` và `Failed to create any sparse model`; [báo cáo thực tế](kiem-tra-anh-camera-2026-12-12.md) có scanId, số đo và bằng chứng giữ nguyên ảnh.

Hướng xử lý cụ thể:

1. **Kiểm tra đầu ra đúng phiên:** completed nhưng file GLB thiếu/hỏng thì tải lại và kiểm tra hash; failed ở sparse thì hiển thị lý do và hướng dẫn chụp lại, không mở model thay thế.
2. **Chụp một bộ mới phù hợp:** vật thể cố định, bề mặt có chi tiết và ít bóng; camera đi quanh theo bước nhỏ, giữ ánh sáng/nét/zoom ổn định. Thử 50–70 ảnh theo hướng dẫn project, với phần chung lớn giữa ảnh liền nhau. Không trộn bộ mới với 8 ảnh cũ; không xóa bộ cũ trước khi có bản sao lưu.
3. **Chạy qua chính backend hiện có:** kiểm tra được số ảnh server nhận và hash, số camera đăng ký, sparse points, mesh/texture, GLB và thời gian. Chỉ báo thành công sau khi có model hợp lệ.
4. **Cải thiện thông báo lỗi backend:** nhận diện lỗi không có cặp khởi tạo/không có sparse model và trả thông báo về overlap/ảnh chụp; lỗi công cụ/RAM/timeout phải giữ nguyên phân loại riêng. Đây là đề xuất chưa sửa trong lượt chuyển Java này.
5. **Nếu bộ mới phù hợp vẫn thất bại:** phân tích log/điểm ghép và thử cấu hình độ phân giải/đặc trưng trên một output riêng. Không hạ điều kiện hình học chỉ để báo completed, không hứa khôi phục đúng vật thể từ bộ 8 ảnh hiện tại.

[COLMAP](https://colmap.github.io/tutorial.html) yêu cầu ảnh có texture, tránh phản xạ, giữ điều kiện sáng tương tự và nhiều ảnh chồng lấp từ các vị trí khác nhau. Chuyển sang Java thay đổi mã ứng dụng; cải thiện ảnh và pipeline là công việc riêng để đạt chất lượng dựng 3D.
