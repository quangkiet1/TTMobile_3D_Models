import 'dart:async';

import 'package:camera/camera.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:object_3d_scanner/services/camera_session.dart';

class FakeCameraController extends CameraController {
  FakeCameraController({
    this.initializeGate,
    this.captureGate,
    this.initializeFailure,
    this.captureFailure,
  }) : super(
         const CameraDescription(
           name: 'test',
           lensDirection: CameraLensDirection.back,
           sensorOrientation: 90,
         ),
         ResolutionPreset.high,
         enableAudio: false,
       );

  final Completer<void>? initializeGate;
  final Completer<void>? captureGate;
  final CameraException? initializeFailure;
  final CameraException? captureFailure;
  final initializeStarted = Completer<void>();
  final captureStarted = Completer<void>();
  int initializeCalls = 0;
  int disposeCalls = 0;
  int captureCalls = 0;

  @override
  Future<void> initialize() async {
    initializeCalls++;
    initializeStarted.complete();
    if (initializeGate != null) await initializeGate!.future;
    if (initializeFailure != null) throw initializeFailure!;
    value = value.copyWith(
      isInitialized: true,
      previewSize: const Size(640, 480),
    );
  }

  @override
  Future<void> setFlashMode(FlashMode mode) async {
    value = value.copyWith(flashMode: mode);
  }

  @override
  Future<XFile> takePicture() async {
    captureCalls++;
    captureStarted.complete();
    if (captureGate != null) await captureGate!.future;
    if (captureFailure != null) throw captureFailure!;
    return XFile('camera-test.jpg');
  }

  @override
  Future<void> dispose() async {
    disposeCalls++;
    if (disposeCalls == 1) await super.dispose();
  }
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  test('Inactive during initialization releases the pending controller and resume creates a new one', () async {
    final gate = Completer<void>();
    final first = FakeCameraController(initializeGate: gate);
    final second = FakeCameraController();
    var factories = 0;
    final session = CameraSession(
      factory: () async => factories++ == 0 ? first : second,
    );
    final opening = session.setActive(true);
    await first.initializeStarted.future;
    final pausing = session.setActive(false);
    gate.complete();
    await opening;
    await pausing;
    expect(first.disposeCalls, 1);
    expect(session.controller, isNull);
    expect(session.canCapture, false);
    await session.setActive(true);
    expect(session.controller, same(second));
    expect(session.canCapture, true);
    await session.shutdown();
    session.dispose();
    expect(second.disposeCalls, 1);
  });

  test('Leaving before enumeration completes does not initialize or request camera access later', () async {
    final enumeration = Completer<CameraController>();
    final native = FakeCameraController();
    final session = CameraSession(factory: () => enumeration.future);
    final opening = session.setActive(true);
    await Future<void>.delayed(Duration.zero);
    final closed = session.shutdown();
    enumeration.complete(native);
    await opening;
    await closed;
    expect(native.initializeCalls, 0);
    expect(native.disposeCalls, 1);
    session.dispose();
  });

  test('Capture, pause and disposal are serialized; rapid double capture is rejected', () async {
    final gate = Completer<void>();
    final native = FakeCameraController(captureGate: gate);
    final session = CameraSession(factory: () async => native);
    await session.setActive(true);
    final firstCapture = session.takePicture();
    await native.captureStarted.future;
    await expectLater(session.takePicture(), throwsA(isA<CameraException>()));
    final pausing = session.setActive(false);
    expect(native.disposeCalls, 0);
    gate.complete();
    expect((await firstCapture).path, 'camera-test.jpg');
    await pausing;
    expect(native.captureCalls, 1);
    expect(native.disposeCalls, 1);
    expect(session.controller, isNull);
    session.dispose();
    await session.shutdown();
  });

  test(
    'Permission denial is visible, cleaned up and recoverable on retry',
    () async {
      final denied = FakeCameraController(
        initializeFailure: CameraException('CameraAccessDenied', 'denied'),
      );
      final allowed = FakeCameraController();
      var factories = 0;
      final session = CameraSession(
        factory: () async => factories++ == 0 ? denied : allowed,
      );
      await session.setActive(true);
      expect(session.error, contains('Quyền'));
      expect(session.canCapture, false);
      expect(denied.disposeCalls, 1);
      await session.setActive(false);
      await session.setActive(true);
      expect(
        factories,
        1,
        reason: 'Resume after a denial must not repeatedly request permission',
      );
      await session.retry();
      expect(session.error, isNull);
      expect(session.canCapture, true);
      session.dispose();
      await session.shutdown();
      expect(allowed.disposeCalls, 1);
    },
  );

  test('Disposing the notifier while initialization is pending cannot publish a late controller', () async {
    final gate = Completer<void>();
    final native = FakeCameraController(initializeGate: gate);
    final session = CameraSession(factory: () async => native);
    final opening = session.setActive(true);
    await native.initializeStarted.future;
    session.dispose();
    gate.complete();
    await opening;
    await session.shutdown();
    expect(native.disposeCalls, 1);
    expect(session.controller, isNull);
  });

  test(
    'Capture errors clear the in-flight flag and allow camera cleanup',
    () async {
      final native = FakeCameraController(
        captureFailure: CameraException('CaptureFailed', 'failed'),
      );
      final session = CameraSession(factory: () async => native);
      await session.setActive(true);
      await expectLater(session.takePicture(), throwsA(isA<CameraException>()));
      expect(session.capturing, false);
      expect(session.canCapture, true);
      await session.shutdown();
      session.dispose();
      expect(native.disposeCalls, 1);
    },
  );
}
