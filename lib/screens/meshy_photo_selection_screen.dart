import 'package:material_ui/material_ui.dart';

import '../models/photo_batch.dart';
import '../models/scan_job.dart';
import '../widgets/photo_widgets.dart';

class MeshyPhotoSelectionScreen extends StatefulWidget {
  const MeshyPhotoSelectionScreen({
    super.key,
    required this.batch,
    this.initial,
  });

  final PhotoBatch batch;
  final PhotoBatch? initial;

  @override
  State<MeshyPhotoSelectionScreen> createState() =>
      _MeshyPhotoSelectionScreenState();
}

class _MeshyPhotoSelectionScreenState extends State<MeshyPhotoSelectionScreen> {
  late final _ordered = [...?widget.initial?.photos];

  void _move(ScanPhoto photo, int offset) {
    setState(() {
      final index = _ordered.indexOf(photo);
      _ordered.removeAt(index);
      _ordered.insert(index + offset, photo);
    });
  }

  @override
  Widget build(BuildContext context) {
    final selected = widget.batch.withPhotos(_ordered);
    return Scaffold(
      appBar: AppBar(title: const Text('Chọn ảnh cho Meshy')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const Text(
            'Chọn 1–4 ảnh rõ của cùng một vật thể. Đặt mặt trước ở vị trí 1. '
            'Các ảnh còn lại nên cho thấy mặt bên, mặt sau hoặc góc trên.',
          ),
          const SizedBox(height: 12),
          if (_ordered.isNotEmpty)
            Text(
              'Thứ tự gửi (${_ordered.length}/$meshyMaxPhotos)',
              style: Theme.of(context).textTheme.titleMedium,
            ),
          for (final (index, photo) in _ordered.indexed)
            ListTile(
              leading: SizedBox(
                width: 44,
                height: 44,
                child: PhotoThumbnail(photo: photo),
              ),
              title: Text(
                '${index + 1}. Ảnh ${widget.batch.photos.indexOf(photo) + 1}',
              ),
              subtitle: index == 0 ? const Text('Mặt trước') : null,
              trailing: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  IconButton(
                    tooltip: 'Đưa ảnh lên',
                    onPressed: index == 0 ? null : () => _move(photo, -1),
                    icon: const Icon(Icons.arrow_upward),
                  ),
                  IconButton(
                    tooltip: 'Đưa ảnh xuống',
                    onPressed: index == _ordered.length - 1
                        ? null
                        : () => _move(photo, 1),
                    icon: const Icon(Icons.arrow_downward),
                  ),
                ],
              ),
            ),
          const SizedBox(height: 12),
          for (final (index, photo) in widget.batch.photos.indexed)
            CheckboxListTile(
              value: _ordered.contains(photo),
              secondary: SizedBox(
                width: 52,
                height: 52,
                child: GestureDetector(
                  onTap: () => showPhotoPreview(context, photo),
                  child: PhotoThumbnail(photo: photo),
                ),
              ),
              title: Text('Chọn ảnh ${index + 1}'),
              subtitle: photo.bytes > meshyMaxPhotoBytes
                  ? const Text('Vượt 20 MB')
                  : null,
              onChanged:
                  photo.bytes > meshyMaxPhotoBytes ||
                      (!_ordered.contains(photo) &&
                          _ordered.length == meshyMaxPhotos)
                  ? null
                  : (checked) => setState(() {
                      if (checked == true) {
                        _ordered.add(photo);
                      } else {
                        _ordered.remove(photo);
                      }
                    }),
            ),
        ],
      ),
      bottomNavigationBar: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: FilledButton(
            onPressed: validMeshyPhotos(selected)
                ? () => Navigator.pop(context, selected)
                : null,
            child: const Text('Xác nhận thứ tự ảnh'),
          ),
        ),
      ),
    );
  }
}
