import 'dart:convert';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:object_3d_scanner/services/local_model_server.dart';

import 'scan_transfer_test.dart' as fixture;

class RealHttp extends HttpOverrides {}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  test('Actual model_viewer_plus renderer is bundled and served with the exact local GLB', () async {
    await HttpOverrides.runWithHttpOverrides(() async {
      final root = await Directory.systemTemp.createTemp(
        'object3d_bundled_viewer_',
      );
      final file = await File('${root.path}/model.glb')
          .writeAsBytes(fixture.modelFixture());
      final script = await rootBundle.load(
        'packages/model_viewer_plus/assets/model-viewer.min.js',
      );
      expect(script.lengthInBytes, greaterThan(100000));
      final local = await LocalModelServer.start(file.path);
      final client = HttpClient();
      try {
        final js = await (await client.getUrl(
          local.address.resolve('/model-viewer.min.js'),
        )).close();
        final received = await js.fold<List<int>>(
          [],
          (bytes, chunk) => bytes..addAll(chunk),
        );
        expect(
          received,
          script.buffer.asUint8List(script.offsetInBytes, script.lengthInBytes),
        );
        final page = await (await client.getUrl(local.address)).close();
        final html = await utf8.decoder.bind(page).join();
        expect(html, contains('src="/model.glb"'));
        expect(html, contains('src="/model-viewer.min.js"'));
        final model = await (await client.getUrl(
          local.address.resolve('/model.glb'),
        )).close();
        expect(
          await model.fold<List<int>>(
            [],
            (bytes, chunk) => bytes..addAll(chunk),
          ),
          await file.readAsBytes(),
        );
      } finally {
        client.close(force: true);
        await local.close();
        if (!root.path
            .split(Platform.pathSeparator)
            .last
            .startsWith('object3d_bundled_viewer_')) {
          throw StateError('Unsafe fixture cleanup');
        }
        await root.delete(recursive: true);
      }
    }, RealHttp());
  });
}
