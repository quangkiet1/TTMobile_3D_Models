import 'dart:io';

import 'package:material_ui/material_ui.dart';

import '../models/photo_batch.dart';
import 'photo_camera_info_sheet.dart';

String photoErrorText(Object error) {
  if (error is PhotoInputException) return error.message;
  if (error is PhotoStorageException) return error.message;
  return 'Không hoàn tất được thao tác. Hãy thử lại và kiểm tra dung lượng trống trên thiết bị.';
}

void showPhotoError(BuildContext context, Object error) {
  ScaffoldMessenger.of(context)
      .showSnackBar(SnackBar(content: Text(photoErrorText(error))));
}

Future<void> showImportResult(
  BuildContext context,
  PhotoImportResult result,
) async {
  if (result.rejected.isEmpty) return;
  await showDialog<void>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text('Đã thêm ${result.added} ảnh'),
      content: SizedBox(
        width: double.maxFinite,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('${result.rejected.length} ảnh chưa được thêm:'),
              const SizedBox(height: 12),
              for (final rejection in result.rejected.take(10))
                Padding(
                  padding: const EdgeInsets.only(bottom: 12),
                  child: Text('${rejection.name}: ${rejection.reason}'),
                ),
              if (result.rejected.length > 10)
                const Text(
                  'Các ảnh còn lại cũng không hợp lệ hoặc vượt giới hạn bộ ảnh.',
                ),
            ],
          ),
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Đã hiểu'),
        ),
      ],
    ),
  );
}

Future<bool> confirmPhotoRemoval(
  BuildContext context, {
  bool all = false,
}) async =>
    await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(all ? 'Xóa toàn bộ bộ ảnh?' : 'Xóa ảnh khỏi bộ ảnh?'),
        content: const Text(
          'Bản sao ảnh trong ứng dụng sẽ bị xóa. Ảnh gốc trong thư viện không bị xóa. Ảnh chụp bằng ứng dụng chưa có bản sao trong thư viện.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Giữ lại'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Xóa'),
          ),
        ],
      ),
    ) ??
    false;

class PhotoThumbnail extends StatelessWidget {
  const PhotoThumbnail({super.key, required this.photo});
  final ScanPhoto photo;

  @override
  Widget build(BuildContext context) => Image(
    image: ResizeImage(
      FileImage(File(photo.path)),
      width: 256,
      height: 256,
      policy: ResizeImagePolicy.fit,
    ),
    fit: BoxFit.cover,
    width: double.infinity,
    errorBuilder: (context, error, stackTrace) => const ColoredBox(
      color: Color(0xFFE8E8E8),
      child: Center(
        child: Padding(
          padding: EdgeInsets.all(8),
          child: Text('Không đọc được ảnh', textAlign: TextAlign.center),
        ),
      ),
    ),
  );
}

Future<void> showPhotoPreview(
  BuildContext context,
  ScanPhoto photo,
) => showDialog<void>(
  context: context,
  builder: (context) => Dialog.fullscreen(
    child: Scaffold(
      appBar: AppBar(
        leading: CloseButton(onPressed: () => Navigator.pop(context)),
        title: const Text('Xem ảnh'),
        actions: [
          IconButton(
            tooltip: 'Thông tin camera',
            onPressed: () => showPhotoCameraInfo(context, photo),
            icon: const Icon(Icons.info_outline),
          ),
        ],
      ),
      body: SafeArea(
        child: Column(
          children: [
            Expanded(
              child: InteractiveViewer(
                minScale: 0.5,
                maxScale: 5,
                child: Center(
                  child: Image(
                    image: ResizeImage(
                      FileImage(File(photo.path)),
                      width: 1600,
                      height: 1600,
                      policy: ResizeImagePolicy.fit,
                    ),
                    fit: BoxFit.contain,
                    errorBuilder: (context, error, stackTrace) => const Padding(
                      padding: EdgeInsets.all(24),
                      child: Text(
                        'Ảnh không còn đọc được. Hãy xóa ảnh khỏi bộ ảnh và chọn hoặc chụp lại.',
                      ),
                    ),
                  ),
                ),
              ),
            ),
            Padding(
              padding: const EdgeInsets.all(16),
              child: Text(
                '${photo.source == PhotoSource.camera ? 'Camera' : 'Thư viện'} · ${photo.width} × ${photo.height} px · ${(photo.bytes / (1024 * 1024)).toStringAsFixed(1)} MiB',
              ),
            ),
          ],
        ),
      ),
    ),
  ),
);
