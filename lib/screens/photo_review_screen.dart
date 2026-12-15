import 'package:material_ui/material_ui.dart';

import '../models/photo_batch.dart';
import '../services/photo_session_controller.dart';
import '../widgets/photo_widgets.dart';

class PhotoReviewScreen extends StatefulWidget {
  const PhotoReviewScreen({
    super.key,
    required this.session,
    required this.onAddCamera,
    this.pickOnOpen = false,
  });
  final PhotoSessionController session;
  final Future<void> Function(BuildContext) onAddCamera;
  final bool pickOnOpen;

  @override
  State<PhotoReviewScreen> createState() => _PhotoReviewScreenState();
}

class _PhotoReviewScreenState extends State<PhotoReviewScreen> {
  PhotoSessionController get session => widget.session;

  @override
  void initState() {
    super.initState();
    if (widget.pickOnOpen) {
      WidgetsBinding.instance.addPostFrameCallback((_) {
        if (mounted) _pick();
      });
    }
  }

  Future<void> _pick() async {
    try {
      final result = await session.pickGallery();
      if (mounted) await showImportResult(context, result);
    } catch (error) {
      if (mounted) showPhotoError(context, error);
    }
  }

  Future<void> _remove(String id) async {
    if (!await confirmPhotoRemoval(context) || !mounted) return;
    try {
      await session.remove(id);
    } catch (error) {
      if (mounted) showPhotoError(context, error);
    }
  }

  Future<void> _clear() async {
    if (!await confirmPhotoRemoval(context, all: true) || !mounted) return;
    try {
      await session.clear();
    } catch (error) {
      if (mounted) showPhotoError(context, error);
    }
  }

  Widget _tile(ScanPhoto photo, int index) => Card(
    clipBehavior: Clip.antiAlias,
    margin: EdgeInsets.zero,
    child: Column(
      children: [
        Expanded(
          child: InkWell(
            onTap: () => showPhotoPreview(context, photo),
            child: PhotoThumbnail(photo: photo),
          ),
        ),
        Row(
          children: [
            const SizedBox(width: 8),
            Icon(
              photo.source == PhotoSource.camera
                  ? Icons.camera_alt_outlined
                  : Icons.photo_library_outlined,
              size: 16,
            ),
            Expanded(
              child: Text(
                ' Ảnh ${index + 1}',
                maxLines: 1,
                overflow: TextOverflow.ellipsis,
              ),
            ),
            IconButton(
              tooltip: 'Xóa ảnh ${index + 1}',
              onPressed: session.busy ? null : () => _remove(photo.id),
              icon: const Icon(Icons.delete_outline),
            ),
          ],
        ),
      ],
    ),
  );

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: session,
    builder: (context, _) {
      final photos = session.batch.photos;
      return PopScope(
        canPop: !session.busy,
        child: Scaffold(
          appBar: AppBar(
            title: Text('Kiểm tra ảnh (${photos.length})'),
            actions: [
              IconButton(
                tooltip: 'Xóa tất cả',
                onPressed: session.busy || photos.isEmpty ? null : _clear,
                icon: const Icon(Icons.delete_sweep_outlined),
              ),
            ],
          ),
          body: SafeArea(
            bottom: false,
            child: CustomScrollView(
              slivers: [
                SliverToBoxAdapter(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        const Text(
                          'Tối đa 9 ảnh thủ công của một vật thể đứng yên. Đi quanh vật theo 9 góc cách khoảng 40°, giữ nhiều chi tiết chung giữa ảnh kế tiếp.',
                        ),
                        const SizedBox(height: 12),
                        Wrap(
                          spacing: 12,
                          runSpacing: 8,
                          children: [
                            OutlinedButton.icon(
                              onPressed:
                                  session.busy ||
                                      photos.length >= PhotoLimits.maxPhotos
                                  ? null
                                  : _pick,
                              icon: const Icon(
                                Icons.add_photo_alternate_outlined,
                              ),
                              label: const Text('Thêm từ thư viện'),
                            ),
                            OutlinedButton.icon(
                              onPressed:
                                  session.busy ||
                                      photos.length >= PhotoLimits.maxPhotos
                                  ? null
                                  : () => widget.onAddCamera(context),
                              icon: const Icon(Icons.camera_alt_outlined),
                              label: const Text('Chụp thêm'),
                            ),
                          ],
                        ),
                        const SizedBox(height: 12),
                        Text(
                          photos.length > PhotoLimits.maxPhotos
                              ? 'Bộ cũ có hơn 9 ảnh và vẫn được giữ. Bỏ bớt để gửi tối đa 9 ảnh thủ công.'
                              : session.batch.meetsMinimumCount
                              ? '${photos.length} ảnh đã lưu trên thiết bị. Hãy kiểm tra ảnh mờ và góc còn thiếu.'
                              : 'Cần ít nhất ${PhotoLimits.minPhotos} ảnh khác nhau; còn thiếu ${PhotoLimits.minPhotos - photos.length} ảnh.',
                        ),
                        if (photos.length >= PhotoLimits.minPhotos)
                          const Padding(
                            padding: EdgeInsets.only(top: 8),
                            child: Text(
                              'Đủ số ảnh chưa bảo đảm dựng được 3D. Vật nhám, có hoa văn và đứng yên dễ thử hơn vật bóng/trơn cầm xoay. Phần bị khuất và mặt đáy có thể không dựng được.',
                            ),
                          ),
                        if (session.busy) ...[
                          const SizedBox(height: 12),
                          LinearProgressIndicator(
                            value: session.total == 0
                                ? null
                                : session.processed / session.total,
                          ),
                          Text(
                            session.total == 0
                                ? 'Đang mở thư viện…'
                                : 'Đang kiểm tra và lưu ${session.processed}/${session.total} ảnh…',
                          ),
                        ],
                      ],
                    ),
                  ),
                ),
                if (photos.isEmpty)
                  const SliverFillRemaining(
                    hasScrollBody: false,
                    child: Center(
                      child: Padding(
                        padding: EdgeInsets.all(24),
                        child: Text(
                          'Chưa có ảnh. Chọn nhiều ảnh từ thư viện hoặc chụp thêm để tạo bộ ảnh.',
                          textAlign: TextAlign.center,
                        ),
                      ),
                    ),
                  )
                else
                  SliverPadding(
                    padding: const EdgeInsets.all(16),
                    sliver: SliverGrid(
                      gridDelegate:
                          const SliverGridDelegateWithMaxCrossAxisExtent(
                            maxCrossAxisExtent: 190,
                            mainAxisSpacing: 12,
                            crossAxisSpacing: 12,
                            childAspectRatio: 0.8,
                          ),
                      delegate: SliverChildBuilderDelegate(
                        (context, index) => _tile(photos[index], index),
                        childCount: photos.length,
                      ),
                    ),
                  ),
              ],
            ),
          ),
          bottomNavigationBar: SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  FilledButton(
                    onPressed: session.busy || !session.batch.meetsMinimumCount
                        ? null
                        : () => Navigator.pop(context, session.batch),
                    child: const Text('Xác nhận bộ ảnh'),
                  ),
                  const SizedBox(height: 8),
                  const Text(
                    'Xác nhận để cấu hình và gửi bộ ảnh lên máy chủ.',
                    textAlign: TextAlign.center,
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
