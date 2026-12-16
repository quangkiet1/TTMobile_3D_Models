// Explicit local-data test. It is not included in the public unit-test suite.
import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:object_3d_scanner/models/photo_batch.dart';
import 'package:object_3d_scanner/services/photo_camera_info.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  test('New EXIF reader handles all eight unchanged actual TECNO photographs', () async {
    final manifest = jsonDecode(
      await File('docs/verification/stage2-learned-20261215.json')
          .readAsString(),
    ) as Map<String, dynamic>;
    final hashes = manifest['sourceHashes'] as Map<String, dynamic>;
    final result = <Map<String, Object?>>[];
    for (final name in hashes.keys.toList()..sort()) {
      final file = File(
        'local_data/backend/scans/c52724ec-d05b-4e09-b551-2a304167cc66/images/$name',
      );
      final before = sha256.convert(await file.readAsBytes()).toString();
      expect(before, hashes[name]);
      final info = await PhotoCameraInfo.inspect(
        ScanPhoto(
          id: name,
          path: file.path,
          originalName: name,
          source: PhotoSource.camera,
          sha256: before,
          width: 3048,
          height: 4064,
          bytes: await file.length(),
          addedAt: DateTime.utc(2026, 12, 16),
        ),
      );
      expect(info.camera, 'TECNO CM5');
      expect(info.focalMm, closeTo(5.56, 1e-8));
      expect(info.equivalentMm, 23);
      final after = sha256.convert(await file.readAsBytes()).toString();
      expect(after, before);
      result.add({
        'file': name,
        'sha256': after,
        'unchanged': true,
        'cameraInfo': info.toJson(),
      });
    }
    expect(result.length, 8);
    await File(
      'local_data/test_runs/pubdev_packages_20261216/actual-photo-exif.json',
    ).writeAsString(
      const JsonEncoder.withIndent('  ').convert({
        'count': 8,
        'allOriginalHashesUnchanged': true,
        'photos': result,
      }),
      flush: true,
    );
  });
}
