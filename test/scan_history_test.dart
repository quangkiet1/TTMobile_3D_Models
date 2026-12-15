import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:object_3d_scanner/models/photo_batch.dart';
import 'package:object_3d_scanner/models/scan_history.dart';
import 'package:object_3d_scanner/models/scan_job.dart';
import 'package:object_3d_scanner/screens/model_viewer_screen.dart';
import 'package:object_3d_scanner/screens/scan_history_screen.dart';
import 'package:object_3d_scanner/services/local_model_server.dart';
import 'package:object_3d_scanner/services/scan_transfer_controller.dart';
import 'package:object_3d_scanner/services/storage/scan_history_store.dart';
import 'package:object_3d_scanner/services/storage/scan_transfer_store.dart';

import 'scan_transfer_test.dart' as fixture;

class RealHttp extends HttpOverrides {}

class MissingModelTransfer extends ScanTransferController {
  MissingModelTransfer(ScanTransferStore store) : super(store: store);
  @override
  Future<String> verifiedHistoryModel(ScanHistoryEntry entry) async =>
      throw const FormatException('Missing model fixture');
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late Directory root;
  late ScanTransferStore store;
  late PhotoBatch batch;
  setUp(() async {
    root = await Directory.systemTemp.createTemp('object3d_history_');
    store = ScanTransferStore(documents: root);
    final photos = await Directory('${root.path}/photos').create();
    batch = PhotoBatch(
      id: 'unit_history',
      createdAt: DateTime.now(),
      photos: [
        for (var i = 0; i < 8; i++)
          ScanPhoto(
            id: 'p$i',
            path: '${photos.path}/photo_history_$i.jpg',
            originalName: '$i.jpg',
            source: PhotoSource.gallery,
            sha256: 'a' * 64,
            width: 640,
            height: 480,
            bytes: 3,
            addedAt: DateTime.now(),
          ),
      ],
    );
  });
  tearDown(() async {
    if (!root.uri.pathSegments
        .where((s) => s.isNotEmpty)
        .last
        .startsWith('object3d_history_')) {
      throw StateError('Unsafe fixture directory');
    }
    await root.delete(recursive: true);
  });

  ScanHistoryEntry entry({
    String? id,
    HistoryStatus status = HistoryStatus.failed,
  }) => ScanHistoryEntry(
    requestId: id ?? newRequestId(),
    scanId: fixture.scanId,
    name: 'Vật thể kiểm tra',
    baseUrl: 'http://test.invalid',
    createdAt: DateTime.utc(2026, 12, 11),
    updatedAt: DateTime.now().toUtc(),
    imageCount: 8,
    status: status,
    error: status == HistoryStatus.failed ? 'Không ghép được ảnh' : null,
    model: status == HistoryStatus.completed
        ? fixture.fixtureMetadata(fixture.modelFixture())
        : null,
  );

  test('History updates one request without duplicates and recovers the previous valid snapshot', () async {
    final history = ScanHistoryStore(rootProvider: store.directory);
    final first = entry();
    await history.save(first);
    await history.save(first.withOrientation(true));
    expect((await history.load()).entries.single.flipUpright, isTrue);
    final directory = await store.directory();
    await File('${directory.path}/history/entry_${first.requestId}.json')
        .writeAsString('truncated');
    final recovered = await history.load();
    expect(recovered.entries.single.requestId, first.requestId);
    expect(recovered.entries.single.flipUpright, isFalse);
    expect(recovered.unreadable, 0);
  });

  test('Bad history records are reported without deleting data or allowing model traversal', () async {
    final history = ScanHistoryStore(rootProvider: store.directory);
    final folder = await Directory('${(await store.directory()).path}/history')
        .create();
    final bad = File('${folder.path}/entry_${newRequestId()}.json');
    await bad.writeAsString('{}');
    final snapshot = await history.load();
    expect(snapshot.unreadable, 1);
    expect(await bad.exists(), isTrue);
    expect(
      () => ScanHistoryEntry.fromJson({
        ...entry().toJson(),
        'modelFile': '../other.glb',
      }),
      throwsFormatException,
    );
  });

  test('Successful and failed sessions persist separately after closing current; cached model is retained', () async {
    final api = fixture.FakeApi();
    final transfer = ScanTransferController(
      store: store,
      apiFactory: (_) => api,
    );
    transfer.setForeground(false);
    await transfer.initialize();
    await transfer.configure('http://test.invalid');
    await transfer.start(batch, 'Thành công');
    api.accepted = ServerScan.fromJson(
      fixture.scanJson(
        status: 'completed',
        model: fixture.fixtureMetadata(api.bytes).toJson(),
      ),
    );
    await transfer.retry();
    await transfer.download();
    final first = transfer.historyEntries.single;
    await transfer.saveViewOrientation(first, true);
    final modelPath = await transfer.verifiedHistoryModel(first);
    await transfer.clearCurrent();
    expect(await File(modelPath).exists(), isTrue);
    api.accepted = null;
    await transfer.start(batch, 'Thất bại');
    api.accepted = ServerScan.fromJson(
      fixture.scanJson(status: 'failed', error: 'Thiếu chi tiết'),
    );
    await transfer.retry();
    await transfer.clearCurrent();
    expect(transfer.historyEntries.length, 2);
    expect(transfer.historyEntries.map((e) => e.status).toSet(), {
      HistoryStatus.completed,
      HistoryStatus.failed,
    });
    transfer.dispose();
    final restored = ScanTransferController(
      store: store,
      apiFactory: (_) => fixture.FakeApi(),
    );
    await restored.initialize();
    expect(restored.request, isNull);
    expect(restored.historyEntries.length, 2);
    final success = restored.historyEntries.firstWhere(
      (e) => e.status == HistoryStatus.completed,
    );
    expect(success.flipUpright, isTrue);
    expect(await restored.verifiedHistoryModel(success), modelPath);
    restored.dispose();
  });

  test('Legacy current session migrates once with estimated date and test-data label', () async {
    final request = ScanRequest(
      requestId: newRequestId(),
      baseUrl: 'http://test.invalid',
      name: 'Dữ liệu cũ',
      batch: PhotoBatch(
        id: 'stage6_device_public',
        createdAt: DateTime.utc(2026, 12, 10),
        photos: batch.photos,
      ),
    );
    await store.save(request);
    final file = File('${(await store.directory()).path}/current.json');
    final json = jsonDecode(await file.readAsString()) as Map<String, dynamic>;
    (json['request'] as Map).remove('createdAt');
    (json['request'] as Map).remove('dateEstimated');
    await file.writeAsString(jsonEncode(json));
    final api = fixture.FakeApi();
    final transfer = ScanTransferController(
      store: store,
      apiFactory: (_) => api,
    );
    transfer.setForeground(false);
    await transfer.initialize();
    expect(transfer.historyEntries.single.dateEstimated, isTrue);
    expect(transfer.historyEntries.single.isTestData, isTrue);
    expect(transfer.historyEntries.single.createdAt, request.batch.createdAt);
    await transfer.initialize();
    expect(transfer.historyEntries.length, 1);
    transfer.dispose();
  });

  test('Archived download leaves current untouched and a corrupt retry preserves the valid cache', () async {
    final api = fixture.FakeApi();
    api.accepted = ServerScan.fromJson(
      fixture.scanJson(
        status: 'completed',
        model: fixture.fixtureMetadata(api.bytes).toJson(),
      ),
    );
    final transfer = ScanTransferController(
      store: store,
      apiFactory: (_) => api,
    );
    await transfer.initialize();
    final completed = entry(status: HistoryStatus.completed);
    await transfer.historyStore.save(completed);
    await transfer.downloadArchived(
      completed,
      onProgress: (_, _) {},
      cancelToken: CancelToken(),
    );
    expect(transfer.request, isNull);
    final downloaded = transfer.historyEntries.single;
    final path = await transfer.verifiedHistoryModel(downloaded);
    api.corruptDownload = true;
    await expectLater(
      transfer.downloadArchived(
        downloaded,
        onProgress: (_, _) {},
        cancelToken: CancelToken(),
      ),
      throwsA(anything),
    );
    expect(await transfer.verifiedHistoryModel(downloaded), path);
    expect(await File('$path.history.part').exists(), isFalse);
    transfer.dispose();
  });

  test('Local renderer serves only its page, bundled script and exact model, then releases its port', () async {
    await HttpOverrides.runWithHttpOverrides(() async {
      final file = await File('${root.path}/model.glb')
          .writeAsBytes(fixture.modelFixture());
      final local = await LocalModelServer.start(
        file.path,
        flipUpright: true,
        scriptLoader: () async =>
            Uint8List.fromList(utf8.encode('// test renderer')),
      );
      final client = HttpClient();
      final page = await (await client.getUrl(local.address)).close();
      final html = await utf8.decoder.bind(page).join();
      expect(html, contains('orientation="180deg 0deg 0deg"'));
      expect(html, contains('camera-controls'));
      final response = await (await client.getUrl(
        local.address.resolve('/model.glb'),
      )).close();
      final bytes = await response.fold<List<int>>(
        [],
        (data, chunk) => data..addAll(chunk),
      );
      expect(bytes, await file.readAsBytes());
      expect(response.headers.contentType!.mimeType, 'model/gltf-binary');
      final unknown = await (await client.getUrl(
        local.address.resolve('/current.json'),
      )).close();
      expect(unknown.statusCode, 404);
      await unknown.drain<void>();
      await local.close();
      await local.close();
      client.close(force: true);
      final fresh = HttpClient()
        ..connectionTimeout = const Duration(seconds: 2);
      await expectLater(
        fresh.getUrl(local.address).then((r) => r.close()),
        throwsA(isA<SocketException>()),
      );
      fresh.close(force: true);
    }, RealHttp());
  });

  testWidgets(
    'History shows success and failure clearly on small screens with large text',
    (tester) async {
      tester.view.physicalSize = const Size(320, 480);
      tester.view.devicePixelRatio = 1;
      tester.platformDispatcher.textScaleFactorTestValue = 2;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      final transfer = ScanTransferController(store: store);
      transfer.historyEntries = [
        entry(status: HistoryStatus.completed),
        entry(),
      ];
      await tester.pumpWidget(
        MaterialApp(home: ScanHistoryScreen(transfer: transfer)),
      );
      await tester.pumpAndSettle();
      expect(find.textContaining('Dựng thành công'), findsOneWidget);
      await tester.scrollUntilVisible(find.textContaining('Thất bại'), 150);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox.shrink());
      transfer.dispose();
    },
  );

  testWidgets(
    'Viewer reports a missing model without attempting to create a WebView',
    (tester) async {
      final transfer = MissingModelTransfer(store);
      final missing = ScanHistoryEntry.fromJson({
        ...entry(status: HistoryStatus.completed).toJson(),
        'modelFile': 'model_${fixture.scanId}.glb',
      });
      await tester.pumpWidget(
        MaterialApp(
          home: ModelViewerScreen(entry: missing, transfer: transfer),
        ),
      );
      await tester.runAsync(() async {
        await Future<void>.delayed(const Duration(milliseconds: 150));
      });
      await tester.pumpAndSettle();
      expect(find.textContaining('Không mở được GLB'), findsOneWidget);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox.shrink());
      transfer.dispose();
    },
  );
}
