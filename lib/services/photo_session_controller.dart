import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

import '../models/photo_batch.dart';
import 'gallery_service.dart';
import 'storage/photo_draft_store.dart';

class PhotoSessionController extends ChangeNotifier {
  PhotoSessionController({PhotoDraftStore? store, GalleryService? gallery})
    : _store = store ?? PhotoDraftStore(),
      _gallery = gallery ?? GalleryService();

  final PhotoDraftStore _store;
  final GalleryService _gallery;
  PhotoBatch _batch = PhotoBatch.empty();
  PhotoBatch get batch => _batch;
  bool busy = false;
  bool initialized = false;
  int processed = 0;
  int total = 0;
  String? startupMessage;
  bool _disposed = false;
  Future<void>? _initializing;

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  Future<void> initialize() => _initializing ??= _initialize();

  Future<void> _initialize() async {
    busy = true;
    _notify();
    try {
      _batch = await _store.load();
      startupMessage = _store.restoreNotice;
      initialized = true;
      try {
        final lost = await _gallery.recover();
        if (_gallery.recoveredVideoRestored) {
          startupMessage = 'Video sau lần mở camera đã được khôi phục. Mở Tạo 3D từ một video để kiểm tra và gửi.';
        }
        if (lost.isNotEmpty) {
          final result = await _import(lost);
          startupMessage =
              'Khôi phục được ${result.added} ảnh sau khi Android mở lại ứng dụng.';
          if (result.rejected.isNotEmpty) {
            startupMessage =
                '$startupMessage ${result.rejected.length} ảnh không hợp lệ đã bỏ qua.';
          }
        }
      } on Exception {
        startupMessage = 'Không khôi phục được lần chọn ảnh trước. Bạn có thể chọn lại ảnh từ thư viện.';
      }
    } on Exception {
      initialized = false;
      startupMessage = 'Không mở được bộ ảnh đã lưu. Hãy kiểm tra dung lượng trống rồi thử mở lại ứng dụng.';
    } finally {
      busy = false;
      _notify();
    }
  }

  Future<void> retryInitialize() {
    if (busy) return Future.value();
    _initializing = null;
    startupMessage = null;
    return initialize();
  }

  Future<PhotoImportResult> pickGallery() async {
    _checkReady();
    if (_batch.photos.length >= PhotoLimits.maxPhotos) {
      throw const PhotoInputException(
        'Bộ thủ công tối đa 9 ảnh. Hãy bỏ bớt trước khi chọn thêm.',
      );
    }
    busy = true;
    processed = total = 0;
    _notify();
    try {
      final candidates = await _gallery.pick(
        limit: PhotoLimits.maxPhotos - _batch.photos.length,
      );
      return await _import(candidates);
    } on PlatformException catch (error) {
      throw PhotoInputException(
        error.code.toLowerCase().contains('denied')
            ? 'Không có quyền chọn ảnh. Hãy kiểm tra quyền của ứng dụng trong Cài đặt và thử lại.'
            : 'Không mở được thư viện ảnh. Hãy thử lại.',
      );
    } finally {
      busy = false;
      _notify();
    }
  }

  Future<PhotoImportResult> addCapture(
    PhotoCandidate candidate, {
    String? replaceId,
  }) async {
    _checkReady();
    busy = true;
    processed = total = 0;
    _notify();
    try {
      return await _import([candidate], replaceId: replaceId);
    } finally {
      busy = false;
      _notify();
    }
  }

  Future<PhotoImportResult> _import(
    List<PhotoCandidate> candidates, {
    String? replaceId,
  }) async {
    total = candidates.length;
    processed = 0;
    var added = 0;
    final rejected = <PhotoRejection>[];
    for (final candidate in candidates) {
      if (_disposed) break;
      try {
        _batch = await _store.add(_batch, candidate, replaceId: replaceId);
        added++;
      } on PhotoInputException catch (error) {
        rejected.add(PhotoRejection(candidate.name, error.message));
      } finally {
        processed++;
        _notify();
      }
    }
    return PhotoImportResult(
      added: added,
      rejected: List.unmodifiable(rejected),
    );
  }

  Future<void> remove(String id) async {
    _checkReady();
    busy = true;
    _notify();
    try {
      _batch = await _store.remove(_batch, id);
    } finally {
      busy = false;
      _notify();
    }
  }

  Future<void> clear() async {
    _checkReady();
    busy = true;
    _notify();
    try {
      _batch = await _store.clear(_batch);
      startupMessage = null;
    } finally {
      busy = false;
      _notify();
    }
  }

  void _checkReady() {
    if (_disposed || busy || !initialized) {
      throw const PhotoInputException(
        'Bộ ảnh đang được xử lý. Hãy chờ một chút rồi thử lại.',
      );
    }
  }

  @override
  void dispose() {
    _disposed = true;
    super.dispose();
  }
}
