import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter_test/flutter_test.dart';
import 'package:object_3d_scanner/models/photo_batch.dart';
import 'package:object_3d_scanner/services/gallery_service.dart';
import 'package:object_3d_scanner/services/photo_session_controller.dart';
import 'package:object_3d_scanner/services/storage/photo_draft_store.dart';

class TestGallery extends GalleryService {
  TestGallery(this.files, {this.lost = const []});
  List<PhotoCandidate> files;
  final List<PhotoCandidate> lost;
  @override
  Future<List<PhotoCandidate>> pick({required int limit}) async => files;
  @override
  Future<List<PhotoCandidate>> recover() async => lost;
}

Future<File> makePhoto(
  Directory root,
  String name,
  ui.Color color, {
  int size = 640,
}) async {
  final recorder = ui.PictureRecorder();
  ui.Canvas(recorder).drawRect(
    ui.Rect.fromLTWH(0, 0, size.toDouble(), size.toDouble()),
    ui.Paint()..color = color,
  );
  final picture = recorder.endRecording();
  final image = await picture.toImage(size, size);
  final data = await image.toByteData(format: ui.ImageByteFormat.png);
  image.dispose();
  picture.dispose();
  return File('${root.path}/$name').writeAsBytes(data!.buffer.asUint8List());
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late Directory temporary;
  late PhotoDraftStore store;
  late File first;
  late File second;
  PhotoCandidate candidate(File file, PhotoSource source) => PhotoCandidate(
    path: file.path,
    name: file.uri.pathSegments.last,
    source: source,
  );

  setUp(() async {
    temporary = await Directory.systemTemp.createTemp('object3d_photo_test_');
    store = PhotoDraftStore(rootDirectory: Directory('${temporary.path}/app'));
    first = await makePhoto(temporary, 'first.png', const ui.Color(0xFF336699));
    second = await makePhoto(
      temporary,
      'second.png',
      const ui.Color(0xFFAA5522),
    );
  });
  tearDown(() async {
    final resolved = await temporary.resolveSymbolicLinks();
    final parent = await Directory.systemTemp.resolveSymbolicLinks();
    if (Directory(resolved).parent.path != parent ||
        !resolved
            .split(Platform.pathSeparator)
            .last
            .startsWith('object3d_photo_test_')) {
      throw StateError('Refusing cleanup outside the generated test directory');
    }
    await temporary.delete(recursive: true);
  });

  test('Ninth manual photo persists, tenth is rejected, old larger drafts remain readable', () async {
    var batch = await store.load();
    for (var i = 0; i < 9; i++) {
      final file = await makePhoto(
        temporary,
        'limit_$i.png',
        ui.Color(0xff000000 + i * 0x142113),
      );
      batch = await store.add(batch, candidate(file, PhotoSource.camera));
    }
    expect(batch.photos.length, 9);
    expect(batch.meetsMinimumCount, isTrue);
    await expectLater(
      store.add(batch, candidate(first, PhotoSource.gallery)),
      throwsA(isA<PhotoInputException>()),
    );
    expect((await store.load()).photos.length, 9);
    expect(await first.exists(), isTrue);
    final old = batch.toJson();
    old['photos'] = [
      ...batch.photos.map((p) => p.toJson()),
      {...batch.photos.first.toJson(), 'id': 'legacy10'},
    ];
    final restored = PhotoBatch.fromJson(
      Map<String, dynamic>.from(old),
      File(batch.photos.first.path).parent.path,
    );
    expect(restored.photos.length, 10);
    expect(restored.meetsMinimumCount, isFalse);
  });

  test('Gallery and camera share durable data; deleting a copy preserves originals', () async {
    var batch = await store.load();
    batch = await store.add(batch, candidate(first, PhotoSource.gallery));
    batch = await store.add(batch, candidate(second, PhotoSource.camera));
    expect(batch.photos.map((p) => p.source), [
      PhotoSource.gallery,
      PhotoSource.camera,
    ]);
    expect(batch.photos.first.width, 640);
    expect(batch.photos.first.path, isNot(first.path));
    final restored = await PhotoDraftStore(
      rootDirectory: Directory('${temporary.path}/app'),
    ).load();
    expect(
      restored.photos.map((p) => p.sha256),
      batch.photos.map((p) => p.sha256),
    );
    final removed = batch.photos.first;
    batch = await store.remove(batch, removed.id);
    expect(batch.photos.length, 1);
    expect(await File(removed.path).exists(), false);
    expect(await first.exists(), true);
    expect(await second.exists(), true);
  });

  test('Empty, corrupt, unsupported, small and duplicate input never increases count', () async {
    var batch = await store.load();
    batch = await store.add(batch, candidate(first, PhotoSource.gallery));
    final copies = await first.copy('${temporary.path}/same_content.png');
    await expectLater(
      store.add(batch, candidate(copies, PhotoSource.gallery)),
      throwsA(isA<PhotoInputException>()),
    );
    final empty = await File('${temporary.path}/empty.jpg').writeAsBytes([]);
    final corrupt = await File('${temporary.path}/broken.jpg')
        .writeAsBytes([0xff, 0xd8, 0xff, 1, 2]);
    final unsupported = await File('${temporary.path}/image.heic')
        .writeAsBytes([1, 2, 3]);
    final small = await makePhoto(
      temporary,
      'small.png',
      const ui.Color(0xFFFFFFFF),
      size: 32,
    );
    for (final file in [empty, corrupt, unsupported, small]) {
      await expectLater(
        store.add(batch, candidate(file, PhotoSource.gallery)),
        throwsA(isA<PhotoInputException>()),
      );
    }
    expect((await store.load()).photos.length, 1);
  });

  test('Retake keeps old photo on failure and replaces it only after new photo is saved', () async {
    var batch = await store.add(
      await store.load(),
      candidate(first, PhotoSource.camera),
    );
    final old = batch.photos.single;
    final invalid = await File('${temporary.path}/bad.jpg').writeAsBytes([]);
    await expectLater(
      store.add(
        batch,
        candidate(invalid, PhotoSource.camera),
        replaceId: old.id,
      ),
      throwsA(isA<PhotoInputException>()),
    );
    expect(await File(old.path).exists(), true);
    expect((await store.load()).photos.single.id, old.id);
    batch = await store.add(
      batch,
      candidate(second, PhotoSource.camera),
      replaceId: old.id,
    );
    expect(batch.photos.length, 1);
    expect(batch.photos.single.id, isNot(old.id));
    expect(await File(old.path).exists(), false);
    expect(await first.exists(), true);
  });

  test(
    'Manifest backup recovers and missing private copies are excluded',
    () async {
      var batch = await store.add(
        await store.load(),
        candidate(first, PhotoSource.gallery),
      );
      batch = await store.add(batch, candidate(second, PhotoSource.gallery));
      await File('${temporary.path}/app/draft.json')
          .writeAsString('broken JSON');
      final restored = await store.load();
      expect(restored.photos.length, 1);
      expect(store.restoreNotice, contains('dự phòng'));
      await File(restored.photos.single.path).delete();
      expect((await store.load()).photos, isEmpty);
      expect(store.restoreNotice, contains('không còn'));
    },
  );

  test('Lost picker results and normal capture use the same session; invalid items are reported', () async {
    final invalid = await File('${temporary.path}/invalid.jpg')
        .writeAsBytes([]);
    final gallery = TestGallery(
      [candidate(invalid, PhotoSource.gallery)],
      lost: [candidate(first, PhotoSource.gallery)],
    );
    final session = PhotoSessionController(store: store, gallery: gallery);
    addTearDown(session.dispose);
    await session.initialize();
    expect(session.batch.photos.length, 1);
    expect(session.startupMessage, contains('Khôi phục'));
    final picked = await session.pickGallery();
    expect(picked.added, 0);
    expect(picked.rejected.length, 1);
    await session.addCapture(candidate(second, PhotoSource.camera));
    expect(session.batch.photos.map((p) => p.source), [
      PhotoSource.gallery,
      PhotoSource.camera,
    ]);
    expect(session.busy, false);
    await session.clear();
    expect(session.batch.photos, isEmpty);
    expect((await store.load()).photos, isEmpty);
    expect(await first.exists(), true);
  });

  test('Stored relative paths cannot escape the private photo folder', () {
    expect(
      () => ScanPhoto.fromJson({'fileName': '../original.png'}, temporary.path),
      throwsFormatException,
    );
  });
}
