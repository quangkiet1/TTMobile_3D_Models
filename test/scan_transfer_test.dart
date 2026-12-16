import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:crypto/crypto.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:object_3d_scanner/models/photo_batch.dart';
import 'package:object_3d_scanner/models/scan_job.dart';
import 'package:object_3d_scanner/screens/meshy_photo_selection_screen.dart';
import 'package:object_3d_scanner/screens/scan_transfer_screen.dart';
import 'package:object_3d_scanner/services/api/scan_api.dart';
import 'package:object_3d_scanner/services/scan_transfer_controller.dart';
import 'package:object_3d_scanner/services/storage/scan_transfer_store.dart';

const scanId = '12345678-1234-4234-8234-123456789abc';

Map<String, dynamic> scanJson({
  String status = 'processing',
  Map<String, Object>? model,
  String? error,
}) => {
  'scanId': scanId,
  'status': status,
  'imageCount': 8,
  'stage': '08_dense_cpu',
  'model': model,
  'error': error == null ? null : {'message': error},
};

// A tiny embedded GLB container for transport validation only, never a scan result.
Uint8List modelFixture({bool externalImage = false}) {
  final document = <String, Object>{
    'asset': {'version': '2.0'},
    'meshes': [
      {'primitives': []},
    ],
    'buffers': [
      {'byteLength': 4},
    ],
    'images': [
      externalImage
          ? {'uri': 'https://example.invalid/texture.png'}
          : {'bufferView': 0},
    ],
  };
  final json = utf8.encode(jsonEncode(document)).toList(growable: true);
  while (json.length % 4 != 0) {
    json.add(32);
  }
  final bytes = Uint8List(28 + json.length + 4);
  final header = ByteData.sublistView(bytes);
  header.setUint32(0, 0x46546c67, Endian.little);
  header.setUint32(4, 2, Endian.little);
  header.setUint32(8, bytes.length, Endian.little);
  header.setUint32(12, json.length, Endian.little);
  header.setUint32(16, 0x4e4f534a, Endian.little);
  bytes.setRange(20, 20 + json.length, json);
  header.setUint32(20 + json.length, 4, Endian.little);
  header.setUint32(24 + json.length, 0x004e4942, Endian.little);
  return bytes;
}

ModelResult fixtureMetadata(List<int> bytes) => ModelResult.fromJson({
  'bytes': bytes.length,
  'sha256': sha256.convert(bytes).toString(),
  'triangles': 1,
});

class Adapter implements HttpClientAdapter {
  Adapter(this.handle);
  final Future<ResponseBody> Function(RequestOptions, List<int>) handle;
  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    final bytes = <int>[];
    if (requestStream != null) {
      await for (final chunk in requestStream) {
        bytes.addAll(chunk);
      }
    }
    return handle(options, bytes);
  }

  @override
  void close({bool force = false}) {}
}

ResponseBody jsonResponse(Object value, [int status = 200]) =>
    ResponseBody.fromString(
      jsonEncode(value),
      status,
      headers: {
        Headers.contentTypeHeader: ['application/json'],
      },
    );

class FakeApi extends ScanApi {
  FakeApi() : super('http://test.invalid');
  int posts = 0;
  bool losePostResponse = false;
  bool failStatus = false;
  bool failCheck = false;
  ServerScan? accepted;
  final bytes = modelFixture();
  bool corruptDownload = false;
  @override
  Future<bool> check({CancelToken? cancelToken}) async {
    if (failCheck) throw const ScanApiException('offline', retryable: true);
    return true;
  }

  @override
  Future<void> checkMeshy({CancelToken? cancelToken}) async {}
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
    accepted = ServerScan.fromJson({
      ...scanJson(),
      'source': request.source,
      'imageCount': request.batch.photos.length,
    });
    onProgress(10, 10);
    if (losePostResponse) {
      throw const ScanApiException('lost response', retryable: true);
    }
    return accepted!;
  }

  @override
  Future<ServerScan> status(String id, {CancelToken? cancelToken}) async {
    if (failStatus) throw const ScanApiException('offline', retryable: true);
    return accepted!;
  }

  @override
  Future<void> download(
    ServerScan scan,
    String destination, {
    required ProgressCallback onProgress,
    required CancelToken cancelToken,
  }) async {
    await File(destination).writeAsBytes(
      corruptDownload ? bytes.sublist(0, bytes.length - 1) : bytes,
    );
    onProgress(bytes.length, bytes.length);
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late Directory root;
  late PhotoBatch batch;
  setUp(() async {
    root = await Directory.systemTemp.createTemp('object3d_transfer_');
    final photos = await Directory('${root.path}/photos').create();
    final items = <ScanPhoto>[];
    for (var index = 0; index < 8; index++) {
      final file = await File('${photos.path}/photo_unit_$index.jpg')
          .writeAsBytes([index, 1, 2]);
      items.add(
        ScanPhoto(
          id: 'p$index',
          path: file.path,
          originalName: file.uri.pathSegments.last,
          source: PhotoSource.camera,
          sha256: sha256.convert([index, 1, 2]).toString(),
          width: 640,
          height: 480,
          bytes: 3,
          addedAt: DateTime.now(),
        ),
      );
    }
    batch = PhotoBatch(id: 'unit', createdAt: DateTime.now(), photos: items);
  });
  tearDown(() async {
    // Only this test's newly allocated directory may be recursively removed.
    final path = root.absolute.path;
    if (!root.uri.pathSegments
        .where((s) => s.isNotEmpty)
        .last
        .startsWith('object3d_transfer_')) {
      throw StateError('Unsafe fixture path');
    }
    await Directory(path).delete(recursive: true);
  });

  testWidgets('Meshy selection caps at four and moves the front photo first', (
    tester,
  ) async {
    await tester.binding.setSurfaceSize(const Size(500, 1400));
    addTearDown(() => tester.binding.setSurfaceSize(null));
    PhotoBatch? selected;
    await tester.pumpWidget(
      MaterialApp(
        home: Builder(
          builder: (context) => TextButton(
            onPressed: () async {
              selected = await Navigator.of(context).push<PhotoBatch>(
                MaterialPageRoute(
                  builder: (_) => MeshyPhotoSelectionScreen(batch: batch),
                ),
              );
            },
            child: const Text('Open selection'),
          ),
        ),
      ),
    );
    await tester.tap(find.text('Open selection'));
    await tester.pumpAndSettle();
    for (final index in [3, 2, 1, 4]) {
      await tester.tap(find.text('Chọn ảnh $index'));
      await tester.pumpAndSettle();
    }
    final fifth = tester.widget<CheckboxListTile>(
      find.widgetWithText(CheckboxListTile, 'Chọn ảnh 5'),
    );
    expect(fifth.onChanged, isNull);
    await tester.tap(find.byTooltip('Đưa ảnh xuống').first);
    await tester.pumpAndSettle();
    expect(find.text('1. Ảnh 2'), findsOneWidget);
    await tester.tap(find.text('Xác nhận thứ tự ảnh'));
    await tester.pumpAndSettle();
    expect(selected!.photos.map((photo) => photo.id), ['p1', 'p2', 'p0', 'p3']);
    expect(batch.photos, hasLength(8));
  });

  test(
    'Meshy multipart uses selected order and app request identity',
    () async {
      final dio = Dio();
      final api = ScanApi('http://test.invalid', dio: dio);
      addTearDown(api.close);
      final ordered = batch.withPhotos([batch.photos[3], batch.photos[0]]);
      final request = ScanRequest(
        requestId: newRequestId(),
        baseUrl: api.baseUrl,
        name: 'AI mock test',
        batch: ordered,
        useMeshy: true,
      );
      var posts = 0;
      dio.httpClientAdapter = Adapter((options, body) async {
        posts++;
        expect(options.uri.path, '/scans/meshy');
        expect(options.headers['Idempotency-Key'], request.requestId);
        final multipart = latin1.decode(body);
        final first = multipart.indexOf('photo_unit_3.jpg');
        expect(first, greaterThanOrEqualTo(0));
        expect(multipart.indexOf('photo_unit_0.jpg'), greaterThan(first));
        expect(multipart, isNot(contains('photo_unit_1.jpg')));
        return jsonResponse({
          ...scanJson(),
          'source': meshySource,
          'imageCount': 2,
          'progress': 45,
        }, 202);
      });
      expect((await api.submit(request, onProgress: (_, _) {})).progress, 45);
      final oversized = ScanRequest(
        requestId: newRequestId(),
        baseUrl: api.baseUrl,
        name: request.name,
        batch: batch,
        useMeshy: true,
      );
      await expectLater(
        api.submit(oversized, onProgress: (_, _) {}),
        throwsA(isA<ScanApiException>()),
      );
      expect(posts, 1);
    },
  );

  test(
    'Meshy session restores and auto-saves the completed verified GLB',
    () async {
      final store = ScanTransferStore(documents: root);
      final api = FakeApi();
      final transfer = ScanTransferController(
        store: store,
        apiFactory: (_) => api,
      );
      transfer.setForeground(false);
      addTearDown(transfer.dispose);
      await transfer.initialize();
      await transfer.configure('http://test.invalid');
      await transfer.start(
        batch.withPhotos([batch.photos[4]]),
        'AI mock',
        useMeshy: true,
      );
      final restored = await store.load();
      expect(restored?.source, meshySource);
      expect(restored?.batch.photos.single.id, 'p4');
      expect(transfer.phase, TransferPhase.watching);
      api.accepted = ServerScan.fromJson({
        ...scanJson(
          status: 'completed',
          model: fixtureMetadata(api.bytes).toJson(),
        ),
        'source': meshySource,
        'imageCount': 1,
        'progress': 100,
      });
      await transfer.retry();
      expect(transfer.phase, TransferPhase.completed);
      expect(api.posts, 1);
      await transfer.reloadHistory();
      final entry = transfer.historyEntries.single;
      expect(entry.source, meshySource);
      expect(
        await File(await transfer.verifiedHistoryModel(entry)).readAsBytes(),
        api.bytes,
      );
    },
  );

  test('Successful configuration clears a pre-upload connection error but retains a failed scan', () async {
    final api = FakeApi();
    final transfer = ScanTransferController(
      store: ScanTransferStore(documents: root),
      apiFactory: (_) => api,
    );
    transfer.setForeground(false);
    addTearDown(transfer.dispose);
    await transfer.initialize();
    await transfer.configure('http://test.invalid');
    api.failCheck = true;
    await transfer.start(batch, 'Test');
    expect(transfer.request, isNull);
    expect(transfer.phase, TransferPhase.paused);
    expect(transfer.message, 'offline');
    api.failCheck = false;
    await transfer.configure('http://test.invalid');
    expect(transfer.phase, TransferPhase.idle);
    expect(transfer.message, isNull);
    expect(api.posts, 0);

    await transfer.start(batch, 'Test');
    api.accepted = ServerScan.fromJson(
      scanJson(status: 'failed', error: 'Thiếu góc chụp'),
    );
    await transfer.retry();
    final requestId = transfer.request!.requestId;
    await transfer.configure('http://test.invalid');
    expect(transfer.request!.requestId, requestId);
    expect(transfer.phase, TransferPhase.failed);
    expect(transfer.message, 'Thiếu góc chụp');
  });

  test(
    'Backend address rejects routes, credentials and unsupported schemes',
    () {
      expect(
        backendAddress(' http://example.test:8000/ '),
        'http://example.test:8000',
      );
      for (final value in [
        'example.test',
        'ftp://example.test',
        'http://example.test/docs',
        'http://u:p@example.test',
        'http://example.test?x=1',
      ]) {
        expect(() => backendAddress(value), throwsFormatException);
      }
      expect(validScanId(newRequestId()), isTrue);
    },
  );

  test('Dio sends repeated files fields, fresh multipart streams and a stable idempotency key', () async {
    final dio = Dio();
    final bodies = <FormData>[];
    final key = newRequestId();
    dio.httpClientAdapter = Adapter((options, payload) async {
      expect(options.method, 'POST');
      expect(options.headers['Idempotency-Key'], key);
      final form = options.data as FormData;
      bodies.add(form);
      expect(form.files.map((f) => f.key).toList(), List.filled(8, 'files'));
      expect(
        utf8.decode(payload, allowMalformed: true),
        contains('name="files"'),
      );
      return jsonResponse(scanJson(status: 'queued'), 202);
    });
    final api = ScanApi('http://test.invalid', dio: dio);
    final request = ScanRequest(
      requestId: key,
      baseUrl: api.baseUrl,
      name: 'Test',
      batch: batch,
    );
    await api.submit(request, onProgress: (_, _) {});
    await api.submit(request, onProgress: (_, _) {});
    expect(identical(bodies.first, bodies.last), isFalse);
    api.close();
  });

  test(
    'Health rejects an old backend and unknown request lookup is recoverable',
    () async {
      final dio = Dio();
      dio.httpClientAdapter = Adapter(
        (options, _) async => options.path.contains('by-request')
            ? jsonResponse({
                'detail': {'message': 'not found'},
              }, 404)
            : jsonResponse({'status': 'ok', 'workerOnline': true}),
      );
      final api = ScanApi('http://test.invalid', dio: dio);
      await expectLater(api.check(), throwsA(isA<ScanApiException>()));
      expect(await api.findRequest(newRequestId()), isNull);
      api.close();
    },
  );

  test(
    'Dio surfaces validation errors and rejects a mismatched scan ID',
    () async {
      final dio = Dio();
      dio.httpClientAdapter = Adapter(
        (options, _) async => options.method == 'POST'
            ? jsonResponse({
                'detail': {'message': 'Ảnh hỏng'},
              }, 422)
            : jsonResponse({...scanJson(), 'scanId': newRequestId()}),
      );
      final api = ScanApi('http://test.invalid', dio: dio);
      await expectLater(
        api.submit(
          ScanRequest(
            requestId: newRequestId(),
            baseUrl: api.baseUrl,
            name: 'Test',
            batch: batch,
          ),
          onProgress: (_, _) {},
        ),
        throwsA(
          isA<ScanApiException>().having(
            (e) => e.message,
            'message',
            'Ảnh hỏng',
          ),
        ),
      );
      await expectLater(api.status(scanId), throwsA(isA<ScanApiException>()));
      api.close();
    },
  );

  test(
    'Transfer store restores a pending snapshot and settings after reopening',
    () async {
      final store = ScanTransferStore(documents: root);
      final pending = ScanRequest(
        requestId: newRequestId(),
        baseUrl: 'http://test.invalid',
        name: 'Test',
        batch: batch,
      );
      await store.saveAddress(pending.baseUrl);
      await store.save(pending);
      final restored = await ScanTransferStore(documents: root).load();
      expect(restored!.requestId, pending.requestId);
      expect(
        File(restored.batch.photos.first.path).uri,
        File(batch.photos.first.path).uri,
      );
      expect(await store.loadAddress(), pending.baseUrl);
      await store.save(null);
      expect(await store.load(), isNull);
    },
  );

  test('Lost POST response is recovered by lookup with no second upload, including app restart', () async {
    final api = FakeApi()..losePostResponse = true;
    final store = ScanTransferStore(documents: root);
    final first = ScanTransferController(store: store, apiFactory: (_) => api);
    await first.initialize();
    await first.configure('http://test.invalid');
    await first.start(batch, 'Test');
    expect(first.phase, TransferPhase.paused);
    final key = first.request!.requestId;
    first.dispose();
    final restored = ScanTransferController(
      store: store,
      apiFactory: (_) => api,
    );
    restored.setForeground(false);
    await restored.initialize();
    await restored.retry();
    expect(restored.request!.requestId, key);
    expect(restored.request!.scan!.id, scanId);
    expect(api.posts, 1);
    restored.dispose();
  });

  test(
    'Polling network failures preserve scan ID; retry never POSTs another job',
    () async {
      final api = FakeApi();
      final transfer = ScanTransferController(
        store: ScanTransferStore(documents: root),
        apiFactory: (_) => api,
      );
      transfer.setForeground(false);
      await transfer.initialize();
      await transfer.configure('http://test.invalid');
      await transfer.start(batch, 'Test');
      api.failStatus = true;
      await transfer.retry();
      expect(transfer.phase, TransferPhase.paused);
      expect(transfer.request!.scan!.id, scanId);
      api.failStatus = false;
      await transfer.retry();
      expect(transfer.phase, TransferPhase.watching);
      expect(api.posts, 1);
      transfer.dispose();
    },
  );

  test(
    'Server failure is displayed and does not produce a sample model',
    () async {
      final api = FakeApi();
      final transfer = ScanTransferController(
        store: ScanTransferStore(documents: root),
        apiFactory: (_) => api,
      );
      transfer.setForeground(false);
      await transfer.initialize();
      await transfer.configure('http://test.invalid');
      await transfer.start(batch, 'Test');
      api.accepted = ServerScan.fromJson(
        scanJson(status: 'failed', error: 'Thiếu góc chụp'),
      );
      await transfer.retry();
      expect(transfer.phase, TransferPhase.failed);
      expect(transfer.message, 'Thiếu góc chụp');
      expect(transfer.request!.modelFile, isNull);
      transfer.dispose();
    },
  );

  test('Truncated downloads are discarded, then a verified retry restores from disk', () async {
    final api = FakeApi();
    final store = ScanTransferStore(documents: root);
    final transfer = ScanTransferController(
      store: store,
      apiFactory: (_) => api,
    );
    transfer.setForeground(false);
    await transfer.initialize();
    await transfer.configure('http://test.invalid');
    await transfer.start(batch, 'Test');
    api.accepted = ServerScan.fromJson(
      scanJson(status: 'completed', model: fixtureMetadata(api.bytes).toJson()),
    );
    await transfer.retry();
    api.corruptDownload = true;
    await transfer.download();
    expect(transfer.phase, TransferPhase.paused);
    expect(transfer.request!.modelFile, isNull);
    expect(
      await File('${(await store.directory()).path}/model_$scanId.glb.part')
          .exists(),
      isFalse,
    );
    api.corruptDownload = false;
    await transfer.download();
    expect(transfer.phase, TransferPhase.completed);
    transfer.dispose();
    final restored = ScanTransferController(
      store: store,
      apiFactory: (_) => FakeApi(),
    );
    await restored.initialize();
    expect(restored.phase, TransferPhase.completed);
    restored.dispose();
  });

  test(
    'GLB verification rejects wrong hash, external textures and invalid header',
    () async {
      for (final kind in ['hash', 'external', 'header']) {
        final bytes = modelFixture(externalImage: kind == 'external');
        if (kind == 'header') bytes[0] = 0;
        final metadata = fixtureMetadata(bytes);
        if (kind == 'hash') bytes[bytes.length - 1] = 1;
        final file = await File('${root.path}/$kind.glb').writeAsBytes(bytes);
        await expectLater(
          checkDownloadedModel(file.path, metadata),
          throwsA(anything),
        );
      }
    },
  );

  testWidgets(
    'Transfer screen stays scrollable on a small display with large text',
    (tester) async {
      tester.view.physicalSize = const Size(320, 480);
      tester.view.devicePixelRatio = 1;
      tester.platformDispatcher.textScaleFactorTestValue = 2;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      final transfer = ScanTransferController(
        store: ScanTransferStore(documents: root),
      );
      transfer.initialized = transfer.storageReady = true;
      await tester.pumpWidget(
        MaterialApp(
          home: ScanTransferScreen(transfer: transfer, batch: batch),
        ),
      );
      await tester.pumpAndSettle();
      await tester.scrollUntilVisible(
        find.text('Cấu hình kết nối máy chủ'),
        200,
        scrollable: find.byType(Scrollable).first,
      );
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox.shrink());
      transfer.dispose();
    },
  );
}
