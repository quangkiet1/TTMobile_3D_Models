import 'package:material_ui/material_ui.dart';

class ScanFailureHelp extends StatelessWidget {
  const ScanFailureHelp({super.key, this.errorCode});
  final String? errorCode;

  @override
  Widget build(BuildContext context) => Card(
    margin: const EdgeInsets.symmetric(vertical: 12),
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Chưa có mô hình 3D để mở',
            style: Theme.of(context).textTheme.titleMedium,
          ),
          const SizedBox(height: 8),
          Text(
            errorCode == 'INSUFFICIENT_OVERLAP'
                ? 'Máy chủ chưa ghép được đủ vị trí camera. Chỉ gửi lại nguyên bộ ảnh thường sẽ gặp lại lỗi này.'
                : 'Đọc thông báo lỗi phía trên. Phiên đã kết thúc; kiểm tra nguyên nhân trước khi tạo phiên mới.',
          ),
          const SizedBox(height: 8),
          const Text(
            'Để chỉnh ảnh: quay về trang chủ → Kiểm tra bộ ảnh. Nếu đang mở phiên hiện tại, đóng thông tin phiên trước. Lịch sử vẫn được giữ.',
          ),
          ExpansionTile(
            tilePadding: EdgeInsets.zero,
            title: const Text('Cách chụp bộ ảnh dễ dựng hơn'),
            children: const [
              Text(
                '1. Đặt vật thể cố định; không cầm xoay trên tay.\n'
                '2. Di chuyển camera từng bước nhỏ, giữ nhiều phần chung giữa các ảnh.\n'
                '3. Tối đa 9 ảnh thủ công, mỗi góc cách khoảng 40° trên một vòng; giữ nét, ánh sáng và zoom 1× ổn định.\n'
                '4. Ưu tiên vật thể nhám, có hoa văn; tránh kính, bóng và một màu trơn.\n'
                '5. Không trộn nhiều vật thể hoặc hai lần bố trí khác nhau. Sao lưu bộ cũ trước khi xóa để chụp bộ mới.\n\n'
                'Tối thiểu 8 ảnh, tối đa 9 ảnh thủ công chỉ là điều kiện gửi; không bảo đảm dựng được 3D. Một video là một lần quay nhưng máy chủ có thể dùng nhiều khung hình.',
              ),
            ],
          ),
        ],
      ),
    ),
  );
}
