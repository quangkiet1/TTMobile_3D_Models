import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:object_3d_scanner/models/scan_history.dart';
import 'package:object_3d_scanner/services/model_exporter.dart';
import 'package:share_plus/share_plus.dart';

import 'scan_transfer_test.dart' as fixture;

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late Directory root;
  late File file;
  late ScanHistoryEntry entry;
  setUp(() async {
    root = await Directory.systemTemp.createTemp('object3d_export_');
    file = await File('${root.path}/model_${fixture.scanId}.glb')
        .writeAsBytes(fixture.modelFixture());
    entry = ScanHistoryEntry(
      requestId: fixture.scanId,
      scanId: fixture.scanId,
      name: 'Sceaux đối chứng',
      baseUrl: 'http://test.invalid',
      createdAt: DateTime.utc(2026, 12, 16),
      updatedAt: DateTime.utc(2026, 12, 16),
      imageCount: 9,
      status: HistoryStatus.completed,
      isTestData: true,
      model: fixture.fixtureMetadata(await file.readAsBytes()),
      modelFile: 'model_${fixture.scanId}.glb',
    );
  });
  tearDown(() async {
    if (!root.path
        .split(Platform.pathSeparator)
        .last
        .startsWith('object3d_export_')) {
      throw StateError('Unsafe fixture cleanup');
    }
    await root.delete(recursive: true);
  });
  test('Exports only the selected verified GLB with MIME, exact file name and test-data label', () async {
    ShareParams? sent;
    final original = await file.readAsBytes();
    final service = ModelExporter(
      share: (params) async {
        sent = params;
        return const ShareResult('', ShareResultStatus.dismissed);
      },
    );
    final result = await service.export(entry, file.path);
    expect(result.status, ShareResultStatus.dismissed);
    expect(sent!.files!.single.path, file.path);
    expect(sent!.files!.single.mimeType, 'model/gltf-binary');
    expect(sent!.fileNameOverrides, ['model_${fixture.scanId}.glb']);
    expect(sent!.title, contains('đối chứng'));
    expect(sent!.mailToFallbackEnabled, isFalse);
    expect(await file.readAsBytes(), original);
  });
  test('Corrupt GLB never reaches the share platform', () async {
    var called = false;
    final service = ModelExporter(
      share: (_) async {
        called = true;
        return const ShareResult('', ShareResultStatus.unavailable);
      },
    );
    final corrupt = await file.readAsBytes();
    corrupt[30] ^= 1;
    await file.writeAsBytes(corrupt);
    await expectLater(service.export(entry, file.path), throwsFormatException);
    expect(called, isFalse);
  });
  test('Failed scan cannot export any old or control model', () async {
    var called = false;
    final service = ModelExporter(
      share: (_) async {
        called = true;
        return const ShareResult('', ShareResultStatus.unavailable);
      },
    );
    final failed = ScanHistoryEntry.fromJson({
      ...entry.toJson(),
      'status': 'failed',
    });
    await expectLater(service.export(failed, file.path), throwsFormatException);
    expect(called, isFalse);
  });
  test(
    'Another scan file cannot be exported using this scan metadata',
    () async {
      final other = await File('${root.path}/other.glb')
          .writeAsBytes(await file.readAsBytes());
      final service = ModelExporter(
        share: (_) async => throw StateError('Platform must not be called'),
      );
      await expectLater(
        service.export(entry, other.path),
        throwsFormatException,
      );
    },
  );
}
