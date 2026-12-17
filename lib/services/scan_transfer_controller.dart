import 'dart:async';
import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';

import '../models/photo_batch.dart';
import '../models/scan_job.dart';
import '../models/scan_history.dart';
import 'api/scan_api.dart';
import 'storage/scan_transfer_store.dart';
import 'storage/scan_history_store.dart';
import 'backend_connection_monitor.dart';

enum TransferPhase {
  idle,
  checking,
  uploading,
  watching,
  ready,
  downloading,
  completed,
  paused,
  failed,
}

class ScanTransferController extends ChangeNotifier {
  ScanTransferController({
    ScanTransferStore? store,
    ScanApi Function(String)? apiFactory,
    BackendConnectionMonitor? connectionMonitor,
    this.pollInterval = const Duration(seconds: 3),
    this.watchTimeout = const Duration(hours: 3),
    this.autoDownloadVideo = false,
    this.allowLanHttp = false,
  }) : store = store ?? ScanTransferStore(),
       _apiFactory = apiFactory ?? ScanApi.new,
       connection = connectionMonitor ?? BackendConnectionMonitor() {
    connection.addListener(_connectionChanged);
  }

  final ScanTransferStore store;
  final BackendConnectionMonitor connection;
  bool _monitoringConnection = false;
  bool _connectionError = false;
  late final ScanHistoryStore historyStore = ScanHistoryStore(
    rootProvider: store.directory,
  );
  List<ScanHistoryEntry> historyEntries = const [];
  String? historyNotice;
  String? _historyReadNotice;
  final ScanApi Function(String) _apiFactory;
  final Duration pollInterval;
  final Duration watchTimeout;
  final bool autoDownloadVideo;
  final bool allowLanHttp;
  String baseUrl = '';
  ScanRequest? request;
  TransferPhase phase = TransferPhase.idle;
  String? message;
  bool initialized = false;
  bool storageReady = false;
  bool busy = false;
  bool retryable = true;
  double? uploadProgress;
  double? downloadProgress;
  int sentBytes = 0;
  int totalBytes = 0;
  bool _disposed = false;
  bool _foreground = true;
  Timer? _timer;
  CancelToken? _cancel;
  ScanApi? _api;
  DateTime _watchFrom = DateTime.now();

  bool get hasPending =>
      request != null &&
      request!.scan?.terminal != true &&
      phase != TransferPhase.failed;
  bool get locksPhotos => hasPending || busy;
  bool get configured => baseUrl.isNotEmpty;

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  void startConnectionMonitoring() {
    if (_disposed) return;
    _monitoringConnection = true;
    connection.setForeground(_foreground);
    connection.setAddress(hasPending ? request!.baseUrl : baseUrl);
  }

  void _connectionChanged() {
    if (_disposed) return;
    if (connection.reachable &&
        !connection.checking &&
        !busy &&
        phase == TransferPhase.paused) {
      if (request == null && _connectionError) {
        message = null;
        phase = TransferPhase.idle;
        _connectionError = false;
      } else if (request?.scan != null &&
          request!.scan!.terminal == false &&
          retryable) {
        // Reconnect only the existing status GET. Never start or re-upload a scan.
        unawaited(retry());
      }
    }
    _notify();
  }

  Future<void> initialize() async {
    try {
      baseUrl = await store.loadAddress();
      if (baseUrl.isNotEmpty) baseUrl = backendAddress(baseUrl);
      request = await store.load();
      storageReady = true;
      if (request != null) {
        _api = _apiFactory(request!.baseUrl);
        final scan = request!.scan;
        if (scan == null) {
          phase = TransferPhase.paused;
          message = 'Có lần gửi chưa xác nhận. Bấm thử lại để kiểm tra job trước khi gửi lại dữ liệu.';
        } else {
          _applyPhase(scan);
          if (scan.canDownloadModel && request!.modelFile != null) {
            try {
              final root = await store.directory();
              await checkDownloadedModel(
                '${root.path}/${request!.modelFile}',
                scan.model!,
              );
              phase = TransferPhase.completed;
            } catch (_) {
              request!.modelFile = null;
              message = 'Bản mô hình đã tải không còn hợp lệ. Hãy tải lại từ máy chủ.';
            }
          }
        }
      }
    } catch (_) {
      message = 'Không khôi phục được thông tin kết nối hoặc phiên đang chạy. Kiểm tra dung lượng rồi thử mở lại ứng dụng.';
      storageReady = false;
      phase = TransferPhase.paused;
    }
    initialized = true;
    await reloadHistory();
    if (request != null && storageReady) await _recordHistory();
    _notify();
    _schedule(immediate: true);
  }

  Future<bool> configure(String address) async {
    if (busy || hasPending) {
      throw const ScanApiException(
        'Đang có phiên chưa hoàn tất. Hãy tiếp tục phiên hiện tại trước khi đổi máy chủ.',
      );
    }
    final normalized = backendAddress(address);
    if (allowLanHttp) lanBackendAddress(normalized);
    if (kReleaseMode &&
        !allowLanHttp &&
        Uri.parse(normalized).scheme != 'https') {
      throw const ScanApiException(
        'Bản release cần địa chỉ HTTPS. HTTP cục bộ dùng bản debug.',
      );
    }
    final api = _apiFactory(normalized);
    try {
      final worker = await api.check();
      await store.saveAddress(normalized);
      baseUrl = normalized;
      if (_monitoringConnection) {
        connection.setAddress(hasPending ? request!.baseUrl : baseUrl);
      }
      if (request == null && storageReady) {
        message = null;
        phase = TransferPhase.idle;
      }
      _notify();
      return worker;
    } finally {
      api.close();
    }
  }

  Future<void> start(
    PhotoBatch batch,
    String name, {
    bool useMeshy = false,
  }) async {
    if (busy || hasPending || !storageReady) return;
    if ((useMeshy ? !validMeshyPhotos(batch) : !batch.meetsMinimumCount) ||
        batch.photos.any((p) => p.width * p.height > 60000000) ||
        batch.photos.fold<int>(0, (n, p) => n + p.bytes) > 500 * 1024 * 1024) {
      message = useMeshy
          ? 'Cần 1–4 ảnh khác nhau, tối đa 20 MB và 60 megapixel mỗi ảnh.'
          : 'Cần 8–9 ảnh thủ công, tối đa 60 megapixel mỗi ảnh và tổng không quá 500 MiB.';
      phase = TransferPhase.failed;
      _notify();
      return;
    }
    if (!configured) {
      message = 'Hãy cấu hình và kiểm tra kết nối máy chủ trước.';
      _notify();
      return;
    }
    await _action(() async {
      phase = TransferPhase.checking;
      _notify();
      _api?.close();
      _api = _apiFactory(baseUrl);
      await _api!.check(cancelToken: _cancel);
      if (useMeshy) await _api!.checkMeshy(cancelToken: _cancel);
      final pending = ScanRequest(
        requestId: newRequestId(),
        baseUrl: baseUrl,
        name: name.trim().isEmpty ? 'Vật thể' : name.trim(),
        batch: batch,
        useMeshy: useMeshy,
      );
      await store.save(pending); // Durable request identity BEFORE the POST.
      request = pending;
      _watchFrom = DateTime.now();
      await _recordHistory();
      await _sendOrRecover();
    });
  }

  Future<void> _sendOrRecover() async {
    final pending = request!;
    phase = TransferPhase.checking;
    _notify();
    final existing = await _api!.findRequest(
      pending.requestId,
      cancelToken: _cancel,
    );
    if (_disposed) return;
    if (existing != null) {
      await _accept(existing);
      return;
    }
    phase = TransferPhase.uploading;
    uploadProgress = null;
    _notify();
    final scan = await _api!.submit(
      pending,
      cancelToken: _cancel,
      onProgress: (sent, total) {
        sentBytes = sent;
        totalBytes = total;
        uploadProgress = total > 0 ? (sent / total).clamp(0, 1) : null;
        _notify();
      },
    );
    if (!_disposed) await _accept(scan);
  }

  Future<void> startVideo(
    String path,
    String name, {
    String? displayName,
    int? durationMilliseconds,
  }) async {
    if (busy || hasPending || !storageReady) return;
    if (!configured) {
      message = 'Hãy cấu hình và kiểm tra kết nối máy chủ trước.';
      _notify();
      return;
    }
    await _action(() async {
      phase = TransferPhase.checking;
      _notify();
      _api?.close();
      _api = _apiFactory(baseUrl);
      await _api!.check(cancelToken: _cancel);
      await _api!.checkVideo(cancelToken: _cancel);
      final video = await store.importVideo(
        path,
        displayName: displayName,
        durationMilliseconds: durationMilliseconds,
      );
      final pending = ScanRequest(
        requestId: newRequestId(),
        baseUrl: baseUrl,
        name: name.trim().isEmpty ? 'Vật thể từ video' : name.trim(),
        batch: PhotoBatch.empty(),
        video: video,
      );
      await store.save(pending);
      request = pending;
      _watchFrom = DateTime.now();
      await _recordHistory();
      await _sendOrRecover();
    });
  }

  Future<void> receiveExistingVideo(
    String path,
    String name, {
    String? displayName,
    int? durationMilliseconds,
  }) async {
    if (busy || hasPending || !storageReady || !configured) return;
    await _action(() async {
      phase = TransferPhase.checking;
      _api?.close();
      _api = _apiFactory(baseUrl);
      await _api!.check(cancelToken: _cancel);
      final video = await store.importVideo(
        path,
        displayName: displayName,
        durationMilliseconds: durationMilliseconds,
      );
      final scan = await _api!.findVideo(video.sha256, cancelToken: _cancel);
      if (scan == null) {
        await File(video.path).delete();
        phase = TransferPhase.idle;
        message = 'Chưa có phiên dựng cho video này trên PC. Bấm Gửi video để tạo phiên mới.';
        return;
      }
      if (scan.source != 'video' ||
          scan.isMock ||
          scan.inputVideoSha256 != video.sha256) {
        await File(video.path).delete();
        throw const ScanApiException(
          'Kết quả PC không khớp video đã chọn hoặc vẫn là MOCK.',
        );
      }
      request = ScanRequest(
        requestId: newRequestId(),
        baseUrl: baseUrl,
        name: name.trim().isEmpty ? 'Vật thể từ video' : name.trim(),
        batch: PhotoBatch.empty(),
        video: video,
      );
      await store.save(request);
      _watchFrom = DateTime.now();
      await _accept(scan);
    });
  }

  Future<void> _accept(ServerScan scan) async {
    final pending = request!;
    if (scan.source != pending.source ||
        (pending.video == null &&
            scan.imageCount != pending.batch.photos.length)) {
      throw const ScanApiException(
        'Số ảnh trên máy chủ không khớp yêu cầu đã gửi.',
      );
    }
    pending.scan = scan;
    await store.save(pending);
    _applyPhase(scan);
    _notify();
    if ((pending.useMeshy || (autoDownloadVideo && pending.video != null)) &&
        scan.canDownloadModel &&
        pending.modelFile == null) {
      await _downloadCurrent();
    } else if (scan.canDownloadModel && pending.modelFile != null) {
      phase = TransferPhase.completed;
    }
  }

  void _applyPhase(ServerScan scan) {
    if (scan.awaitingViewer) {
      phase = TransferPhase.ready;
      message =
          'PC đã dựng GLB. Cần mở và đánh giá mô hình trước khi nghiệm thu.';
      return;
    }
    phase = switch (scan.status) {
      ScanStatus.queued || ScanStatus.processing => TransferPhase.watching,
      ScanStatus.completed => TransferPhase.ready,
      ScanStatus.failed => TransferPhase.failed,
    };
    if (scan.status == ScanStatus.failed) {
      message = scan.error ?? 'Máy chủ không dựng được mô hình từ bộ ảnh này.';
      retryable = false;
    }
  }

  Future<void> retry() async {
    if (busy || request == null || !storageReady) return;
    _watchFrom = DateTime.now();
    await _action(() async {
      phase = TransferPhase.checking;
      _notify();
      _api ??= _apiFactory(request!.baseUrl);
      if (request!.scan == null) {
        await _api!.check(cancelToken: _cancel);
        await _sendOrRecover();
      } else {
        await _accept(
          await _api!.status(request!.scan!.id, cancelToken: _cancel),
        );
      }
    });
  }

  Future<void> _refresh() async {
    if (busy || request?.scan == null) return;
    if (DateTime.now().difference(_watchFrom) > watchTimeout) {
      phase = TransferPhase.paused;
      message = 'Đã chờ quá thời gian trên điện thoại. Tác vụ máy chủ có thể vẫn chạy; bấm thử lại để kiểm tra.';
      retryable = true;
      _notify();
      return;
    }
    await _action(() async {
      await _accept(
        await _api!.status(request!.scan!.id, cancelToken: _cancel),
      );
    });
  }

  Future<void> download() async {
    if (busy || request?.scan?.canDownloadModel != true) return;
    await _action(_downloadCurrent);
  }

  Future<void> reviewCurrent({
    required bool loaded,
    required bool accepted,
  }) async {
    if (busy ||
        request?.scan?.awaitingViewer != true ||
        request?.modelFile == null) {
      return;
    }
    await _action(() async {
      final reviewed = await _api!.reviewViewer(
        request!.scan!,
        loaded: loaded,
        accepted: accepted,
        cancelToken: _cancel,
      );
      await _accept(reviewed);
    });
  }

  Future<void> _downloadCurrent() async {
    final pending = request!;
    final scan = pending.scan!;
    final root = await store.directory();
    final fileName = 'model_${scan.id}.glb';
    final temporary = File('${root.path}/$fileName.part');
    phase = TransferPhase.downloading;
    downloadProgress = null;
    _notify();
    try {
      await _api!.download(
        scan,
        temporary.path,
        cancelToken: _cancel!,
        onProgress: (received, total) {
          downloadProgress = total > 0 ? (received / total).clamp(0, 1) : null;
          _notify();
        },
      );
      try {
        await checkDownloadedModel(temporary.path, scan.model!);
      } catch (_) {
        throw const ScanApiException(
          'File mô hình bị thiếu, hỏng hoặc không khớp SHA-256. Hãy tải lại.',
          retryable: true,
        );
      }
      await temporary.rename('${root.path}/$fileName');
      pending.modelFile = fileName;
      await store.save(pending);
      phase = TransferPhase.completed;
      message = pending.video != null
          ? 'Đã tải và kiểm tra GLB trên điện thoại.'
          : 'Đã tải và kiểm tra mô hình. Bạn có thể mở xem 3D hoặc tìm lại trong lịch sử.';
    } finally {
      if (await temporary.exists()) await temporary.delete();
    }
  }

  Future<void> _action(Future<void> Function() work) async {
    busy = true;
    message = null;
    retryable = true;
    _connectionError = false;
    _timer?.cancel();
    _cancel = CancelToken();
    _notify();
    try {
      await work();
    } on ScanApiException catch (error) {
      message = error.message;
      retryable = error.retryable;
      _connectionError = error.connectionFailure;
      // A missing POST response can still mean the server accepted it. Retain its identity.
      phase =
          request?.scan == null &&
              error.status != null &&
              error.status! < 500 &&
              error.status != 408 &&
              error.status != 429
          ? TransferPhase.failed
          : TransferPhase.paused;
    } on FileSystemException {
      message = 'Không đọc hoặc lưu được dữ liệu. Kiểm tra dung lượng trống; dữ liệu gốc vẫn được giữ.';
      phase = TransferPhase.paused;
    } catch (_, stack) {
      if (kDebugMode) {
        debugPrintStack(
          label: 'VIDEO_TRANSFER unexpected error',
          stackTrace: stack,
        );
      }
      message = 'Không hoàn tất được yêu cầu. Thông tin phiên được giữ để kiểm tra lại.';
      phase = TransferPhase.paused;
    } finally {
      // Keep the action locked through durable cleanup. Otherwise a retry can
      // start while this action is still awaiting disk I/O and lose its token.
      try {
        if (request != null) await _recordHistory();
      } finally {
        _cancel = null;
        busy = false;
        _notify();
        _schedule();
      }
    }
  }

  void _schedule({bool immediate = false}) {
    _timer?.cancel();
    if (!_disposed && _foreground && !busy && phase == TransferPhase.watching) {
      _timer = Timer(immediate ? Duration.zero : pollInterval, _refresh);
    }
  }

  void setForeground(bool active) {
    _foreground = active;
    if (_monitoringConnection) connection.setForeground(active);
    _schedule(immediate: active);
  }

  Future<void> clearCurrent() async {
    if (busy) return;
    _timer?.cancel();
    await _recordHistory(
      strict: true,
      abandoned:
          request != null &&
          request!.scan?.terminal != true &&
          phase != TransferPhase.failed,
    );
    await store.save(null);
    request = null;
    if (_monitoringConnection) connection.setAddress(baseUrl);
    phase = TransferPhase.idle;
    message = null;
    _api?.close();
    _api = null;
    _notify();
  }

  Future<void> reloadHistory() async {
    try {
      final snapshot = await historyStore.load();
      historyEntries = snapshot.entries;
      historyNotice = snapshot.unreadable == 0
          ? null
          : '${snapshot.unreadable} bản ghi chưa đọc được. Các file vẫn được giữ trên thiết bị.';
      _historyReadNotice = historyNotice;
    } catch (_) {
      historyNotice = 'Chưa đọc được lịch sử. Kiểm tra dung lượng và thử lại.';
      _historyReadNotice = historyNotice;
    }
    _notify();
  }

  Future<void> _recordHistory({
    bool strict = false,
    bool abandoned = false,
  }) async {
    final current = request;
    if (current == null) return;
    final matches = historyEntries.where(
      (e) => e.requestId == current.requestId,
    );
    final status = abandoned
        ? HistoryStatus.abandoned
        : switch (current.scan?.status) {
            ScanStatus.queued => HistoryStatus.queued,
            ScanStatus.processing => HistoryStatus.processing,
            ScanStatus.completed => HistoryStatus.completed,
            ScanStatus.failed => HistoryStatus.failed,
            null =>
              phase == TransferPhase.failed
                  ? HistoryStatus.failed
                  : HistoryStatus.pending,
          };
    final entry = ScanHistoryEntry.fromRequest(
      current,
      status: status,
      error:
          current.scan?.error ??
          (phase == TransferPhase.failed ? message : null),
      previous: matches.isEmpty ? null : matches.first,
    );
    try {
      await historyStore.save(entry);
      historyEntries = List.unmodifiable(
        [entry, ...historyEntries.where((e) => e.requestId != entry.requestId)]
          ..sort((a, b) => b.createdAt.compareTo(a.createdAt)),
      );
      historyNotice = _historyReadNotice;
    } catch (_) {
      historyNotice = 'Không lưu được lịch sử. Hãy giữ phiên hiện tại và kiểm tra dung lượng.';
      if (strict) rethrow;
    }
  }

  Future<String> verifiedHistoryModel(ScanHistoryEntry entry) async {
    if (entry.modelFile == null ||
        entry.model == null ||
        entry.status != HistoryStatus.completed ||
        entry.modelFile != 'model_${entry.scanId}.glb') {
      throw const ScanApiException('Mô hình chưa được tải về điện thoại.');
    }
    final path = '${(await store.directory()).path}/${entry.modelFile}';
    await checkDownloadedModel(path, entry.model!);
    return path;
  }

  Future<void> saveViewOrientation(ScanHistoryEntry entry, bool upright) async {
    await historyStore.save(entry.withOrientation(upright));
    await reloadHistory();
  }

  Future<void> downloadArchived(
    ScanHistoryEntry entry, {
    required ProgressCallback onProgress,
    required CancelToken cancelToken,
  }) async {
    if (entry.scanId == null || entry.status != HistoryStatus.completed) {
      throw const ScanApiException('Phiên này chưa dựng thành công.');
    }
    final api = _apiFactory(entry.baseUrl);
    final root = await store.directory();
    final fileName = 'model_${entry.scanId}.glb';
    final temporary = File('${root.path}/$fileName.history.part');
    try {
      final scan = await api.status(entry.scanId!, cancelToken: cancelToken);
      if (scan.status != ScanStatus.completed || scan.source != entry.source) {
        throw const ScanApiException(
          'Máy chủ chưa có mô hình thành công cho phiên này.',
        );
      }
      await api.download(
        scan,
        temporary.path,
        onProgress: onProgress,
        cancelToken: cancelToken,
      );
      await checkDownloadedModel(temporary.path, scan.model!);
      await temporary.rename('${root.path}/$fileName');
      await historyStore.save(entry.downloaded(scan, fileName));
      if (request?.requestId == entry.requestId) {
        request!.scan = scan;
        request!.modelFile = fileName;
        await store.save(request);
        phase = TransferPhase.completed;
      }
      await reloadHistory();
    } finally {
      api.close();
      if (await temporary.exists()) await temporary.delete();
    }
  }

  @override
  void dispose() {
    _disposed = true;
    connection.removeListener(_connectionChanged);
    connection.dispose();
    _timer?.cancel();
    _cancel?.cancel();
    _api?.close();
    super.dispose();
  }
}
