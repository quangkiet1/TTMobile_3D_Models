import 'dart:async';
import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:object_3d_scanner/models/photo_batch.dart';
import 'package:object_3d_scanner/models/scan_job.dart';
import 'package:object_3d_scanner/services/backend_connection_monitor.dart';
import 'package:object_3d_scanner/services/scan_transfer_controller.dart';
import 'package:object_3d_scanner/services/storage/scan_transfer_store.dart';

import 'scan_transfer_test.dart' as fixture;

Future<void> flush() => Future<void>.delayed(Duration.zero);

class NetworkApi extends fixture.FakeApi {
  @override
  Future<bool> check({CancelToken? cancelToken}) async {
    if (failCheck) {
      throw const ScanApiException(
        'offline',
        retryable: true,
        connectionFailure: true,
      );
    }
    return true;
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test(
    'Foreground monitor automatically retries after a temporary outage',
    () async {
      var attempts = 0;
      final recovered = Completer<void>();
      final monitor = BackendConnectionMonitor(
        interval: const Duration(milliseconds: 20),
        probe: (_, _) async {
          attempts++;
          if (attempts == 1) {
            throw const ScanApiException('temporarily offline');
          }
          return true;
        },
      );
      addTearDown(monitor.dispose);
      monitor.addListener(() {
        if (!monitor.checking &&
            monitor.state == BackendConnectionState.ready &&
            !recovered.isCompleted) {
          recovered.complete();
        }
      });
      monitor.setAddress('http://test.invalid');
      await recovered.future.timeout(const Duration(seconds: 2));
      expect(attempts, greaterThanOrEqualTo(2));
      expect(monitor.state, BackendConnectionState.ready);
    },
  );

  test('Connection returns from offline to ready without user input', () async {
    var online = false;
    var probes = 0;
    final monitor = BackendConnectionMonitor(
      interval: const Duration(days: 1),
      probe: (_, _) async {
        probes++;
        if (!online) throw const ScanApiException('offline');
        return true;
      },
    );
    addTearDown(monitor.dispose);
    monitor.setAddress('http://test.invalid');
    await flush();
    expect(monitor.state, BackendConnectionState.offline);
    online = true;
    await monitor.checkNow();
    expect(monitor.state, BackendConnectionState.ready);
    expect(probes, 2);
  });

  test(
    'Late probe for an old address cannot override the new connection',
    () async {
      final old = Completer<bool>();
      final current = Completer<bool>();
      final monitor = BackendConnectionMonitor(
        interval: const Duration(days: 1),
        probe: (address, _) =>
            address.contains('old') ? old.future : current.future,
      );
      addTearDown(monitor.dispose);
      monitor.setAddress('http://old.invalid');
      monitor.setAddress('http://new.invalid');
      current.complete(true);
      await flush();
      old.completeError(const ScanApiException('old address offline'));
      await flush();
      expect(monitor.address, 'http://new.invalid');
      expect(monitor.state, BackendConnectionState.ready);
    },
  );

  test(
    'Backgrounding cancels monitoring and resume checks saved address',
    () async {
      var probes = 0;
      final pending = Completer<bool>();
      final monitor = BackendConnectionMonitor(
        interval: const Duration(days: 1),
        probe: (_, _) {
          probes++;
          return probes == 1 ? pending.future : Future.value(false);
        },
      );
      addTearDown(monitor.dispose);
      monitor.setAddress('http://test.invalid');
      monitor.setForeground(false);
      pending.complete(true);
      await flush();
      expect(monitor.reachable, isFalse);
      expect(probes, 1);
      monitor.setForeground(true);
      await flush();
      expect(probes, 2);
      expect(monitor.state, BackendConnectionState.workerOffline);
    },
  );

  late Directory root;
  setUp(() async {
    root = await Directory.systemTemp.createTemp('object3d_connection_test_');
  });
  tearDown(() async {
    final resolved = await root.resolveSymbolicLinks();
    final parent = await Directory.systemTemp.resolveSymbolicLinks();
    if (Directory(resolved).parent.path != parent ||
        !root.uri.pathSegments
            .where((s) => s.isNotEmpty)
            .last
            .startsWith('object3d_connection_test_')) {
      throw StateError(
        'Refusing cleanup outside allocated connection test directory',
      );
    }
    await root.delete(recursive: true);
  });

  PhotoBatch batch() => PhotoBatch(
    id: 'connection',
    createdAt: DateTime.now(),
    photos: List.generate(
      8,
      (i) => ScanPhoto(
        id: '$i',
        path: '${root.path}/photo_$i.jpg',
        originalName: '$i.jpg',
        source: PhotoSource.camera,
        sha256: 'a' * 64,
        width: 640,
        height: 480,
        bytes: 3,
        addedAt: DateTime.now(),
      ),
    ),
  );

  test('Reconnect clears only pre-upload network error and never uploads by itself', () async {
    final api = NetworkApi();
    final monitor = BackendConnectionMonitor(
      interval: const Duration(days: 1),
      probe: (_, _) async => true,
    );
    final transfer = ScanTransferController(
      store: ScanTransferStore(documents: root),
      apiFactory: (_) => api,
      connectionMonitor: monitor,
    );
    addTearDown(transfer.dispose);
    await transfer.initialize();
    await transfer.configure('http://test.invalid');
    api.failCheck = true;
    await transfer.start(batch(), 'Object');
    expect(transfer.phase, TransferPhase.paused);
    expect(transfer.request, isNull);
    api.failCheck = false;
    transfer.startConnectionMonitoring();
    await flush();
    expect(transfer.phase, TransferPhase.idle);
    expect(transfer.message, isNull);
    expect(api.posts, 0);
    expect(transfer.request, isNull);
  });

  test(
    'Successful connection never reruns a terminal reconstruction failure',
    () async {
      final api = NetworkApi();
      final monitor = BackendConnectionMonitor(
        interval: const Duration(days: 1),
        probe: (_, _) async => true,
      );
      final transfer = ScanTransferController(
        store: ScanTransferStore(documents: root),
        apiFactory: (_) => api,
        connectionMonitor: monitor,
        pollInterval: const Duration(days: 1),
      );
      addTearDown(transfer.dispose);
      await transfer.initialize();
      await transfer.configure('http://test.invalid');
      await transfer.start(batch(), 'Object');
      api.accepted = ServerScan.fromJson(
        fixture.scanJson(status: 'failed', error: 'Thiếu góc chụp'),
      );
      await transfer.retry();
      transfer.startConnectionMonitoring();
      await flush();
      expect(transfer.phase, TransferPhase.failed);
      expect(transfer.message, 'Thiếu góc chụp');
      expect(api.posts, 1);
    },
  );

  test(
    'First run has no hard-coded server and explicit saved settings persist',
    () async {
      final store = ScanTransferStore(documents: root);
      expect(await store.loadAddress(), isEmpty);
      await store.saveAddress('http://192.0.2.1:8000');
      expect(await store.loadAddress(), 'http://192.0.2.1:8000');
    },
  );
}
