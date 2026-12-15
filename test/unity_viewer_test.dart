import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:object_3d_scanner/models/scan_history.dart';
import 'package:object_3d_scanner/models/scan_job.dart';
import 'package:object_3d_scanner/services/unity_viewer.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final messenger =
      TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
  final viewer = UnityViewer();
  final now = DateTime.utc(2026, 12, 14);
  const id = '12345678-1234-1234-1234-123456789012';
  ScanHistoryEntry entry({HistoryStatus status = HistoryStatus.completed}) =>
      ScanHistoryEntry(
        requestId: id,
        scanId: id,
        name: 'Sceaux - dữ liệu thử',
        baseUrl: 'http://127.0.0.1:8001',
        createdAt: now,
        updatedAt: now,
        imageCount: 9,
        status: status,
        isTestData: true,
        modelFile: 'model_$id.glb',
        model: ModelResult.fromJson({
          'bytes': 100,
          'sha256': 'a' * 64,
          'triangles': 1,
        }),
      );
  tearDown(() => messenger.setMockMethodCallHandler(UnityViewer.channel, null));
  test('Missing native runtime reports unavailable', () async {
    expect(await viewer.available(), isFalse);
  });
  test('Native availability comes from the installed APK', () async {
    messenger.setMockMethodCallHandler(
      UnityViewer.channel,
      (call) async => call.method == 'available',
    );
    expect(await viewer.available(), isTrue);
  });
  test('Handoff preserves exact scan, file hash and test-data label', () async {
    MethodCall? sent;
    messenger.setMockMethodCallHandler(UnityViewer.channel, (call) async {
      sent = call;
      return null;
    });
    await viewer.open(
      entry(),
      '/data/user/0/app/app_flutter/scan_transfer/model_$id.glb',
    );
    expect(sent!.method, 'open');
    expect(sent!.arguments, {
      'path': '/data/user/0/app/app_flutter/scan_transfer/model_$id.glb',
      'scanId': id,
      'sha256': 'a' * 64,
      'title': 'Sceaux - dữ liệu thử',
      'isTestData': true,
      'flipUpright': false,
    });
  });
  test('Failed scan never opens a cached or demonstration model', () async {
    var sent = false;
    messenger.setMockMethodCallHandler(UnityViewer.channel, (call) async {
      sent = true;
      return null;
    });
    await expectLater(
      viewer.open(entry(status: HistoryStatus.failed), '/old.glb'),
      throwsFormatException,
    );
    expect(sent, isFalse);
  });
  test('Native file-validation errors propagate to the caller', () async {
    messenger.setMockMethodCallHandler(
      UnityViewer.channel,
      (_) async => throw PlatformException(code: 'invalid_model'),
    );
    await expectLater(
      viewer.open(entry(), '/corrupt.glb'),
      throwsA(isA<PlatformException>()),
    );
  });
}
