# Chụp thủ công tối đa 9 ảnh để thử dựng vật thể 3D

Yêu cầu cập nhật 13/12/2026: **tối đa 9 ảnh thủ công cho một vật thể**, thay hướng dẫn 50–70 ảnh cũ. Camera/thư viện/gửi ảnh và API đã áp dụng 8–9 ảnh; giữ draft cũ >9 nhưng không gửi mới. Xem [phân tích bộ 8 ảnh thật](lo-trinh-unity/phan-tich-8-anh-va-phuong-an-9-anh-video.md) và [triển khai/kiểm thử](lo-trinh-unity/giai-doan-2-trien-khai-9-anh-video.md).

## Chọn vật thể và bố trí

- Phép thử giới hạn 9 ảnh nên chọn khối giấy in chữ/hoa văn không lặp, vo lỏng thành khối 3D nhiều nếp và giữ nguyên các nếp; dùng giấy nhám không cán bóng. Hoặc tượng nhám có chi tiết không lặp. Tránh đồ trong suốt, phản chiếu, một màu trơn và Rubik có họa tiết lặp lại.
- Đặt vật thể cố định trên bề mặt có chi tiết, trong khu vực bạn có thể đi vòng quanh. Không cầm vật thể trên tay, không xoay hoặc đổi vị trí giữa các ảnh.
- Giữ ánh sáng tán đều và ổn định; tránh nắng thay đổi, đèn nhấp nháy, bóng của người chụp quét qua vật thể, người hoặc nền chuyển động.
- Dọn các ảnh/vật riêng tư khỏi khung. Pipeline chạy cục bộ, ảnh và kết quả nằm trong `local_data/`, được loại khỏi Git.

## Chụp bằng ứng dụng camera thường

1. Chọn camera chính **1×**, chế độ ảnh thường. Giữ cùng camera, zoom và hướng cầm điện thoại trong cả bộ ảnh; tắt chế độ chân dung/xóa phông và bộ lọc.
2. Đặt khoảng cách để vật thể chiếm phần lớn khung nhưng vẫn thấy trọn vật thể. Chạm lấy nét; nếu camera hỗ trợ thì khóa nét/phơi sáng. Đừng bước sát đến mức ảnh không còn nét.
3. Chụp **9 vị trí trên một vòng: 0°, 40°, 80°, 120°, 160°, 200°, 240°, 280°, 320°**, nhìn xuống nhẹ khoảng 15–25°. Giữ nhiều chi tiết chung giữa ảnh kế tiếp và ảnh 9–1; khoảng 40° không tự bảo đảm overlap cho mọi vật. Không lặp góc đầu ở 360°, không chỉ chụp riêng từng mặt vuông góc. Dừng tay trước mỗi lần chụp.
4. Kiểm tra ảnh phóng lớn; tổng bộ thủ công không vượt 9 ảnh, không yêu cầu ảnh thứ 10 để cứu phép thử. Không thay góc bằng nhiều bản sao. Giữ bản gốc, không gửi qua ứng dụng chat làm giảm chất lượng.
5. Mặt đáy nằm trên bàn và các mặt không xuất hiện trong ảnh sẽ không được tái tạo đáng tin cậy. Bộ ảnh một phía chỉ dựng được các bề mặt nhìn thấy, không tự sinh phần phía sau.

## Chép ảnh trên Windows

1. Nối điện thoại bằng cáp USB và mở khóa. Chọn chế độ **Truyền tệp / File transfer** trên điện thoại.
2. Mở File Explorer → **This PC → điện thoại → Internal shared storage → DCIM → Camera** (tên có thể khác theo hãng).
3. Chọn đúng bộ ảnh của một vật thể, **copy**, rồi paste vào thư mục `local_data\photos\object_01` trong project. Không trộn nhiều vật thể hoặc nhiều lần bố trí vào một thư mục.
4. Dùng JPG/PNG. Bản thử hiện đọc được JPG/JPEG, PNG, WebP và TIFF; HEIC cần chuyển sang JPG trước. Ảnh gốc không bị ghi đè: pipeline tạo bản sao giảm kích thước trong thư mục riêng của lần chạy.
5. Chỉ khi có bộ ảnh mới, mở Terminal PowerShell trong VS Code và chạy theo [Giai đoạn 2 của lộ trình mới](lo-trinh-unity/giai-doan-2.md). Dùng thư mục riêng như `local_data/photos/object_02`, không trộn 8 ảnh cũ. Dùng tên run mới mỗi khi thay ảnh/tham số để giữ log.

## Đọc kết quả thực tế

- `report.json` ghi trạng thái, số camera đăng ký, thời gian và RAM lấy mẫu của từng bước. `failed` phải xem `error` và log tương ứng; không coi file mesh dở dang là kết quả hoàn chỉnh.
- `inputs.json` liên kết ảnh gốc với bản sao dùng để tính toán bằng SHA-256. Bản sao áp dụng hướng EXIF, giảm kích thước, rồi mã hóa JPG; ảnh gốc vẫn giữ nguyên.
- `model.glb` chỉ được công nhận sau khi kiểm tra có tam giác, UV và texture nhúng đọc được. Kiểm tra cấu trúc không đảm bảo bề mặt đúng: bạn vẫn cần xoay mô hình, so với ảnh và tìm lỗ/méo/mảng nền thừa.
- Thử lần đầu với cạnh dài 1280 px, 2 luồng CPU. Tăng độ phân giải chỉ sau khi lượt nhỏ chạy ổn; thời gian và bộ nhớ sẽ phụ thuộc bộ ảnh.
- Chưa có tách nền tự động: mô hình có thể gồm cả bàn và môi trường. Chưa suy ra kích thước thật theo cm nếu không có thước/đo chuẩn.

Với 9 ảnh, cổng đăng ký camera hiện tại cần 8/9 trong cùng model, rồi vẫn phải kiểm tra dense/mesh/texture và đối chiếu vật thật. Nếu không nhận ra vật hoặc không nối camera được, báo thất bại và giữ log; không tạo GLB thay thế hoặc coi mặt bịt lỗ là dữ liệu đã đo. Hiện bộ 8 ảnh chưa qua SfM nên chưa thể đánh giá OpenMVS dense trên bộ đó.

Video là luồng riêng: người dùng **quay một lần**, backend chọn 12–60 khung hình trích ra. Đã có [mã và kiểm thử](lo-trinh-unity/giai-doan-2-trien-khai-9-anh-video.md), chưa có video vật thể người dùng để xác nhận chất lượng 3D. Giới hạn clip 60 giây/250 MiB, khuyến nghị quay chậm 30–45 giây, camera 1×/1080p, vật đứng yên.

Nguồn tham khảo cho nguyên tắc thu ảnh: [COLMAP](https://colmap.github.io/tutorial.html). Chín góc là phép thử giới hạn của đồ án, không bảo đảm mọi vật thể dựng được, kín hoặc đúng kích thước thật.
