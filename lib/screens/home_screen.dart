import 'package:material_ui/material_ui.dart';

import '../models/photo_batch.dart';
import '../services/photo_session_controller.dart';
import '../services/scan_transfer_controller.dart';
import 'backend_settings_screen.dart';
import 'scan_transfer_screen.dart';
import 'camera_capture_screen.dart';
import 'photo_review_screen.dart';
import 'scan_history_screen.dart';
import 'video_capture_screen.dart';
import '../widgets/backend_connection_card.dart';

class HomeScreen extends StatelessWidget {
  const HomeScreen({super.key, required this.session, required this.transfer});
  final PhotoSessionController session;
  final ScanTransferController transfer;

  Future<void> _openCamera(
    BuildContext context, {
    bool reviewAfterCapture = true,
  }) async {
    final review = await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (context) => CameraCaptureScreen(session: session),
      ),
    );
    if (review == true && reviewAfterCapture && context.mounted) {
      await _review(context);
    }
  }

  Future<void> _review(BuildContext context, {bool pickOnOpen = false}) async {
    final batch = await Navigator.of(context).push<PhotoBatch>(
      MaterialPageRoute(
        builder: (context) => PhotoReviewScreen(
          session: session,
          onAddCamera: (context) =>
              _openCamera(context, reviewAfterCapture: false),
          pickOnOpen: pickOnOpen,
        ),
      ),
    );
    if (context.mounted && batch != null) {
      if (transfer.request != null && !transfer.hasPending && !transfer.busy) {
        try {
          await transfer.clearCurrent();
        } catch (_) {
          if (context.mounted) {
            ScaffoldMessenger.of(context).showSnackBar(
              const SnackBar(
                content: Text(
                  'Không lưu được phiên mới. Hãy kiểm tra dung lượng trống.',
                ),
              ),
            );
          }
          return;
        }
      }
      if (context.mounted) {
        await Navigator.push(
          context,
          MaterialPageRoute<void>(
            builder: (_) =>
                ScanTransferScreen(transfer: transfer, batch: batch),
          ),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: Listenable.merge([session, transfer]),
    builder: (context, _) {
      final theme = Theme.of(context);
      final available =
          session.initialized &&
          !session.busy &&
          transfer.initialized &&
          !transfer.locksPhotos;
      return Scaffold(
        appBar: AppBar(
          title: const Text('Quét vật thể 3D'),
          actions: [
            IconButton(
              tooltip: 'Lịch sử phiên quét',
              onPressed: () => Navigator.push(
                context,
                MaterialPageRoute<void>(
                  builder: (_) => ScanHistoryScreen(transfer: transfer),
                ),
              ),
              icon: const Icon(Icons.history),
            ),
            IconButton(
              tooltip: 'Kết nối máy chủ',
              onPressed: () => Navigator.push(
                context,
                MaterialPageRoute<void>(
                  builder: (_) => BackendSettingsScreen(transfer: transfer),
                ),
              ),
              icon: const Icon(Icons.settings_ethernet),
            ),
          ],
        ),
        body: SafeArea(
          child: Center(
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 560),
              child: ListView(
                padding: const EdgeInsets.all(24),
                children: [
                  const SizedBox(height: 24),
                  Align(
                    alignment: Alignment.centerLeft,
                    child: Icon(
                      Icons.view_in_ar_outlined,
                      size: 64,
                      color: theme.colorScheme.primary,
                    ),
                  ),
                  const SizedBox(height: 24),
                  Text(
                    'Bắt đầu với vật thể của bạn',
                    style: theme.textTheme.headlineMedium,
                  ),
                  const SizedBox(height: 12),
                  Text(
                    'Chụp tối đa 9 ảnh thủ công, chọn bộ ảnh có sẵn hoặc quay một video quanh vật thể.',
                    style: theme.textTheme.bodyLarge,
                  ),
                  if (session.startupMessage != null)
                    Padding(
                      padding: const EdgeInsets.only(top: 16),
                      child: Text(session.startupMessage!),
                    ),
                  if (session.busy)
                    const Padding(
                      padding: EdgeInsets.only(top: 16),
                      child: LinearProgressIndicator(),
                    ),
                  if (!session.initialized && !session.busy)
                    TextButton(
                      onPressed: session.retryInitialize,
                      child: const Text('Thử mở lại bộ ảnh'),
                    ),
                  const SizedBox(height: 32),
                  if (transfer.initialized && !transfer.storageReady)
                    TextButton(
                      onPressed: transfer.initialize,
                      child: const Text('Thử đọc lại thông tin phiên'),
                    ),
                  if (transfer.request != null)
                    Card.filled(
                      child: Padding(
                        padding: const EdgeInsets.all(16),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Text(transferLabel(transfer)),
                            OutlinedButton(
                              onPressed: () => Navigator.push(
                                context,
                                MaterialPageRoute<void>(
                                  builder: (_) =>
                                      ScanTransferScreen(transfer: transfer),
                                ),
                              ),
                              child: const Text('Mở phiên dựng 3D hiện tại'),
                            ),
                          ],
                        ),
                      ),
                    ),
                  if (transfer.message != null && transfer.request == null)
                    Text(transfer.message!),
                  BackendConnectionCard(connection: transfer.connection),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                    onPressed: available ? () => _openCamera(context) : null,
                    icon: const Icon(Icons.camera_alt_outlined),
                    label: const Text('Quét bằng camera'),
                    style: FilledButton.styleFrom(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 20,
                        vertical: 18,
                      ),
                    ),
                  ),
                  const SizedBox(height: 16),
                  OutlinedButton.icon(
                    onPressed: available
                        ? () => _review(context, pickOnOpen: true)
                        : null,
                    icon: const Icon(Icons.photo_library_outlined),
                    label: const Text('Tạo 3D từ ảnh'),
                    style: OutlinedButton.styleFrom(
                      padding: const EdgeInsets.symmetric(
                        horizontal: 20,
                        vertical: 18,
                      ),
                    ),
                  ),
                  const SizedBox(height: 24),
                  OutlinedButton.icon(
                    onPressed: available
                        ? () => Navigator.push(
                            context,
                            MaterialPageRoute<void>(
                              builder: (_) =>
                                  VideoCaptureScreen(transfer: transfer),
                            ),
                          )
                        : null,
                    icon: const Icon(Icons.videocam_outlined),
                    label: const Text('Tạo 3D từ một video'),
                  ),
                  const SizedBox(height: 16),
                  if (session.batch.photos.isNotEmpty)
                    Card.filled(
                      child: Padding(
                        padding: const EdgeInsets.all(20),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Text(
                              'Bộ ảnh đang chuẩn bị: ${session.batch.photos.length} ảnh',
                              style: theme.textTheme.titleMedium,
                            ),
                            const SizedBox(height: 8),
                            const Text(
                              'Ảnh đã được lưu trên thiết bị. Chỉ thêm ảnh của cùng một vật thể vào bộ ảnh này.',
                            ),
                            const SizedBox(height: 8),
                            OutlinedButton(
                              onPressed: available
                                  ? () => _review(context)
                                  : null,
                              child: const Text('Kiểm tra bộ ảnh'),
                            ),
                          ],
                        ),
                      ),
                    ),
                  const SizedBox(height: 16),
                  const Text(
                    'Chọn bộ ảnh, kiểm tra rồi tải lên máy chủ để dựng mô hình. Kết quả được tải và kiểm tra trên điện thoại.',
                  ),
                ],
              ),
            ),
          ),
        ),
      );
    },
  );
}
