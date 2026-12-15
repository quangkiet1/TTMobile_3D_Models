import 'package:material_ui/material_ui.dart';

import '../services/scan_transfer_controller.dart';
import '../widgets/backend_connection_card.dart';

class BackendSettingsScreen extends StatefulWidget {
  const BackendSettingsScreen({super.key, required this.transfer});
  final ScanTransferController transfer;
  @override
  State<BackendSettingsScreen> createState() => _BackendSettingsScreenState();
}

class _BackendSettingsScreenState extends State<BackendSettingsScreen> {
  late final _address = TextEditingController(text: widget.transfer.baseUrl);
  bool _checking = false;
  String? _message;
  @override
  void dispose() {
    _address.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    setState(() {
      _checking = true;
      _message = null;
    });
    try {
      final worker = await widget.transfer.configure(_address.text);
      if (mounted) {
        setState(
          () => _message = worker
              ? 'Đã kết nối và lưu địa chỉ. Worker đang hoạt động.'
              : 'Đã kết nối và lưu địa chỉ. Worker chưa hoạt động; ảnh gửi lên sẽ chờ trong hàng đợi.',
        );
      }
    } catch (error) {
      if (mounted) {
        setState(
          () =>
              _message = error.toString().replaceFirst('FormatException: ', ''),
        );
      }
    } finally {
      if (mounted) setState(() => _checking = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Kết nối máy chủ')),
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          const Text(
            'Nhập địa chỉ backend đang chạy trên máy tính. Điện thoại và máy tính cần kết nối được với nhau.',
          ),
          const SizedBox(height: 20),
          BackendConnectionCard(connection: widget.transfer.connection),
          const SizedBox(height: 12),
          TextField(
            controller: _address,
            enabled: !_checking && !widget.transfer.hasPending,
            keyboardType: TextInputType.url,
            autocorrect: false,
            decoration: const InputDecoration(
              labelText: 'Địa chỉ backend',
              hintText: 'http://<IP máy tính>:8001',
              border: OutlineInputBorder(),
            ),
            onSubmitted: (_) {
              if (!_checking) _save();
            },
          ),
          const SizedBox(height: 12),
          const Text(
            'Dùng Wi-Fi: nhập IP nội bộ của máy tính và cổng API. localhost trên điện thoại trỏ về chính điện thoại. Khi dùng USB với adb reverse, có thể dùng địa chỉ loopback theo hướng dẫn project.',
          ),
          const SizedBox(height: 20),
          FilledButton(
            onPressed: _checking || widget.transfer.hasPending ? null : _save,
            child: Text(
              _checking ? 'Đang kiểm tra kết nối…' : 'Kiểm tra và lưu',
            ),
          ),
          if (_checking) const LinearProgressIndicator(),
          if (_message != null)
            Padding(
              padding: const EdgeInsets.only(top: 20),
              child: SelectableText(_message!),
            ),
          if (widget.transfer.hasPending)
            const Padding(
              padding: EdgeInsets.only(top: 16),
              child: Text(
                'Phiên hiện tại giữ nguyên địa chỉ máy chủ đã gửi. Tiếp tục hoặc bỏ theo dõi phiên trước khi đổi địa chỉ.',
              ),
            ),
        ],
      ),
    ),
  );
}
