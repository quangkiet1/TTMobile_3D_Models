import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:object_3d_scanner/models/photo_batch.dart';
import 'package:object_3d_scanner/models/scan_job.dart';
import 'package:object_3d_scanner/screens/scan_transfer_screen.dart';
import 'package:object_3d_scanner/services/api/scan_api.dart';
import 'package:object_3d_scanner/services/scan_transfer_controller.dart';
import 'package:object_3d_scanner/services/storage/scan_transfer_store.dart';
import 'package:path_provider/path_provider.dart';

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();
  testWidgets(
    'Real phone uploads public photos, polls, downloads and restores a validated GLB',
    (tester) async {
      const lan = String.fromEnvironment('LAN_BACKEND_URL');
      const usb = String.fromEnvironment('USB_BACKEND_URL');
      expect(lan, isNotEmpty);
      expect(usb, isNotEmpty);
      final documents = await getApplicationDocumentsDirectory();
      final root = Directory('${documents.path}/stage6_checks');
      final report = <String, Object?>{
        'publicFixtureOnly': true,
        'startedAt': DateTime.now().toUtc().toIso8601String(),
      };
      String address = lan;
      var probe = ScanApi(lan);
      try {
        expect(await probe.check(), isTrue);
        report['lan'] = 'HTTP health succeeded from Dart on TECNO';
      } catch (error) {
        report['lan'] = 'Failed: $error';
        address = usb;
        probe.close();
        probe = ScanApi(usb);
        expect(await probe.check(), isTrue);
        report['usb'] = 'HTTP health succeeded through adb reverse';
      } finally {
        probe.close();
      }
      report['backend'] = address;
      final files = await Directory('${root.path}/photos')
          .list()
          .where((f) => f is File && f.path.endsWith('.jpg'))
          .cast<File>()
          .toList();
      files.sort((a, b) => a.path.compareTo(b.path));
      expect(files.length, 11);
      final photos = <ScanPhoto>[];
      for (var index = 0; index < files.length; index++) {
        final file = files[index];
        photos.add(
          ScanPhoto(
            id: 'device_$index',
            path: file.path,
            originalName: file.uri.pathSegments.last,
            source: PhotoSource.gallery,
            sha256: (await sha256.bind(file.openRead()).first).toString(),
            width: 2832,
            height: 2128,
            bytes: await file.length(),
            addedAt: DateTime.now(),
          ),
        );
      }
      final batch = PhotoBatch(
        id: 'stage6_device_public',
        createdAt: DateTime.now(),
        photos: photos,
      );
      final store = ScanTransferStore(documents: root);
      // Separate transfer namespace. Always invoke flutter test with --no-uninstall.
      const resumeKey = String.fromEnvironment('DEVICE_RESUME_REQUEST_ID');
      await store.save(
        resumeKey.isEmpty
            ? null
            : ScanRequest(
                requestId: resumeKey,
                baseUrl: address,
                name: 'Vật thể',
                batch: batch,
              ),
      );
      final transfer = ScanTransferController(
        store: store,
        pollInterval: const Duration(seconds: 2),
      );
      await transfer.initialize();
      if (resumeKey.isEmpty) await transfer.configure(address);
      final stages = <String>[];
      var maxUpload = 0.0;
      void observe() {
        maxUpload = (transfer.uploadProgress ?? 0) > maxUpload
            ? transfer.uploadProgress!
            : maxUpload;
        final state = '${transfer.phase.name}:${transfer.request?.scan?.stage}';
        if (stages.isEmpty || stages.last != state) {
          stages.add(state);
          // ignore: avoid_print
          print('DEVICE_TRANSFER $state ${transfer.message ?? ''}');
        }
      }

      transfer.addListener(observe);
      await tester.pumpWidget(
        MaterialApp(
          home: ScanTransferScreen(transfer: transfer, batch: batch),
        ),
      );
      await tester.pump();
      if (resumeKey.isEmpty) {
        await tester.tap(find.text('Tải ảnh và dựng mô hình'));
      } else {
        await tester.tap(find.text('Thử kết nối lại và kiểm tra phiên'));
        report['recoveredAcceptedRequest'] = true;
      }
      final deadline = DateTime.now().add(const Duration(minutes: 12));
      while ((transfer.busy ||
              (transfer.phase != TransferPhase.ready &&
                  transfer.phase != TransferPhase.failed &&
                  transfer.phase != TransferPhase.paused)) &&
          DateTime.now().isBefore(deadline)) {
        await tester.pump(const Duration(seconds: 1));
      }
      expect(transfer.phase, TransferPhase.ready, reason: transfer.message);
      if (resumeKey.isEmpty) expect(maxUpload, 1);
      expect(transfer.request!.scan!.status, ScanStatus.completed);
      final scroll = find.byType(Scrollable).first;
      await tester.scrollUntilVisible(
        find.text('Tải mô hình về điện thoại'),
        250,
        scrollable: scroll,
      );
      await tester.tap(find.text('Tải mô hình về điện thoại'));
      final downloadDeadline = DateTime.now().add(const Duration(minutes: 2));
      while (transfer.phase != TransferPhase.completed &&
          transfer.phase != TransferPhase.paused &&
          DateTime.now().isBefore(downloadDeadline)) {
        await tester.pump(const Duration(seconds: 1));
      }
      expect(transfer.phase, TransferPhase.completed, reason: transfer.message);
      report.addAll({
        'requestId': transfer.request!.requestId,
        'scanId': transfer.request!.scan!.id,
        'maxUploadProgress': maxUpload,
        'model': transfer.request!.scan!.model!.toJson(),
        'states': stages,
      });
      await tester.pumpWidget(const SizedBox.shrink());
      transfer.dispose();
      final restored = ScanTransferController(store: store);
      await restored.initialize();
      expect(restored.phase, TransferPhase.completed);
      expect(restored.request!.scan!.id, report['scanId']);
      report['restoredAndRevalidated'] = true;
      report['finishedAt'] = DateTime.now().toUtc().toIso8601String();
      await File('${root.path}/proof.json')
          .writeAsString(jsonEncode(report), flush: true);
      await tester.pumpWidget(
        MaterialApp(home: ScanTransferScreen(transfer: restored)),
      );
      await tester.pump();
      // ignore: avoid_print
      print('DEVICE_TRANSFER_VERIFIED ${jsonEncode(report)}');
      await tester.pumpWidget(const SizedBox.shrink());
      restored.dispose();
    },
    timeout: const Timeout(Duration(minutes: 15)),
  );
}
