import 'dart:async';

import 'package:camera/camera.dart';
import 'package:material_ui/material_ui.dart';

import '../models/photo_batch.dart';
import '../services/camera_session.dart';
import '../services/photo_session_controller.dart';
import '../widgets/photo_widgets.dart';

class CameraCaptureScreen extends StatefulWidget {
  const CameraCaptureScreen({
    super.key,
    required this.session,
    this.cameraSession,
  });
  final PhotoSessionController session;
  final CameraSession? cameraSession;

  @override
  State<CameraCaptureScreen> createState() => _CameraCaptureScreenState();
}

class _CameraCaptureScreenState extends State<CameraCaptureScreen>
    with WidgetsBindingObserver {
  late final CameraSession camera;
  bool _saving = false;
  bool _leaving = false;

  @override
  void initState() {
    super.initState();
    camera = widget.cameraSession ?? CameraSession();
    WidgetsBinding.instance.addObserver(this);
    final state = WidgetsBinding.instance.lifecycleState;
    unawaited(
      camera.setActive(state == null || state == AppLifecycleState.resumed),
    );
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (!_leaving) {
      unawaited(camera.setActive(state == AppLifecycleState.resumed));
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    camera.dispose();
    super.dispose();
  }

  Future<void> _capture({String? replaceId}) async {
    if (_saving || _leaving || widget.session.busy) return;
    setState(() => _saving = true);
    try {
      final file = await camera.takePicture();
      final result = await widget.session.addCapture(
        PhotoCandidate(
          path: file.path,
          name: file.name,
          source: PhotoSource.camera,
        ),
        replaceId: replaceId,
      );
      if (!mounted) return;
      await showImportResult(context, result);
    } on CameraException catch (error) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text(cameraErrorText(error))));
      }
    } catch (error) {
      if (mounted) showPhotoError(context, error);
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _review() async {
    setState(() => _leaving = true);
    await camera.setActive(false);
    if (mounted) Navigator.pop(context, true);
  }

  Future<void> _remove(String id) async {
    if (!await confirmPhotoRemoval(context) || !mounted) return;
    try {
      await widget.session.remove(id);
    } catch (error) {
      if (mounted) showPhotoError(context, error);
    }
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: Listenable.merge([camera, widget.session]),
    builder: (context, _) {
      final photos = widget.session.batch.photos;
      final captured = photos.where(
        (photo) => photo.source == PhotoSource.camera,
      );
      final lastCameraPhoto = captured.isEmpty ? null : captured.last;
      final busy =
          _saving || _leaving || widget.session.busy || camera.capturing;
      final ready = camera.canCapture && !busy;
      final preview = camera.controller;
      return PopScope(
        canPop: !busy,
        child: Scaffold(
          appBar: AppBar(title: Text('Chụp thủ công (${photos.length})')),
          body: SafeArea(
            child: CustomScrollView(
              slivers: [
                const SliverToBoxAdapter(
                  child: Padding(
                    padding: EdgeInsets.all(16),
                    child: Text(
                      'Tối đa 9 ảnh thủ công. Giữ vật đứng yên, đi quanh theo 9 góc cách khoảng 40°; dừng tay khi chụp. Giữ camera 1×, khoảng cách và nhiều chi tiết chung giữa các ảnh. Mặt đáy hoặc vùng bị che có thể không dựng được.',
                    ),
                  ),
                ),
                SliverToBoxAdapter(
                  child: SizedBox(
                    height: MediaQuery.sizeOf(context).height * 0.42,
                    child: ColoredBox(
                      color: const Color(0xFF17252B),
                      child: camera.initializing || _leaving
                          ? const Center(child: CircularProgressIndicator())
                          : camera.error != null
                          ? Center(
                              child: SingleChildScrollView(
                                child: Padding(
                                  padding: const EdgeInsets.all(24),
                                  child: Column(
                                    mainAxisSize: MainAxisSize.min,
                                    children: [
                                      Text(
                                        camera.error!,
                                        style: const TextStyle(
                                          color: Colors.white,
                                        ),
                                        textAlign: TextAlign.center,
                                      ),
                                      const SizedBox(height: 16),
                                      FilledButton(
                                        onPressed: busy ? null : camera.retry,
                                        child: const Text('Thử mở lại camera'),
                                      ),
                                    ],
                                  ),
                                ),
                              ),
                            )
                          : preview != null && preview.value.isInitialized
                          ? Center(child: CameraPreview(preview))
                          : const Center(
                              child: Text(
                                'Camera đang tạm dừng. Quay lại ứng dụng để tiếp tục.',
                                style: TextStyle(color: Colors.white),
                                textAlign: TextAlign.center,
                              ),
                            ),
                    ),
                  ),
                ),
                SliverToBoxAdapter(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.stretch,
                      children: [
                        Text(
                          'Đã lưu ${photos.length}/${PhotoLimits.maxPhotos} ảnh · Ảnh mới được kiểm tra trước khi lưu.',
                        ),
                        const SizedBox(height: 12),
                        FilledButton.icon(
                          onPressed:
                              ready && photos.length < PhotoLimits.maxPhotos
                              ? () => _capture()
                              : null,
                          icon: const Icon(Icons.camera_alt),
                          label: Text(_saving ? 'Đang lưu ảnh…' : 'Chụp ảnh'),
                        ),
                        const SizedBox(height: 8),
                        OutlinedButton.icon(
                          onPressed: ready && lastCameraPhoto != null
                              ? () => _capture(replaceId: lastCameraPhoto.id)
                              : null,
                          icon: const Icon(Icons.replay),
                          label: const Text('Chụp lại ảnh cuối'),
                        ),
                        const SizedBox(height: 8),
                        OutlinedButton.icon(
                          onPressed: busy ? null : _review,
                          icon: const Icon(Icons.photo_library_outlined),
                          label: Text('Kiểm tra ${photos.length} ảnh'),
                        ),
                      ],
                    ),
                  ),
                ),
                if (photos.isNotEmpty)
                  SliverToBoxAdapter(
                    child: SizedBox(
                      height: 128,
                      child: ListView.separated(
                        scrollDirection: Axis.horizontal,
                        padding: const EdgeInsets.symmetric(horizontal: 16),
                        itemCount: photos.length,
                        separatorBuilder: (context, index) =>
                            const SizedBox(width: 8),
                        itemBuilder: (context, index) {
                          final photo = photos[index];
                          return SizedBox(
                            width: 112,
                            child: Stack(
                              fit: StackFit.expand,
                              children: [
                                InkWell(
                                  onTap: () => showPhotoPreview(context, photo),
                                  child: PhotoThumbnail(photo: photo),
                                ),
                                Positioned(
                                  top: 0,
                                  right: 0,
                                  child: IconButton.filledTonal(
                                    tooltip: 'Xóa ảnh ${index + 1}',
                                    onPressed: busy
                                        ? null
                                        : () => _remove(photo.id),
                                    icon: const Icon(Icons.delete_outline),
                                  ),
                                ),
                              ],
                            ),
                          );
                        },
                      ),
                    ),
                  ),
                const SliverToBoxAdapter(child: SizedBox(height: 24)),
              ],
            ),
          ),
        ),
      );
    },
  );
}
