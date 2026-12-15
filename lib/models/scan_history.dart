import 'scan_job.dart';

enum HistoryStatus { pending, queued, processing, completed, failed, abandoned }

String historyStatusLabel(HistoryStatus status) => switch (status) {
  HistoryStatus.pending => 'Chưa xác nhận gửi',
  HistoryStatus.queued => 'Đang chờ',
  HistoryStatus.processing => 'Đang dựng',
  HistoryStatus.completed => 'Dựng thành công',
  HistoryStatus.failed => 'Thất bại',
  HistoryStatus.abandoned => 'Đã bỏ theo dõi',
};

String localScanDate(DateTime value) {
  final date = value.toLocal();
  String pad(int n) => n.toString().padLeft(2, '0');
  return '${pad(date.day)}/${pad(date.month)}/${date.year} ${pad(date.hour)}:${pad(date.minute)}';
}

class ScanHistoryEntry {
  const ScanHistoryEntry({
    required this.requestId,
    required this.name,
    required this.baseUrl,
    required this.createdAt,
    required this.updatedAt,
    required this.imageCount,
    required this.status,
    this.scanId,
    this.finishedAt,
    this.error,
    this.errorCode,
    this.model,
    this.modelFile,
    this.dateEstimated = false,
    this.isTestData = false,
    this.flipUpright = false,
    this.source = 'photos',
  });

  final String requestId;
  final String? scanId;
  final String name;
  final String baseUrl;
  final DateTime createdAt;
  final DateTime updatedAt;
  final DateTime? finishedAt;
  final int imageCount;
  final HistoryStatus status;
  final String? error;
  final String? errorCode;
  final ModelResult? model;
  final String? modelFile;
  final bool dateEstimated;
  final bool isTestData;
  final bool flipUpright;
  final String source;

  factory ScanHistoryEntry.fromRequest(
    ScanRequest request, {
    required HistoryStatus status,
    String? error,
    ScanHistoryEntry? previous,
  }) => ScanHistoryEntry(
    requestId: request.requestId,
    scanId: request.scan?.id,
    name: request.name,
    baseUrl: request.baseUrl,
    createdAt:
        request.scan?.createdAt ?? previous?.createdAt ?? request.createdAt,
    updatedAt: DateTime.now().toUtc(),
    finishedAt: request.scan?.finishedAt,
    imageCount: request.video == null
        ? request.batch.photos.length
        : (request.scan?.imageCount ?? 0),
    source: request.video == null ? 'photos' : 'video',
    status: status,
    error: error,
    errorCode: request.scan?.errorCode,
    model: request.scan?.model,
    modelFile: request.modelFile,
    dateEstimated:
        request.scan?.createdAt == null &&
        (previous?.dateEstimated ?? request.dateEstimated),
    isTestData:
        request.batch.id == 'stage6_device_public' ||
        (previous?.isTestData ?? false),
    flipUpright: previous?.flipUpright ?? false,
  );

  ScanHistoryEntry downloaded(ServerScan scan, String file) => ScanHistoryEntry(
    requestId: requestId,
    scanId: scan.id,
    name: name,
    baseUrl: baseUrl,
    createdAt: scan.createdAt ?? createdAt,
    updatedAt: DateTime.now().toUtc(),
    finishedAt: scan.finishedAt ?? finishedAt,
    imageCount: scan.imageCount,
    source: source,
    status: HistoryStatus.completed,
    model: scan.model,
    modelFile: file,
    dateEstimated: scan.createdAt == null && dateEstimated,
    isTestData: isTestData,
    flipUpright: flipUpright,
  );

  ScanHistoryEntry withOrientation(bool value) => ScanHistoryEntry.fromJson({
    ...toJson(),
    'flipUpright': value,
    'updatedAt': DateTime.now().toUtc().toIso8601String(),
  });

  Map<String, Object?> toJson() => {
    'version': 1,
    'requestId': requestId,
    'scanId': scanId,
    'name': name,
    'baseUrl': baseUrl,
    'createdAt': createdAt.toIso8601String(),
    'updatedAt': updatedAt.toIso8601String(),
    'finishedAt': finishedAt?.toIso8601String(),
    'imageCount': imageCount,
    'source': source,
    'status': status.name,
    'error': error,
    'errorCode': errorCode,
    'model': model?.toJson(),
    'modelFile': modelFile,
    'dateEstimated': dateEstimated,
    'isTestData': isTestData,
    'flipUpright': flipUpright,
  };

  factory ScanHistoryEntry.fromJson(Map<String, dynamic> json) {
    if (json['version'] != 1) {
      throw const FormatException('Phiên bản lịch sử không hỗ trợ.');
    }
    final entry = ScanHistoryEntry(
      requestId: json['requestId'] as String,
      scanId: json['scanId'] as String?,
      name: json['name'] as String,
      baseUrl: backendAddress(json['baseUrl'] as String),
      createdAt: DateTime.parse(json['createdAt'] as String).toUtc(),
      updatedAt: DateTime.parse(json['updatedAt'] as String).toUtc(),
      finishedAt: json['finishedAt'] == null
          ? null
          : DateTime.parse(json['finishedAt'] as String).toUtc(),
      imageCount: json['imageCount'] as int,
      source: json['source'] as String? ?? 'photos',
      status: HistoryStatus.values.byName(json['status'] as String),
      error: json['error'] as String?,
      errorCode: json['errorCode'] as String?,
      model: json['model'] == null
          ? null
          : ModelResult.fromJson(
              Map<String, dynamic>.from(json['model'] as Map),
            ),
      modelFile: json['modelFile'] as String?,
      dateEstimated: json['dateEstimated'] as bool? ?? false,
      isTestData: json['isTestData'] as bool? ?? false,
      flipUpright: json['flipUpright'] as bool? ?? false,
    );
    if (!validScanId(entry.requestId) ||
        (entry.scanId != null && !validScanId(entry.scanId!)) ||
        entry.name.trim().isEmpty ||
        entry.name.length > 80 ||
        !['photos', 'video'].contains(entry.source) ||
        entry.imageCount < (entry.source == 'video' ? 0 : 8) ||
        entry.imageCount > 150 ||
        (entry.status == HistoryStatus.completed &&
            (entry.model == null || entry.scanId == null)) ||
        (entry.modelFile != null &&
            entry.modelFile != 'model_${entry.scanId}.glb')) {
      throw const FormatException('Bản ghi lịch sử không hợp lệ.');
    }
    return entry;
  }
}
