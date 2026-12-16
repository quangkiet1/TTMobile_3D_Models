// Explicit Android test entrypoint. The normal app does not import this file.
import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:flutter/widgets.dart';
import 'package:object_3d_scanner/models/photo_batch.dart';
import 'package:object_3d_scanner/models/scan_job.dart';
import 'package:object_3d_scanner/services/scan_transfer_controller.dart';
import 'package:object_3d_scanner/services/storage/scan_transfer_store.dart';
import 'package:path_provider/path_provider.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(
    const Directionality(
      textDirection: TextDirection.ltr,
      child: Center(child: Text('CMP177 · Meshy mock device test')),
    ),
  );
  unawaited(runProbe());
}

Future<void> runProbe() async {
  const port = int.fromEnvironment('MESHY_TEST_USB_PORT');
  const token = String.fromEnvironment('MESHY_TEST_RUN');
  if (port < 1024 ||
      port > 65535 ||
      !RegExp(r'^[a-f0-9]{12}$').hasMatch(token)) {
    throw StateError('Test requires an isolated USB port and test directory');
  }
  final documents = await getApplicationDocumentsDirectory();
  final root = Directory('${documents.path}/cmp177_meshy_mock_$token');
  final phases = <String>[];
  final progress = <int>{};
  final controller = ScanTransferController(
    store: ScanTransferStore(documents: root),
    pollInterval: const Duration(milliseconds: 350),
  );
  late Map<String, Object?> report;
  try {
    final fixture = jsonDecode(
      await File('${root.path}/fixture.json').readAsString(),
    ) as Map;
    final photos = <ScanPhoto>[];
    for (final name in [
      'photo_mock_03.jpg',
      'photo_mock_01.jpg',
      'photo_mock_04.jpg',
      'photo_mock_02.jpg',
    ]) {
      final file = File('${root.path}/photos/$name');
      photos.add(
        ScanPhoto(
          id: name,
          path: file.path,
          originalName: name,
          source: PhotoSource.gallery,
          sha256: (await sha256.bind(file.openRead()).first).toString(),
          width: 640,
          height: 480,
          bytes: await file.length(),
          addedAt: DateTime.now().toUtc(),
        ),
      );
    }
    await controller.initialize();
    if (!await controller.configure('http://127.0.0.1:$port')) {
      throw StateError('Mock queue worker is offline');
    }
    final terminal = Completer<void>();
    controller.addListener(() {
      final phase = controller.phase;
      if (phases.isEmpty || phases.last != phase.name) phases.add(phase.name);
      final value = controller.request?.scan?.progress;
      if (value != null) progress.add(value);
      if (controller.busy || terminal.isCompleted) return;
      if (phase == TransferPhase.completed ||
          phase == TransferPhase.failed ||
          phase == TransferPhase.paused) {
        terminal.complete();
      }
    });
    final batch = PhotoBatch.empty().withPhotos(photos);
    await controller.start(batch, 'PUBLIC SCEAUX / MESHY MOCK', useMeshy: true);
    await terminal.future.timeout(const Duration(seconds: 100));
    if (controller.phase != TransferPhase.completed) {
      throw StateError(controller.message ?? 'Device did not save the GLB');
    }
    await controller.reloadHistory();
    final entry = controller.historyEntries.single;
    final path = await controller.verifiedHistoryModel(entry);
    final digest = (await sha256.bind(File(path).openRead()).first).toString();
    if (entry.source != meshySource ||
        entry.imageCount != 4 ||
        !progress.contains(58) ||
        digest != fixture['sha256']) {
      throw StateError('Unexpected source, count, progress, or GLB hash');
    }
    report = {
      'passed': true,
      'mockProvider': true,
      'source': entry.source,
      'scanId': entry.scanId,
      'modelSha256': digest,
      'modelBytes': await File(path).length(),
      'phases': phases,
      'progressObserved': progress.toList(),
      'selectedOrder': photos.map((photo) => photo.fileName).toList(),
    };
  } catch (error) {
    report = {'passed': false, 'error': error.toString(), 'phases': phases};
  } finally {
    controller.dispose();
  }
  final result = File('${root.path}/result.json');
  final temporary = File('${result.path}.tmp');
  await temporary.writeAsString(jsonEncode(report), flush: true);
  await temporary.rename(result.path);
}
