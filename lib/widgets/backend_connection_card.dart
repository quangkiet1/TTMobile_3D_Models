import 'package:material_ui/material_ui.dart';

import '../services/backend_connection_monitor.dart';

class BackendConnectionCard extends StatelessWidget {
  const BackendConnectionCard({super.key, required this.connection});
  final BackendConnectionMonitor connection;

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: connection,
    builder: (context, _) => Card.filled(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text(
              connection.label,
              style: Theme.of(context).textTheme.titleSmall,
            ),
            if (connection.state == BackendConnectionState.offline)
              const Text(
                'Cắm USB và mở phiên chạy thử trên máy tính. Ứng dụng sẽ tự kiểm tra lại; ảnh đã lưu vẫn dùng được.',
              ),
            if (connection.state == BackendConnectionState.workerOffline)
              const Text(
                'Máy tính đã nhận kết nối; bộ xử lý 3D cần được khởi động.',
              ),
            if (connection.state == BackendConnectionState.checking)
              const LinearProgressIndicator(),
            if (!connection.reachable && connection.address.isNotEmpty)
              TextButton(
                onPressed: connection.checking ? null : connection.checkNow,
                child: const Text('Kiểm tra lại kết nối'),
              ),
          ],
        ),
      ),
    ),
  );
}
