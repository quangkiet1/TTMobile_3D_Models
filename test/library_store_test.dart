import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:object_3d_scanner/library/library_store.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  late Directory directory;
  late LibraryStore store;
  setUp(() async {
    directory = await Directory.systemTemp.createTemp('glb_library_test_');
    store = LibraryStore(documents: directory);
  });
  tearDown(() async => directory.delete(recursive: true));

  test('GLB sample is valid and imported model survives source removal and restart', () async {
    final source = await File('assets/models/Box.glb')
        .copy('${directory.path}/source.glb');
    final model = await store.importFile(source.path, 'Tripo cup.glb');
    await source.delete();
    final loaded = await LibraryStore(documents: directory).load();
    expect(loaded.single.name, 'Tripo cup');
    await store.verify(loaded.single);
    await store.rename(model, 'Cốc của tôi');
    expect((await store.load()).single.name, 'Cốc của tôi');
    await store.remove(model);
    expect(await store.load(), isEmpty);
  });

  test(
    'reject invalid, wrong extension and oversize without leaving entries',
    () async {
      final invalid = await File('${directory.path}/broken.glb')
          .writeAsString('invalid');
      await expectLater(
        store.importFile(invalid.path, 'broken.glb'),
        throwsA(isA<FormatException>()),
      );
      await expectLater(
        store.importFile(invalid.path, 'broken.txt'),
        throwsA(isA<FormatException>()),
      );
      final oversized = await File('${directory.path}/large.glb')
          .open(mode: FileMode.write);
      await oversized.truncate(maxModelBytes + 1);
      await oversized.close();
      await expectLater(
        store.importFile('${directory.path}/large.glb', 'large.glb'),
        throwsA(isA<FormatException>()),
      );
      expect(await store.load(), isEmpty);
    },
  );

  test(
    'detect a changed or missing model and protect packaged sample',
    () async {
      final model = await store.importFile('assets/models/Box.glb', 'box.glb');
      await File(model.path).writeAsString('damaged');
      await expectLater(store.verify(model), throwsA(isA<FormatException>()));
      await File(model.path).delete();
      await expectLater(
        store.verify(model),
        throwsA(isA<FileSystemException>()),
      );
      final sample = await store.sample();
      await store.verify(sample);
      await expectLater(store.remove(sample), throwsA(isA<FormatException>()));
      await expectLater(
        store.rename(sample, 'Changed'),
        throwsA(isA<FormatException>()),
      );
    },
  );

  test(
    'retry interrupted deletion removes files and preserves other entries',
    () async {
      final removed = await store.importFile(
        'assets/models/Box.glb',
        'remove.glb',
      );
      final kept = await store.importFile('assets/models/Box.glb', 'keep.glb');
      final folder = File(removed.path).parent;
      final tombstone = await folder.rename('${folder.path}.deleted');
      expect((await store.load()).single.id, kept.id);
      await store.remove(removed);
      await store.remove(removed);
      expect(await tombstone.exists(), isFalse);
      await store.verify(kept);
      expect((await store.load()).single.id, kept.id);
    },
  );
}
