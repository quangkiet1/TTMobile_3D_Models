import 'package:material_ui/material_ui.dart';

import '../models/photo_batch.dart';
import '../services/photo_camera_info.dart';

Future<void> showPhotoCameraInfo(BuildContext context, ScanPhoto photo) =>
    showModalBottomSheet<void>(
      context: context,
      useSafeArea: true,
      isScrollControlled: true,
      builder: (_) => _PhotoCameraInfoSheet(photo: photo),
    );

class _PhotoCameraInfoSheet extends StatefulWidget {
  const _PhotoCameraInfoSheet({required this.photo});
  final ScanPhoto photo;
  @override
  State<_PhotoCameraInfoSheet> createState() => _PhotoCameraInfoSheetState();
}

class _PhotoCameraInfoSheetState extends State<_PhotoCameraInfoSheet> {
  late final Future<PhotoCameraInfo> _info = PhotoCameraInfo.inspect(
    widget.photo,
  );

  @override
  Widget build(BuildContext context) => SafeArea(
    child: SingleChildScrollView(
      padding: const EdgeInsets.all(24),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            'Thông tin camera',
            style: Theme.of(context).textTheme.titleLarge,
          ),
          const SizedBox(height: 16),
          FutureBuilder<PhotoCameraInfo>(
            future: _info,
            builder: (context, snapshot) {
              if (snapshot.connectionState != ConnectionState.done) {
                return const Text('Đang đọc thông tin camera…');
              }
              if (snapshot.hasError) {
                return const Text(
                  'Không đọc được thông tin camera của ảnh này.',
                );
              }
              final info = snapshot.data!;
              if (!info.available) {
                return const Text(
                  'Ảnh không lưu thông tin camera. Ảnh vẫn được giữ để xử lý.',
                );
              }
              return Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (info.camera != null) Text('Thiết bị: ${info.camera}'),
                  if (info.focalMm != null)
                    Text('Tiêu cự: ${info.focalMm!.toStringAsFixed(2)} mm'),
                  if (info.equivalentMm != null)
                    Text(
                      'Tiêu cự tương đương 35 mm: ${info.equivalentMm!.toStringAsFixed(0)} mm',
                    ),
                  const SizedBox(height: 12),
                  const Text('Hãy dùng cùng camera và mức zoom cho cả bộ ảnh.'),
                ],
              );
            },
          ),
          const SizedBox(height: 16),
          Align(
            alignment: Alignment.centerRight,
            child: TextButton(
              onPressed: () => Navigator.pop(context),
              child: const Text('Đóng'),
            ),
          ),
        ],
      ),
    ),
  );
}
