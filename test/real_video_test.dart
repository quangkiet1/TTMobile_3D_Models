// Transport fixtures only; these tests do not assert reconstructed shape/rendering.
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:object_3d_scanner/models/scan_job.dart';
import 'package:object_3d_scanner/services/api/scan_api.dart';
import 'package:object_3d_scanner/services/scan_transfer_controller.dart';
import 'package:object_3d_scanner/services/storage/scan_transfer_store.dart';

import 'scan_transfer_test.dart' as fixture;

class RealVideoApi extends ScanApi {
  RealVideoApi() : super('http://127.0.0.1:8013');
  final bytes = fixture.modelFixture();
  String digest = 'a' * 64;
  int posts = 0, reviews = 0, downloads = 0;
  bool missing = false;
  String state = 'processing';
  Map<String, dynamic> json() => {
    'scanId': fixture.scanId,
    'source': 'video',
    'imageCount': 59,
    'status': state,
    'stage': state == 'processing' ? 'awaiting_viewer' : 'finished',
    'mock': false,
    'pipelineMode': 'real',
    'inputVideoSha256': digest,
    'model': state == 'failed'
        ? null
        : {
            'bytes': bytes.length,
            'sha256': sha256.convert(bytes).toString(),
            'triangles': 1,
          },
    'error': state == 'failed'
        ? {'code': 'MODEL_VISUAL_REJECTED', 'message': 'Chưa đạt hình dạng'}
        : null,
  };
  @override
  Future<bool> check({CancelToken? cancelToken}) async => true;
  @override
  Future<ServerScan> submit(
    ScanRequest request, {
    required ProgressCallback onProgress,
    CancelToken? cancelToken,
  }) async {
    posts++;
    throw StateError('Recovery must not upload or create a second job');
  }

  @override
  Future<ServerScan?> findVideo(String sha, {CancelToken? cancelToken}) async =>
      missing ? null : ServerScan.fromJson(json());
  @override
  Future<ServerScan> status(String id, {CancelToken? cancelToken}) async =>
      ServerScan.fromJson(json());
  @override
  Future<void> download(
    ServerScan scan,
    String destination, {
    required ProgressCallback onProgress,
    required CancelToken cancelToken,
  }) async {
    downloads++;
    await File(destination).writeAsBytes(bytes);
    onProgress(bytes.length, bytes.length);
  }

  @override
  Future<ServerScan> reviewViewer(
    ServerScan scan, {
    required bool loaded,
    required bool accepted,
    CancelToken? cancelToken,
  }) async {
    reviews++;
    state = loaded && accepted ? 'completed' : 'failed';
    return ServerScan.fromJson(json());
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late Directory root;
  late File clip;
  late RealVideoApi api;
  late ScanTransferController controller;
  setUp(() async {
    root = await Directory.systemTemp.createTemp('real_video_protocol_');
    clip = await File('${root.path}/fixture.video')
        .writeAsString('synthetic transport video');
    api = RealVideoApi()
      ..digest = sha256.convert(await clip.readAsBytes()).toString();
    controller = ScanTransferController(
      store: ScanTransferStore(documents: root),
      apiFactory: (_) => api,
      autoDownloadVideo: true,
      allowLanHttp: true,
      pollInterval: const Duration(hours: 1),
    );
    await controller.initialize();
    await controller.configure('http://127.0.0.1:8013');
  });
  tearDown(() async {
    controller.dispose();
    await root.delete(recursive: true);
  });

  test('59-frame candidate downloads without being marked completed; review is explicit', () async {
    await controller.receiveExistingVideo(clip.path, 'Real protocol fixture');
    expect(
      controller.phase,
      TransferPhase.completed,
      reason: controller.message,
    );
    expect(controller.request!.scan!.awaitingViewer, isTrue);
    expect(controller.request!.scan!.status, ScanStatus.processing);
    expect(api.posts, 0);
    expect(api.reviews, 0);
    expect(api.downloads, 1);
    final restored = await controller.store.load();
    expect(restored!.scan!.inputVideoSha256, api.digest);
    expect(restored.scan!.imageCount, 59);
    expect(restored.modelFile, isNotNull);
    await controller.reviewCurrent(loaded: true, accepted: true);
    expect(api.reviews, 1);
    expect(controller.request!.scan!.status, ScanStatus.completed);
    expect(api.downloads, 1);
  });

  test(
    'rejecting geometry keeps local bytes and never reports a successful scan',
    () async {
      await controller.receiveExistingVideo(
        clip.path,
        'Rejected protocol fixture',
      );
      final filename = controller.request!.modelFile!;
      await controller.reviewCurrent(loaded: true, accepted: false);
      expect(controller.phase, TransferPhase.failed);
      expect(controller.request!.scan!.model, isNull);
      expect(
        await File('${(await controller.store.directory()).path}/$filename')
            .exists(),
        isTrue,
      );
      expect(api.reviews, 1);
    },
  );

  test(
    'different video digest cannot be adopted and no upload is issued',
    () async {
      api.digest = 'b' * 64;
      await controller.receiveExistingVideo(clip.path, 'Mismatch');
      expect(controller.request, isNull);
      expect(api.downloads, 0);
      expect(api.posts, 0);
      expect(controller.message, contains('không khớp'));
    },
  );

  test('missing server job does not upload or substitute a sample', () async {
    api.missing = true;
    await controller.receiveExistingVideo(clip.path, 'Missing');
    expect(controller.request, isNull);
    expect(api.downloads, 0);
    expect(api.posts, 0);
    expect(controller.phase, TransferPhase.idle);
    final videos = Directory(
      '${(await controller.store.directory()).path}/videos',
    );
    expect(videos.listSync(), isEmpty);
  });

  test('only exact awaiting_viewer permits an early candidate download; 81 frames rejected', () {
    final candidate = ServerScan.fromJson(api.json());
    expect(candidate.canDownloadModel, isTrue);
    final other = api.json()..['stage'] = '08_dense_cpu';
    expect(ServerScan.fromJson(other).canDownloadModel, isFalse);
    final invalid = api.json()..['imageCount'] = 81;
    expect(() => ServerScan.fromJson(invalid), throwsFormatException);
  });

  test(
    'real client refuses MOCK and binds review to hash and user decision',
    () async {
      Map? posted;
      final dio = Dio()
        ..httpClientAdapter = fixture.Adapter((options, bytes) async {
          if (options.path == '/health') {
            return fixture.jsonResponse({'pipelineMode': 'mock'});
          }
          posted = options.data as Map;
          api.state = 'completed';
          return fixture.jsonResponse(api.json());
        });
      final client = ScanApi(
        'http://127.0.0.1:8013',
        dio: dio,
        localOnly: true,
        requiredMode: 'real',
      );
      await expectLater(client.check(), throwsA(isA<ScanApiException>()));
      final scan = ServerScan.fromJson(api.json());
      await client.reviewViewer(scan, loaded: true, accepted: true);
      expect(posted!['sha256'], scan.model!.sha256);
      expect(posted!['accepted'], isTrue);
      expect(posted!['renderer'], 'android-model-viewer');
      client.close();
    },
  );
}
