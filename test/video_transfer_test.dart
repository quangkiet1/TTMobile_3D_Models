import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';
import 'package:object_3d_scanner/models/photo_batch.dart';
import 'package:object_3d_scanner/models/scan_history.dart';
import 'package:object_3d_scanner/models/scan_job.dart';
import 'package:object_3d_scanner/models/video_input.dart';
import 'package:object_3d_scanner/screens/video_capture_screen.dart';
import 'package:object_3d_scanner/services/api/scan_api.dart';
import 'package:object_3d_scanner/services/scan_transfer_controller.dart';
import 'package:object_3d_scanner/services/storage/scan_transfer_store.dart';

import 'scan_transfer_test.dart' as fixture;

class VideoApi extends fixture.FakeApi {
  @override
  Future<void> checkVideo({CancelToken? cancelToken}) async {}
  @override
  Future<ServerScan> submit(
    ScanRequest request, {
    required ProgressCallback onProgress,
    CancelToken? cancelToken,
  }) async {
    posts++;
    accepted = ServerScan.fromJson({
      ...fixture.scanJson(status: 'queued'),
      'source': 'video',
      'imageCount': 0,
    });
    if (losePostResponse) throw const ScanApiException('lost', retryable: true);
    return accepted!;
  }
}

class EmptyVideoDraftStore extends ScanTransferStore {
  EmptyVideoDraftStore(Directory root) : super(documents: root);
  @override
  Future<VideoInput?> loadVideoDraft() async => null;
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late Directory root;
  setUp(() async {
    root = await Directory.systemTemp.createTemp('object3d_video_test_');
  });
  tearDown(() async {
    final resolved = await root.resolveSymbolicLinks();
    final parent = await Directory.systemTemp.resolveSymbolicLinks();
    if (Directory(resolved).parent.path != parent ||
        !root.uri.pathSegments
            .where((s) => s.isNotEmpty)
            .last
            .startsWith('object3d_video_test_')) {
      throw StateError(
        'Refusing cleanup outside allocated video test directory',
      );
    }
    await root.delete(recursive: true);
  });

  test('Video request survives original removal, lost POST response and changing selected-frame count', () async {
    final store = ScanTransferStore(documents: root);
    final api = VideoApi()..losePostResponse = true;
    final transfer = ScanTransferController(
      store: store,
      apiFactory: (_) => api,
      pollInterval: const Duration(days: 1),
    );
    addTearDown(transfer.dispose);
    await transfer.initialize();
    await transfer.configure('http://test.invalid');
    final original = await File('${root.path}/original.mp4')
        .writeAsBytes([1, 2, 3, 4]);
    await transfer.startVideo(original.path, 'Video thật cần kiểm tra');
    expect(api.posts, 1);
    expect(transfer.request!.video, isNotNull);
    final snapshot = transfer.request!.video!;
    expect(snapshot.path, isNot(original.path));
    expect(snapshot.sha256, sha256.convert([1, 2, 3, 4]).toString());
    await original.delete();
    await transfer.retry();
    expect(api.posts, 1);
    expect(transfer.request!.scan!.imageCount, 0);
    api.accepted = ServerScan.fromJson({
      ...fixture.scanJson(),
      'source': 'video',
      'imageCount': 24,
    });
    await transfer.retry();
    expect(transfer.request!.scan!.imageCount, 24);
    final history = transfer.historyEntries.single;
    expect(history.source, 'video');
    expect(history.imageCount, 24);
    expect(
      ScanHistoryEntry.fromJson(Map<String, dynamic>.from(history.toJson()))
          .source,
      'video',
    );
    final restored = await ScanTransferStore(documents: root).load();
    expect(restored!.video!.path, snapshot.path);
    expect(await File(restored.video!.path).readAsBytes(), [1, 2, 3, 4]);
    expect(restored.batch.photos, isEmpty);
    expect(restored.scan!.source, 'video');
  });

  test('Video multipart uses its own endpoint and detects altered source before sending', () async {
    final store = ScanTransferStore(documents: root);
    final raw = await File('${root.path}/original.mp4').writeAsBytes([5, 6, 7]);
    final video = await store.importVideo(raw.path);
    var posts = 0;
    final dio = Dio()
      ..httpClientAdapter = fixture.Adapter((options, bytes) async {
        posts++;
        expect(options.path, '/scans/video');
        final text = String.fromCharCodes(bytes);
        expect(text, contains('name="file"'));
        expect(text, isNot(contains('name="files"')));
        return fixture.jsonResponse({
          ...fixture.scanJson(status: 'queued'),
          'source': 'video',
          'imageCount': 0,
        }, 202);
      });
    final api = ScanApi('http://test.invalid', dio: dio);
    addTearDown(api.close);
    final request = ScanRequest(
      requestId: newRequestId(),
      baseUrl: api.baseUrl,
      name: 'Video',
      batch: PhotoBatch.empty(),
      video: video,
    );
    expect((await api.submit(request, onProgress: (_, _) {})).source, 'video');
    await File(video.path).writeAsBytes([7, 6, 5]);
    await expectLater(
      api.submit(request, onProgress: (_, _) {}),
      throwsA(isA<ScanApiException>()),
    );
    expect(posts, 1);
  });

  test(
    'A legacy ten-photo draft can load but cannot start a new manual upload',
    () async {
      final api = VideoApi();
      final transfer = ScanTransferController(
        store: ScanTransferStore(documents: root),
        apiFactory: (_) => api,
      );
      addTearDown(transfer.dispose);
      await transfer.initialize();
      await transfer.configure('http://test.invalid');
      final photos = List.generate(
        10,
        (i) => ScanPhoto(
          id: '$i',
          path: '${root.path}/photo_$i.jpg',
          originalName: '$i.jpg',
          source: PhotoSource.gallery,
          sha256: 'a' * 64,
          width: 640,
          height: 480,
          bytes: 100,
          addedAt: DateTime.now(),
        ),
      );
      await transfer.start(
        PhotoBatch(id: 'old', createdAt: DateTime.now(), photos: photos),
        'Old',
      );
      expect(api.posts, 0);
      expect(transfer.message, contains('8–9'));
      expect(transfer.request, isNull);
    },
  );

  test(
    'Selected video draft survives restart and detects modified local copy',
    () async {
      final original = await File('${root.path}/draft.mp4')
          .writeAsBytes([9, 8, 7]);
      final store = ScanTransferStore(documents: root);
      final saved = await store.saveVideoDraft(original.path);
      await original.delete();
      final loaded = await ScanTransferStore(documents: root).loadVideoDraft();
      expect(loaded!.path, saved.path);
      expect(loaded.sha256, saved.sha256);
      await File(saved.path).writeAsBytes([1, 2, 3]);
      await expectLater(store.loadVideoDraft(), throwsFormatException);
    },
  );

  testWidgets(
    'One-video screen handles cancelled recording and large text without overflow',
    (tester) async {
      tester.view.physicalSize = const Size(320, 480);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      final transfer = ScanTransferController(
        store: EmptyVideoDraftStore(root),
      );
      addTearDown(transfer.dispose);
      await tester.runAsync(transfer.initialize);
      var calls = 0;
      await tester.pumpWidget(
        MaterialApp(
          builder: (context, child) => MediaQuery(
            data: MediaQuery.of(context)
                .copyWith(textScaler: TextScaler.linear(2)),
            child: child!,
          ),
          home: VideoCaptureScreen(
            transfer: transfer,
            pickVideo: (source) async {
              expect(source, ImageSource.camera);
              calls++;
              return null;
            },
          ),
        ),
      );
      final record = find.text('Quay một video');
      await tester.scrollUntilVisible(record, 250);
      await tester.tap(record);
      await tester.pumpAndSettle();
      expect(calls, 1);
      expect(transfer.request, isNull);
      expect(tester.takeException(), isNull);
    },
  );
}
