import 'dart:convert';
import 'dart:io';

import 'package:path_provider/path_provider.dart';
import 'package:crypto/crypto.dart';

import '../../models/photo_batch.dart';
import '../../models/scan_job.dart';
import '../../models/video_input.dart';

class ScanTransferStore {
  ScanTransferStore({this.documents, this.directoryName = 'scan_transfer'});
  Directory? documents;
  final String directoryName;

  Future<Directory> directory() async {
    final base = documents ??= await getApplicationDocumentsDirectory();
    if (!RegExp(r'^[a-z0-9_]+$').hasMatch(directoryName)) {
      throw const FormatException('Thư mục dữ liệu không hợp lệ.');
    }
    final directory = Directory('${base.path}/$directoryName');
    await directory.create(recursive: true);
    return directory;
  }

  Future<void> _write(String name, Map<String, Object?> json) async {
    final root = await directory();
    final target = File('${root.path}/$name');
    final temp = File('${target.path}.tmp');
    final backup = File('${target.path}.bak');
    await temp.writeAsString(jsonEncode(json), flush: true);
    if (await target.exists()) {
      if (await backup.exists()) await backup.delete();
      await target.rename(backup.path);
    }
    await temp.rename(target.path);
  }

  Future<Map<String, dynamic>?> _read(String name) async {
    final root = await directory();
    var found = false;
    for (final suffix in ['', '.bak', '.tmp']) {
      final file = File('${root.path}/$name$suffix');
      if (!await file.exists()) continue;
      found = true;
      try {
        return jsonDecode(await file.readAsString()) as Map<String, dynamic>;
      } on FormatException {
        continue;
      } on TypeError {
        continue;
      }
    }
    if (found) {
      throw const FormatException('Không đọc được thông tin kết nối đã lưu.');
    }
    return null;
  }

  Future<String> loadAddress() async =>
      (await _read('settings.json'))?['baseUrl'] as String? ?? '';
  Future<void> saveAddress(String address) =>
      _write('settings.json', {'baseUrl': backendAddress(address)});

  Future<VideoInput> importVideo(
    String path, {
    String? displayName,
    int? durationMilliseconds,
  }) async {
    final input = File(path);
    if (!await input.exists() ||
        await input.length() < 1 ||
        await input.length() > VideoInput.maxBytes) {
      throw const ScanApiException(
        'Chọn một video không rỗng, tối đa 250 MiB.',
      );
    }
    final root = await directory();
    final videos = await Directory('${root.path}/videos')
        .create(recursive: true);
    final target = File('${videos.path}/video_${newRequestId()}.video');
    var bytes = 0;
    Stream<List<int>> limited() async* {
      await for (final chunk in input.openRead()) {
        bytes += chunk.length;
        if (bytes > VideoInput.maxBytes) {
          throw const ScanApiException('Video vượt 250 MiB.');
        }
        yield chunk;
      }
    }

    try {
      await limited().pipe(target.openWrite());
      if (bytes < 1) throw const ScanApiException('Video rỗng.');
      final digest = await sha256.bind(target.openRead()).first;
      return VideoInput(
        path: target.path,
        bytes: bytes,
        sha256: digest.toString(),
        displayName: displayName,
        durationMilliseconds: durationMilliseconds,
      );
    } catch (_) {
      if (await target.exists()) await target.delete();
      rethrow;
    }
  }

  Future<VideoInput> saveVideoDraft(
    String path, {
    String? displayName,
    int? durationMilliseconds,
  }) async {
    final video = await importVideo(
      path,
      displayName: displayName,
      durationMilliseconds: durationMilliseconds,
    );
    await _write('video_draft.json', {'video': video.toJson()});
    return video;
  }

  Future<VideoInput?> loadVideoDraft() async {
    final value = await _read('video_draft.json');
    if (value == null || value['video'] == null) return null;
    final root = await directory();
    final video = VideoInput.fromJson(
      Map<String, dynamic>.from(value['video'] as Map),
      '${root.path}/videos',
    );
    final file = File(video.path);
    if (!await file.exists() ||
        await file.length() != video.bytes ||
        (await sha256.bind(file.openRead()).first).toString() != video.sha256) {
      throw const FormatException('Bản video đã lưu không còn nguyên vẹn.');
    }
    return video;
  }

  Future<void> save(ScanRequest? request) async => _write(
    'current.json',
    request == null
        ? {'version': 1, 'request': null}
        : {
            'version': 1,
            'request': {
              'requestId': request.requestId,
              'baseUrl': request.baseUrl,
              'name': request.name,
              'createdAt': request.createdAt.toIso8601String(),
              'dateEstimated': request.dateEstimated,
              'photoDirectory': request.batch.photos.isEmpty
                  ? (await directory()).path
                  : File(request.batch.photos.first.path).parent.path,
              'video': request.video?.toJson(),
              'useMeshy': request.useMeshy,
              'batch': request.batch.toJson(),
              'scan': request.scan?.toJson(),
              'modelFile': request.modelFile,
            },
          },
  );

  Future<ScanRequest?> load() async {
    final value = await _read('current.json');
    if (value == null || value['request'] == null) return null;
    if (value['version'] != 1) {
      throw const FormatException('Phiên bản dữ liệu không được hỗ trợ.');
    }
    final json = Map<String, dynamic>.from(value['request'] as Map);
    final id = json['requestId'] as String;
    final photos = Directory(json['photoDirectory'] as String).absolute.path
        .replaceAll('\\', '/');
    final root = documents!.absolute.path
        .replaceAll('\\', '/')
        .replaceAll(RegExp(r'/+$'), '');
    if (!validScanId(id) ||
        !photos.startsWith('$root/') ||
        photos.split(RegExp(r'[/\\]')).contains('..')) {
      throw const FormatException('Đường dẫn bộ ảnh đã lưu không hợp lệ.');
    }
    final modelFile = json['modelFile'] as String?;
    if (modelFile != null &&
        !RegExp(r'^model_[0-9a-f-]{36}\.glb$').hasMatch(modelFile)) {
      throw const FormatException('Tên tệp mô hình không hợp lệ.');
    }
    return ScanRequest(
      requestId: id,
      baseUrl: backendAddress(json['baseUrl'] as String),
      name: json['name'] as String,
      useMeshy: json['useMeshy'] as bool? ?? false,
      video: json['video'] == null
          ? null
          : VideoInput.fromJson(
              Map<String, dynamic>.from(json['video'] as Map),
              '${(await directory()).path}/videos',
            ),
      createdAt: DateTime.parse(
        (json['createdAt'] ?? (json['batch'] as Map)['createdAt']) as String,
      ).toUtc(),
      dateEstimated:
          json['dateEstimated'] as bool? ?? (json['createdAt'] == null),
      batch: PhotoBatch.fromJson(
        Map<String, dynamic>.from(json['batch'] as Map),
        photos,
      ),
      scan: json['scan'] == null
          ? null
          : ServerScan.fromJson(Map<String, dynamic>.from(json['scan'] as Map)),
      modelFile: modelFile,
    );
  }
}
