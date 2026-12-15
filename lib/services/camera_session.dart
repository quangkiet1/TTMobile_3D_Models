import 'dart:async';

import 'package:camera/camera.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

typedef CameraFactory = Future<CameraController> Function();

String cameraErrorText(Object error) {
  if (error is CameraException) {
    if (error.code.contains('AccessDenied') ||
        error.code.contains('AccessRestricted')) {
      return 'Chưa có quyền dùng camera. Vào Cài đặt → Ứng dụng → Quét vật thể 3D → Quyền → Camera để cho phép, rồi quay lại và thử lại.';
    }
    if (error.code == 'NoCamera') {
      return 'Không tìm thấy camera trên thiết bị. Bạn vẫn có thể chọn ảnh từ thư viện.';
    }
    if (error.code == 'CameraNotReady') {
      return 'Camera chưa sẵn sàng. Hãy chờ hoặc mở lại camera trước khi chụp.';
    }
    if (error.code == 'CaptureInProgress') {
      return 'Ảnh trước đang được xử lý. Hãy chờ một chút.';
    }
  }
  if (error is MissingPluginException) {
    return 'Camera chưa khả dụng trên nền tảng này. Hãy chạy ứng dụng trên điện thoại Android.';
  }
  return 'Không mở hoặc chụp được camera. Hãy đóng ứng dụng khác đang dùng camera rồi thử lại.';
}

/// Serializes camera initialization, capture and disposal, including lifecycle races.
class CameraSession extends ChangeNotifier {
  CameraSession({CameraFactory? factory}) : _factory = factory ?? _createCamera;

  final CameraFactory _factory;
  CameraController? _controller;
  CameraController? get controller => _controller;
  Future<void> _tail = Future.value();
  bool _desiredActive = false;
  bool _closed = false;
  bool _notifierDisposed = false;
  bool _permissionBlocked = false;
  bool initializing = false;
  bool capturing = false;
  String? error;

  bool get canCapture =>
      !_closed &&
      _desiredActive &&
      !initializing &&
      !capturing &&
      _controller != null &&
      _controller!.value.isInitialized &&
      !_controller!.value.hasError;

  static Future<CameraController> _createCamera() async {
    final cameras = await availableCameras();
    if (cameras.isEmpty) {
      throw CameraException('NoCamera', 'No camera available');
    }
    final rear = cameras.where(
      (camera) => camera.lensDirection == CameraLensDirection.back,
    );
    return CameraController(
      rear.isEmpty ? cameras.first : rear.first,
      ResolutionPreset.max,
      enableAudio: false,
    );
  }

  void _notify() {
    if (!_notifierDisposed) notifyListeners();
  }

  Future<T> _serial<T>(Future<T> Function() operation) {
    final result = _tail.then((_) => operation());
    _tail = result.then<void>(
      (_) {},
      onError: (Object error, StackTrace stack) {},
    );
    return result;
  }

  Future<void> setActive(bool active) {
    if (_closed) return Future.value();
    _desiredActive = active;
    _notify();
    return _serial(_synchronize);
  }

  Future<void> retry() {
    _permissionBlocked = false;
    return setActive(true);
  }

  Future<void> _synchronize() async {
    if (_closed || !_desiredActive) {
      await _release();
      return;
    }
    if (_permissionBlocked) return;
    if (_controller?.value.isInitialized == true &&
        !_controller!.value.hasError) {
      return;
    }
    await _release();
    initializing = true;
    error = null;
    _notify();
    CameraController? candidate;
    try {
      candidate = await _factory();
      if (_closed || !_desiredActive) {
        await _disposeController(candidate);
        return;
      }
      await candidate.initialize();
      // Unsupported flash control must not prevent still capture on a camera without flash.
      try {
        await candidate.setFlashMode(FlashMode.off);
      } on CameraException {
        /* No flash available. */
      }
      if (_closed || !_desiredActive) {
        await _disposeController(candidate);
        return;
      }
      _controller = candidate;
      candidate.addListener(_cameraChanged);
    } catch (failure) {
      if (candidate != null) await _disposeController(candidate);
      _permissionBlocked =
          failure is CameraException &&
          (failure.code.contains('AccessDenied') ||
              failure.code.contains('AccessRestricted'));
      error = cameraErrorText(failure);
    } finally {
      initializing = false;
      _notify();
    }
  }

  void _cameraChanged() {
    final camera = _controller;
    if (camera != null && camera.value.hasError) {
      error = 'Camera gặp lỗi. Hãy thử mở lại camera; các ảnh đã lưu vẫn được giữ nguyên.';
    }
    _notify();
  }

  Future<XFile> takePicture() async {
    if (!canCapture) {
      throw CameraException(
        capturing ? 'CaptureInProgress' : 'CameraNotReady',
        'Capture is not available',
      );
    }
    capturing = true;
    _notify();
    try {
      return await _serial(() async {
        final camera = _controller;
        if (_closed ||
            !_desiredActive ||
            camera == null ||
            !camera.value.isInitialized) {
          throw CameraException('CameraNotReady', 'Camera is no longer active');
        }
        return camera.takePicture();
      });
    } finally {
      capturing = false;
      _notify();
    }
  }

  Future<void> _disposeController(CameraController controller) async {
    try {
      await controller.dispose();
    } catch (_) {
      debugPrint('Camera không đóng hoàn toàn; sẽ kiểm tra lại khi mở camera.');
    }
  }

  Future<void> _release() async {
    final previous = _controller;
    _controller = null;
    if (previous == null) return;
    previous.removeListener(_cameraChanged);
    _notify();
    await _disposeController(previous);
  }

  Future<void> shutdown() {
    if (_closed) return _tail;
    _closed = true;
    _desiredActive = false;
    return _serial(_release);
  }

  @override
  void dispose() {
    _notifierDisposed = true;
    unawaited(shutdown());
    super.dispose();
  }
}
