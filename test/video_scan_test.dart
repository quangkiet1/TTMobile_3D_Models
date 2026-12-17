import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:object_3d_scanner/library/library_store.dart';
import 'package:object_3d_scanner/models/scan_job.dart';
import 'package:object_3d_scanner/models/photo_batch.dart';
import 'package:object_3d_scanner/screens/video_scan_screen.dart';
import 'package:object_3d_scanner/services/api/scan_api.dart';
import 'package:object_3d_scanner/services/backend_connection_monitor.dart';
import 'package:object_3d_scanner/services/scan_library_bridge.dart';
import 'package:object_3d_scanner/services/scan_transfer_controller.dart';
import 'package:object_3d_scanner/services/storage/scan_transfer_store.dart';

import 'scan_transfer_test.dart' as transport;

const jobId = '78aace28-52f5-45a4-937a-b4d1720c87a3';

class MockVideoApi extends ScanApi {
  MockVideoApi() : super('http://127.0.0.1:8012');
  final bytes = File('assets/models/Box.glb').readAsBytesSync();
  int posts = 0;
  bool offline = false, lostPost = false, corrupt = false;
  ServerScan? accepted;
  Map<String, dynamic> json(String status) => {
    'scanId': jobId,
    'status': status,
    'source': 'video',
    'imageCount': 0,
    'mock': true,
    'pipelineMode': 'mock',
    'progress': null,
    'model': status == 'completed'
        ? {
            'bytes': bytes.length,
            'sha256': sha256.convert(bytes).toString(),
            'triangles': 12,
            'mock': true,
          }
        : null,
    'error': status == 'failed'
        ? {'code': 'MOCK_PIPELINE_FAILED', 'message': 'Job MOCK thất bại'}
        : null,
  };
  void finish([String status = 'completed']) =>
      accepted = ServerScan.fromJson(json(status));
  @override
  Future<bool> check({CancelToken? cancelToken}) async {
    if (offline) {
      throw const ScanApiException(
        'Không kết nối được PC',
        connectionFailure: true,
        retryable: true,
      );
    }
    return true;
  }

  @override
  Future<void> checkVideo({CancelToken? cancelToken}) async =>
      check(cancelToken: cancelToken);
  @override
  Future<ServerScan?> findRequest(
    String requestId, {
    CancelToken? cancelToken,
  }) async => accepted;
  @override
  Future<ServerScan> submit(
    ScanRequest request, {
    required ProgressCallback onProgress,
    CancelToken? cancelToken,
  }) async {
    posts++;
    accepted = ServerScan.fromJson(json('queued'));
    if (lostPost) {
      throw const ScanApiException(
        'Mất phản hồi POST',
        connectionFailure: true,
        retryable: true,
      );
    }
    return accepted!;
  }

  @override
  Future<ServerScan> status(String id, {CancelToken? cancelToken}) async {
    await check(cancelToken: cancelToken);
    return accepted!;
  }

  @override
  Future<void> download(
    ServerScan scan,
    String destination, {
    required ProgressCallback onProgress,
    required CancelToken cancelToken,
  }) async {
    await check(cancelToken: cancelToken);
    await File(destination)
        .writeAsBytes(corrupt ? bytes.take(30).toList() : bytes);
    onProgress(bytes.length, bytes.length);
  }
}

Future<void> until(bool Function() ready) async {
  for (var i = 0; i < 300; i++) {
    if (ready()) return;
    await Future<void>.delayed(const Duration(milliseconds: 10));
  }
  fail('Timed out waiting for transfer state');
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late Directory directory;
  late ScanTransferStore store;
  late MockVideoApi api;
  late File clip;
  ScanTransferController controller() => ScanTransferController(
    store: store,
    apiFactory: (_) => api,
    autoDownloadVideo: true,
    allowLanHttp: true,
    pollInterval: const Duration(milliseconds: 15),
    connectionMonitor: BackendConnectionMonitor(
      probe: (_, _) async => true,
      interval: const Duration(hours: 1),
    ),
  );
  setUp(() async {
    directory = await Directory.systemTemp.createTemp('video_m2_');
    store = ScanTransferStore(
      documents: directory,
      directoryName: 'video_scan_transfer',
    );
    api = MockVideoApi();
    clip = await File('${directory.path}/synthetic.mp4')
        .writeAsString('Synthetic video bytes for transport unit tests only');
  });
  tearDown(() async => directory.delete(recursive: true));

  test('M2 client refuses a real server before video upload', () async {
    final dio = Dio()
      ..httpClientAdapter = transport.Adapter(
        (_, _) async => transport.jsonResponse({
          'status': 'ok',
          'pipelineMode': 'real',
          'workerOnline': true,
          'capabilities': {
            'requestLookup': true,
            'idempotency': true,
            'video': true,
          },
        }),
      );
    final guarded = ScanApi(
      'http://127.0.0.1:8012',
      dio: dio,
      localOnly: true,
      requiredMode: 'mock',
    );
    await expectLater(guarded.check(), throwsA(isA<ScanApiException>()));
    guarded.close();
  });

  testWidgets(
    'choosing a new video clears completed-job preview and shows the new selection',
    (tester) async {
      await tester.runAsync(() async {
        final old = await store.importVideo(
          clip.path,
          displayName: 'old.mp4',
          durationMilliseconds: 2000,
        );
        api.finish();
        await store.save(
          ScanRequest(
            requestId: jobId,
            baseUrl: 'http://127.0.0.1:8012',
            name: 'Old job',
            batch: PhotoBatch.empty(),
            video: old,
            scan: api.accepted,
          ),
        );
      });
      final transfer = controller();
      await tester.pumpWidget(
        MaterialApp(
          home: VideoScanScreen(
            library: LibraryStore(documents: directory),
            transfer: transfer,
            pickVideo: (_) async => XFile(clip.path),
            videoInfo: (_) async => {'durationMilliseconds': 2000},
          ),
        ),
      );
      for (var i = 0; i < 60; i++) {
        await tester.runAsync(
          () => Future<void>.delayed(const Duration(milliseconds: 10)),
        );
        await tester.pump(const Duration(milliseconds: 30));
      }
      expect(find.widgetWithText(TextField, 'Old job'), findsOneWidget);
      await tester.ensureVisible(find.text('Chọn video'));
      await tester.tap(find.text('Chọn video'));
      for (var i = 0; i < 100; i++) {
        await tester.runAsync(
          () => Future<void>.delayed(const Duration(milliseconds: 10)),
        );
        await tester.pump(const Duration(milliseconds: 30));
      }
      expect(transfer.request, isNull);
      expect(find.textContaining('synthetic.mp4'), findsOneWidget);
      expect(api.posts, 0);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
    },
  );

  test(
    'LAN address validation rejects public IP, credentials and non-root URL',
    () {
      for (final address in [
        'http://192.168.2.21:8012',
        'http://10.0.2.2:8001',
        'http://127.0.0.1:8012',
      ]) {
        expect(lanBackendAddress(address), address);
      }
      for (final address in [
        'http://8.8.8.8:80',
        'http://user:secret@192.168.1.1',
        'http://192.168.1.1/docs',
        'http://example.com',
      ]) {
        expect(() => lanBackendAddress(address), throwsFormatException);
      }
    },
  );

  test('mock marker survives JSON; an unmarked zero-frame video cannot claim real success', () {
    api.finish();
    expect(ServerScan.fromJson(api.accepted!.toJson()).isMock, isTrue);
    final forged = api.json('completed')..['mock'] = false;
    expect(() => ServerScan.fromJson(forged), throwsFormatException);
  });

  test('pending video and lost POST resume without a second job; mock import is persistent and idempotent', () async {
    final old = await Directory('${directory.path}/scan_transfer').create();
    await File('${old.path}/keep.json').writeAsString('old scanner data');
    final transfer = controller();
    await transfer.initialize();
    expect(transfer.baseUrl, isEmpty);
    await transfer.configure('http://127.0.0.1:8012');
    api.lostPost = true;
    await transfer.startVideo(
      clip.path,
      'Demo',
      displayName: 'clip.mp4',
      durationMilliseconds: 2000,
    );
    expect(transfer.phase, TransferPhase.paused);
    expect(api.posts, 1);
    transfer.dispose();
    final reopened = controller();
    await reopened.initialize();
    expect(reopened.storageReady, isTrue, reason: reopened.message);
    await reopened.retry();
    api.offline = true;
    await until(() => reopened.phase == TransferPhase.paused && !reopened.busy);
    expect(reopened.request?.scan?.id, jobId);
    api.offline = false;
    api.finish();
    await reopened.retry();
    expect(reopened.phase, TransferPhase.completed, reason: reopened.message);
    expect(api.posts, 1);
    final library = LibraryStore(documents: directory);
    final bridge = ScanLibraryBridge(library, store);
    final model = await bridge.save(reopened.request!);
    expect((await bridge.save(reopened.request!)).id, model.id);
    expect(await library.load(), hasLength(1));
    await library.rename(model, 'Đã đổi tên');
    final loaded = (await library.load()).single;
    expect(loaded.name, startsWith('MOCK · '));
    expect(loaded.mock, isTrue);
    await library.verify(loaded);
    expect(
      await File('${old.path}/keep.json').readAsString(),
      'old scanner data',
    );
    reopened.dispose();
    api.offline = true;
    final offline = controller();
    await offline.initialize();
    expect(offline.phase, TransferPhase.completed);
    expect(offline.request!.video!.durationMilliseconds, 2000);
    offline.dispose();
  });

  test('a failed job cannot be downloaded; corrupt GLB is discarded then retry succeeds', () async {
    final transfer = controller();
    await transfer.initialize();
    await transfer.configure('http://127.0.0.1:8012');
    await transfer.startVideo(clip.path, 'Failure');
    api.finish('failed');
    await transfer.retry();
    expect(transfer.phase, TransferPhase.failed);
    expect(transfer.request!.modelFile, isNull);
    await transfer.clearCurrent();
    api.accepted = null;
    await transfer.startVideo(clip.path, 'Corrupt');
    api.finish();
    api.corrupt = true;
    await transfer.retry();
    expect(transfer.phase, TransferPhase.paused);
    expect(transfer.request!.modelFile, isNull);
    expect(
      (await store.directory()).listSync().where(
        (f) => f.path.endsWith('.part'),
      ),
      isEmpty,
    );
    api.corrupt = false;
    await transfer.retry();
    expect(transfer.phase, TransferPhase.completed);
    transfer.dispose();
  });

  testWidgets(
    'video-only screen displays duration, name, size and real pipeline notice on a small display',
    (tester) async {
      tester.view.physicalSize = const Size(360, 800);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(
        MaterialApp(
          home: VideoScanScreen(
            library: LibraryStore(documents: directory),
            transfer: controller(),
            pickVideo: (_) async => XFile(clip.path, name: 'synthetic.mp4'),
            videoInfo: (_) async => {'durationMilliseconds': 2000},
          ),
        ),
      );
      for (var i = 0; i < 40; i++) {
        await tester.runAsync(
          () => Future<void>.delayed(const Duration(milliseconds: 10)),
        );
        await tester.pump(const Duration(milliseconds: 30));
      }
      await tester.ensureVisible(find.text('Chọn video'));
      await tester.tap(find.text('Chọn video'));
      for (var i = 0; i < 60; i++) {
        await tester.runAsync(
          () => Future<void>.delayed(const Duration(milliseconds: 10)),
        );
        await tester.pump(const Duration(milliseconds: 30));
      }
      expect(find.textContaining('synthetic.mp4'), findsOneWidget);
      expect(find.textContaining('2.0 giây'), findsOneWidget);
      expect(
        find.textContaining('không dùng GLB mẫu khi dựng lỗi'),
        findsOneWidget,
      );
      expect(find.text('Chọn ảnh'), findsNothing);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox());
    },
  );
}
