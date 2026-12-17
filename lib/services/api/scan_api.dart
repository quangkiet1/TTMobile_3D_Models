import 'dart:io';
import 'dart:convert';

import 'package:crypto/crypto.dart';
import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';

import '../../models/scan_job.dart';
import '../../library/library_store.dart';

String lanBackendAddress(String input) {
  final normalized = backendAddress(input);
  final host = Uri.parse(normalized).host;
  final ip = InternetAddress.tryParse(host);
  final parts = ip?.rawAddress;
  if (ip == null ||
      ip.type != InternetAddressType.IPv4 ||
      !(parts![0] == 10 ||
          parts[0] == 127 ||
          (parts[0] == 172 && parts[1] >= 16 && parts[1] <= 31) ||
          (parts[0] == 192 && parts[1] == 168))) {
    throw const FormatException(
      'Nhập IPv4 nội bộ của PC (10.x, 172.16–31.x hoặc 192.168.x).',
    );
  }
  return normalized;
}

class ScanApi {
  ScanApi(String address, {Dio? dio, bool localOnly = false, this.requiredMode})
    : baseUrl = localOnly
          ? lanBackendAddress(address)
          : backendAddress(address),
      client = dio ?? Dio() {
    client.options = BaseOptions(
      baseUrl: '$baseUrl/',
      connectTimeout: const Duration(seconds: 10),
      sendTimeout: const Duration(minutes: 5),
      receiveTimeout: const Duration(seconds: 30),
      followRedirects: false,
    );
  }
  final String baseUrl;
  final Dio client;
  final String? requiredMode;

  void _checkMode(Map<String, dynamic>? json) {
    if (requiredMode != null && json?['pipelineMode'] != requiredMode) {
      throw ScanApiException(
        requiredMode == 'real'
            ? 'Máy chủ đang ở chế độ MOCK. Kết nối backend real để dựng từ video; không dùng GLB mẫu.'
            : 'Màn kiểm thử này chỉ nhận server MOCK.',
      );
    }
  }

  Future<T> _call<T>(Future<T> Function() action) async {
    try {
      return await action();
    } on DioException catch (error) {
      if (CancelToken.isCancel(error)) {
        throw const ScanApiException(
          'Đã dừng yêu cầu trên điện thoại.',
          retryable: true,
        );
      }
      final status = error.response?.statusCode;
      final body = error.response?.data;
      final detail = body is Map ? body['detail'] : null;
      final message = detail is Map && detail['message'] is String
          ? detail['message'] as String
          : null;
      if (status != null) {
        throw ScanApiException(
          message ??
              'Máy chủ trả lỗi HTTP $status. Hãy kiểm tra dữ liệu và phiên bản backend.',
          status: status,
          retryable: status == 408 || status == 429 || status >= 500,
        );
      }
      throw ScanApiException(
        error.type == DioExceptionType.connectionTimeout ||
                error.type == DioExceptionType.receiveTimeout ||
                error.type == DioExceptionType.sendTimeout
            ? 'Kết nối quá thời gian. Kiểm tra mạng và máy chủ, rồi thử kết nối lại.'
            : 'Không kết nối được máy chủ. Kiểm tra địa chỉ, Wi-Fi hoặc kết nối USB và backend đang chạy.',
        retryable: true,
        connectionFailure: true,
      );
    } on FormatException {
      throw const ScanApiException(
        'Dữ liệu máy chủ không đúng định dạng. Kiểm tra địa chỉ và cập nhật backend.',
      );
    } on TypeError {
      throw const ScanApiException(
        'Phản hồi máy chủ thiếu thông tin cần thiết. Hãy cập nhật backend.',
      );
    } on ArgumentError {
      throw const ScanApiException(
        'Trạng thái máy chủ chưa được ứng dụng hỗ trợ.',
      );
    }
  }

  Future<bool> check({CancelToken? cancelToken}) => _call(() async {
    final response = await client.get<Map<String, dynamic>>(
      '/health',
      cancelToken: cancelToken,
    );
    final data = response.data!;
    _checkMode(data);
    if (data['status'] != 'ok' ||
        data['capabilities'] is! Map ||
        (data['capabilities'] as Map)['requestLookup'] != true ||
        (data['capabilities'] as Map)['idempotency'] != true) {
      throw const ScanApiException(
        'Backend chưa hỗ trợ gửi lại an toàn. Hãy khởi động lại backend bằng mã Giai đoạn 6.',
      );
    }
    return data['workerOnline'] == true;
  });

  Future<ServerScan?> findRequest(
    String requestId, {
    CancelToken? cancelToken,
  }) async {
    try {
      return await _call(() async {
        final response = await client.get<Map<String, dynamic>>(
          '/scans/by-request/$requestId',
          cancelToken: cancelToken,
        );
        _checkMode(response.data);
        return ServerScan.fromJson(response.data!);
      });
    } on ScanApiException catch (error) {
      if (error.status == 404) return null;
      rethrow;
    }
  }

  Future<void> checkVideo({CancelToken? cancelToken}) => _call(() async {
    final response = await client.get<Map<String, dynamic>>(
      '/health',
      cancelToken: cancelToken,
    );
    final capabilities = response.data?['capabilities'];
    _checkMode(response.data);
    if (capabilities is! Map || capabilities['video'] != true) {
      throw const ScanApiException(
        'Backend chưa hỗ trợ video. Hãy khởi động lại API và worker bằng bản mới.',
      );
    }
  });

  Future<ServerScan?> findVideo(String sha, {CancelToken? cancelToken}) async {
    if (!RegExp(r'^[a-f0-9]{64}$').hasMatch(sha)) {
      throw const FormatException('Invalid video SHA-256');
    }
    try {
      return await _call(() async {
        final response = await client.get<Map<String, dynamic>>(
          '/scans/by-video/$sha',
          cancelToken: cancelToken,
        );
        _checkMode(response.data);
        final scan = ServerScan.fromJson(response.data!);
        if (scan.source != 'video' || scan.inputVideoSha256 != sha) {
          throw const FormatException('Video result does not match selection');
        }
        return scan;
      });
    } on ScanApiException catch (error) {
      if (error.status == 404) return null;
      rethrow;
    }
  }

  Future<void> checkMeshy({CancelToken? cancelToken}) => _call(() async {
    final response = await client.get<Map<String, dynamic>>(
      '/health',
      cancelToken: cancelToken,
    );
    final capabilities = response.data?['capabilities'];
    if (capabilities is! Map || capabilities['meshy'] != true) {
      throw const ScanApiException(
        'Máy chủ chưa bật Meshy. Cần cấu hình API key và cho phép sử dụng credits.',
      );
    }
    if (response.data?['workerOnline'] != true) {
      throw const ScanApiException(
        'Worker dựng mô hình chưa chạy. Hãy khởi động lại phiên backend.',
      );
    }
  });

  Future<ServerScan> submit(
    ScanRequest request, {
    required ProgressCallback onProgress,
    CancelToken? cancelToken,
  }) => _call(() async {
    final form = FormData();
    form.fields.add(MapEntry('name', request.name));
    final video = request.video;
    if (video != null) {
      final file = File(video.path);
      if (!await file.exists() ||
          await file.length() != video.bytes ||
          (await sha256.bind(file.openRead()).first).toString() !=
              video.sha256) {
        throw const ScanApiException(
          'Video đã mất hoặc thay đổi. Hãy chọn lại video.',
        );
      }
      form.files.add(
        MapEntry(
          'file',
          await MultipartFile.fromFile(video.path, filename: 'capture.mp4'),
        ),
      );
    } else if (request.useMeshy && !validMeshyPhotos(request.batch)) {
      throw const ScanApiException(
        'Chọn 1–4 ảnh khác nhau, tối đa 20 MB mỗi ảnh.',
      );
    } else if (!request.useMeshy && !request.batch.meetsMinimumCount) {
      throw const ScanApiException('Chỉ gửi 8–9 ảnh thủ công.');
    }
    for (final photo in request.batch.photos) {
      final file = File(photo.path);
      if (!await file.exists() ||
          await file.length() != photo.bytes ||
          (request.useMeshy &&
              (await sha256.bind(file.openRead()).first).toString() !=
                  photo.sha256)) {
        throw const ScanApiException(
          'Một ảnh đã mất hoặc thay đổi. Quay lại bộ ảnh để chọn lại.',
        );
      }
      form.files.add(
        MapEntry(
          'files',
          await MultipartFile.fromFile(photo.path, filename: photo.fileName),
        ),
      );
    }
    final response = await client.post<Map<String, dynamic>>(
      switch (request.source) {
        meshySource => '/scans/meshy',
        'video' => '/scans/video',
        _ => '/scans',
      },
      data: form,
      options: Options(headers: {'Idempotency-Key': request.requestId}),
      onSendProgress: onProgress,
      cancelToken: cancelToken,
    );
    _checkMode(response.data);
    return ServerScan.fromJson(response.data!);
  });

  Future<ServerScan> status(String id, {CancelToken? cancelToken}) =>
      _call(() async {
        final response = await client.get<Map<String, dynamic>>(
          '/scans/$id',
          cancelToken: cancelToken,
        );
        _checkMode(response.data);
        final scan = ServerScan.fromJson(response.data!);
        if (scan.id != id) throw const FormatException('Wrong scan ID');
        return scan;
      });

  Future<void> download(
    ServerScan scan,
    String destination, {
    required ProgressCallback onProgress,
    required CancelToken cancelToken,
  }) => _call(() async {
    await client.download(
      '/scans/${scan.id}/model',
      destination,
      cancelToken: cancelToken,
      options: Options(receiveTimeout: const Duration(minutes: 2)),
      onReceiveProgress: (received, total) {
        if (received > scan.model!.bytes) {
          cancelToken.cancel('Model exceeds expected size');
        }
        onProgress(received, scan.model!.bytes);
      },
    );
  });

  Future<ServerScan> reviewViewer(
    ServerScan scan, {
    required bool loaded,
    required bool accepted,
    CancelToken? cancelToken,
  }) => _call(() async {
    if (!scan.awaitingViewer || (accepted && !loaded)) {
      throw const ScanApiException('Mô hình chưa chờ xác nhận hiển thị.');
    }
    final response = await client.post<Map<String, dynamic>>(
      '/scans/${scan.id}/viewer-review',
      data: {
        'sha256': scan.model!.sha256,
        'loaded': loaded,
        'accepted': accepted,
        'renderer': 'android-model-viewer',
      },
      cancelToken: cancelToken,
    );
    _checkMode(response.data);
    final reviewed = ServerScan.fromJson(response.data!);
    if (reviewed.id != scan.id) {
      throw const FormatException('Wrong review scan ID');
    }
    return reviewed;
  });

  void close() => client.close(force: true);
}

Future<void> checkDownloadedModel(String path, ModelResult model) async {
  if (model.isMock) {
    final checked = await inspectGlb(path);
    if (checked['bytes'] != model.bytes || checked['sha256'] != model.sha256) {
      throw const FormatException('GLB MOCK không khớp máy chủ.');
    }
    return;
  }
  await compute(_checkModel, {
    'path': path,
    'bytes': model.bytes,
    'sha256': model.sha256,
  });
}

Future<void> _checkModel(Map<String, Object> input) async {
  final file = File(input['path'] as String);
  if (!await file.exists() || await file.length() != input['bytes']) {
    throw const FormatException('File GLB bị thiếu hoặc sai kích thước.');
  }
  if ((await sha256.bind(file.openRead()).first).toString() !=
      input['sha256']) {
    throw const FormatException('Mã SHA-256 của mô hình không khớp máy chủ.');
  }
  final handle = await file.open();
  try {
    final header = await handle.read(20);
    if (header.length != 20) throw const FormatException('Thiếu header GLB.');
    final data = ByteData.sublistView(Uint8List.fromList(header));
    final jsonLength = data.getUint32(12, Endian.little);
    if (data.getUint32(0, Endian.little) != 0x46546c67 ||
        data.getUint32(4, Endian.little) != 2 ||
        data.getUint32(8, Endian.little) != input['bytes'] ||
        data.getUint32(16, Endian.little) != 0x4e4f534a ||
        jsonLength < 2 ||
        jsonLength > 4 * 1024 * 1024 ||
        jsonLength % 4 != 0) {
      throw const FormatException('Header mô hình GLB không hợp lệ.');
    }
    final document = jsonDecode(
      utf8.decode(await handle.read(jsonLength)),
    ) as Map<String, dynamic>;
    final buffers = document['buffers'] as List;
    final images = document['images'] as List;
    if (document['asset']['version'] != '2.0' ||
        (document['meshes'] as List).isEmpty ||
        buffers.length != 1 ||
        (buffers.first as Map).containsKey('uri') ||
        images.isEmpty ||
        images.any(
          (image) =>
              image is! Map ||
              image.containsKey('uri') ||
              !image.containsKey('bufferView'),
        )) {
      throw const FormatException('Mô hình thiếu mesh hoặc texture nhúng.');
    }
    final binary = await handle.read(8);
    if (binary.length != 8) {
      throw const FormatException('Thiếu dữ liệu nhị phân GLB.');
    }
    final chunk = ByteData.sublistView(Uint8List.fromList(binary));
    if (chunk.getUint32(4, Endian.little) != 0x004e4942 ||
        28 + jsonLength + chunk.getUint32(0, Endian.little) != input['bytes']) {
      throw const FormatException(
        'Dữ liệu GLB bị cắt hoặc có tài nguyên ngoài.',
      );
    }
  } finally {
    await handle.close();
  }
}
