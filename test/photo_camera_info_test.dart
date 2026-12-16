import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:object_3d_scanner/models/photo_batch.dart';
import 'package:object_3d_scanner/services/photo_camera_info.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  Future<ScanPhoto> photo(File file, {String? hash}) async => ScanPhoto(
    id: 'metadata',
    path: file.path,
    originalName: 'fixture.jpg',
    source: PhotoSource.gallery,
    sha256: hash ?? sha256.convert(await file.readAsBytes()).toString(),
    width: 16,
    height: 16,
    bytes: await file.length(),
    addedAt: DateTime.utc(2026, 12, 16),
  );

  test('Reads calibrated camera hints, strips NULs, excludes GPS/date and preserves source bytes', () async {
    final file = File('test/fixtures/camera_hint.jpg');
    final original = await file.readAsBytes();
    final info = await PhotoCameraInfo.inspect(await photo(file));
    expect(info.camera, 'TECNO CM5');
    expect(info.focalMm, closeTo(5.56, 1e-8));
    expect(info.equivalentMm, 23);
    expect(
      info.toJson().keys,
      unorderedEquals(['make', 'model', 'focalMm', 'equivalentMm']),
    );
    expect(info.toJson().toString(), isNot(contains('2026:12:16')));
    expect(await file.readAsBytes(), original);
  });
  test(
    'Missing EXIF is optional and does not fabricate camera metadata',
    () async {
      final info = await PhotoCameraInfo.inspect(
        await photo(File('test/fixtures/no_camera_hint.jpg')),
      );
      expect(info.available, isFalse);
      expect(info.focalMm, isNull);
    },
  );
  test(
    'A changed photo is rejected before its camera metadata can be used',
    () async {
      await expectLater(
        PhotoCameraInfo.inspect(
          await photo(File('test/fixtures/camera_hint.jpg'), hash: 'a' * 64),
        ),
        throwsFormatException,
      );
    },
  );
}
