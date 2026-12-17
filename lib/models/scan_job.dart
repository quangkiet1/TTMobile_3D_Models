import 'dart:math';

import 'photo_batch.dart';
import 'video_input.dart';

String backendAddress(String input) {
  final uri = Uri.tryParse(input.trim());
  if (uri == null ||
      !['http', 'https'].contains(uri.scheme) ||
      uri.host.isEmpty ||
      uri.userInfo.isNotEmpty ||
      uri.hasQuery ||
      uri.hasFragment ||
      !['', '/'].contains(uri.path)) {
    throw const FormatException(
      'Nhập địa chỉ http:// hoặc https:// của máy chủ, không thêm /docs hay /scans.',
    );
  }
  return uri.replace(path: '').toString();
}

bool validScanId(String value) =>
    RegExp(r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$')
        .hasMatch(value);

String newRequestId() {
  final random = Random.secure();
  final bytes = List.generate(16, (_) => random.nextInt(256));
  bytes[6] = (bytes[6] & 15) | 64;
  bytes[8] = (bytes[8] & 63) | 128;
  final hex = bytes.map((b) => b.toRadixString(16).padLeft(2, '0')).join();
  return '${hex.substring(0, 8)}-${hex.substring(8, 12)}-${hex.substring(12, 16)}-${hex.substring(16, 20)}-${hex.substring(20)}';
}

enum ScanStatus { queued, processing, completed, failed }

const meshySource = 'meshy';
const aiModelLabel = 'Mô hình AI ước lượng từ ảnh';
const meshyMaxPhotos = 4;
const meshyMaxPhotoBytes = 20000000;

bool validScanImageCount(String source, int count) => switch (source) {
  meshySource => count >= 1 && count <= meshyMaxPhotos,
  'photos' =>
    count >= PhotoLimits.minPhotos && count <= PhotoLimits.maxStoredPhotos,
  'video' => count >= 0 && count <= 80,
  _ => false,
};

bool validMeshyPhotos(PhotoBatch batch) =>
    validScanImageCount(meshySource, batch.photos.length) &&
    batch.photos.every((photo) => photo.bytes <= meshyMaxPhotoBytes) &&
    batch.photos.map((photo) => photo.sha256).toSet().length ==
        batch.photos.length;

class ModelResult {
  ModelResult.fromJson(Map<String, dynamic> json)
    : bytes = json['bytes'] as int,
      sha256 = json['sha256'] as String,
      triangles = json['triangles'] as int,
      isMock = json['mock'] as bool? ?? false {
    if (bytes < 20 ||
        bytes > 250 * 1024 * 1024 ||
        triangles < 1 ||
        !RegExp(r'^[a-f0-9]{64}$').hasMatch(sha256)) {
      throw const FormatException('Thông tin mô hình từ máy chủ không hợp lệ.');
    }
  }
  final int bytes;
  final String sha256;
  final int triangles;
  final bool isMock;
  Map<String, Object> toJson() => {
    'bytes': bytes,
    'sha256': sha256,
    'triangles': triangles,
    'mock': isMock,
  };
}

class ServerScan {
  ServerScan.fromJson(Map<String, dynamic> json)
    : id = json['scanId'] as String,
      status = ScanStatus.values.byName(json['status'] as String),
      imageCount = json['imageCount'] as int,
      source = json['source'] as String? ?? 'photos',
      isMock = json['mock'] as bool? ?? false,
      createdAt = json['createdAt'] == null
          ? null
          : DateTime.parse(json['createdAt'] as String).toUtc(),
      finishedAt = json['finishedAt'] == null
          ? null
          : DateTime.parse(json['finishedAt'] as String).toUtc(),
      stage = json['stage'] as String?,
      inputVideoSha256 = json['inputVideoSha256'] as String?,
      progress = json['progress'] as int?,
      errorCode = json['error'] == null
          ? null
          : (json['error'] as Map)['code'] as String?,
      error = json['error'] == null
          ? null
          : (json['error'] as Map)['message'] as String,
      model = json['model'] == null
          ? null
          : ModelResult.fromJson(
              Map<String, dynamic>.from(json['model'] as Map),
            ) {
    if (!validScanId(id) ||
        (inputVideoSha256 != null &&
            !RegExp(r'^[a-f0-9]{64}$').hasMatch(inputVideoSha256!)) ||
        !validScanImageCount(source, imageCount) ||
        (progress != null && (progress! < 0 || progress! > 100)) ||
        (source == 'video' &&
            status == ScanStatus.completed &&
            !isMock &&
            imageCount < 12) ||
        (model != null && model!.isMock != isMock) ||
        (status == ScanStatus.completed && model == null)) {
      throw const FormatException('Phản hồi phiên dựng 3D không hợp lệ.');
    }
  }
  final String id;
  final ScanStatus status;
  final int imageCount;
  final String source;
  final bool isMock;
  final DateTime? createdAt;
  final DateTime? finishedAt;
  final String? stage;
  final String? inputVideoSha256;
  final int? progress;
  final String? error;
  final String? errorCode;
  final ModelResult? model;
  bool get awaitingViewer =>
      source == 'video' &&
      !isMock &&
      status == ScanStatus.processing &&
      stage == 'awaiting_viewer' &&
      imageCount >= 12 &&
      model != null;
  bool get canDownloadModel =>
      model != null && (status == ScanStatus.completed || awaitingViewer);
  bool get terminal =>
      status == ScanStatus.completed || status == ScanStatus.failed;
  Map<String, Object?> toJson() => {
    'scanId': id,
    'status': status.name,
    'imageCount': imageCount,
    'source': source,
    'mock': isMock,
    'pipelineMode': isMock ? 'mock' : 'real',
    'createdAt': createdAt?.toIso8601String(),
    'finishedAt': finishedAt?.toIso8601String(),
    'stage': stage,
    'inputVideoSha256': inputVideoSha256,
    'progress': progress,
    'error': error == null ? null : {'code': errorCode, 'message': error},
    'model': model?.toJson(),
  };
}

class ScanRequest {
  ScanRequest({
    required this.requestId,
    required this.baseUrl,
    required this.name,
    required this.batch,
    this.video,
    this.useMeshy = false,
    this.scan,
    this.modelFile,
    DateTime? createdAt,
    this.dateEstimated = false,
  }) : createdAt = createdAt ?? DateTime.now().toUtc();
  final String requestId;
  final String baseUrl;
  final String name;
  final PhotoBatch batch;
  final VideoInput? video;
  final bool useMeshy;
  String get source =>
      useMeshy ? meshySource : (video == null ? 'photos' : 'video');
  final DateTime createdAt;
  final bool dateEstimated;
  ServerScan? scan;
  String? modelFile;
}

class ScanApiException implements Exception {
  const ScanApiException(
    this.message, {
    this.retryable = false,
    this.status,
    this.connectionFailure = false,
  });
  final String message;
  final bool retryable;
  final int? status;
  final bool connectionFailure;
  @override
  String toString() => message;
}
