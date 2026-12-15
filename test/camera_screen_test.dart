import 'package:camera/camera.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:object_3d_scanner/screens/camera_capture_screen.dart';
import 'package:object_3d_scanner/services/camera_session.dart';
import 'package:object_3d_scanner/services/photo_session_controller.dart';

import 'widget_test.dart' show EmptyStore, CancelledGallery;

void main() {
  testWidgets(
    'Denied camera shows recovery instructions and review stays available on small screens',
    (tester) async {
      final previousLifecycle = tester.binding.lifecycleState;
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      addTearDown(() {
        if (previousLifecycle != null) {
          tester.binding.handleAppLifecycleStateChanged(previousLifecycle);
        }
      });
      tester.view.physicalSize = const Size(320, 480);
      tester.view.devicePixelRatio = 1;
      tester.platformDispatcher.textScaleFactorTestValue = 2;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      final photos = PhotoSessionController(
        store: EmptyStore(),
        gallery: CancelledGallery(),
      );
      await photos.initialize();
      addTearDown(photos.dispose);
      final camera = CameraSession(
        factory: () async =>
            throw CameraException('CameraAccessDenied', 'denied'),
      );
      await tester.pumpWidget(
        MaterialApp(
          locale: const Locale('vi'),
          supportedLocales: const [Locale('vi')],
          localizationsDelegates: GlobalMaterialLocalizations.delegates,
          home: CameraCaptureScreen(session: photos, cameraSession: camera),
        ),
      );
      await tester.pumpAndSettle();
      expect(camera.error, contains('Chưa có quyền dùng camera'));
      await tester.scrollUntilVisible(
        find.textContaining('Chưa có quyền dùng camera'),
        180,
        scrollable: find.byType(Scrollable).first,
      );
      expect(find.textContaining('Chưa có quyền dùng camera'), findsOneWidget);
      await tester.scrollUntilVisible(
        find.text('Chụp ảnh'),
        180,
        scrollable: find.byType(Scrollable).first,
      );
      expect(
        tester
            .widget<FilledButton>(find.widgetWithText(FilledButton, 'Chụp ảnh'))
            .onPressed,
        isNull,
      );
      await tester.scrollUntilVisible(
        find.text('Kiểm tra 0 ảnh'),
        180,
        scrollable: find.byType(Scrollable).first,
      );
      expect(find.text('Kiểm tra 0 ảnh'), findsOneWidget);
      expect(tester.takeException(), isNull);
      await tester.pumpWidget(const SizedBox.shrink());
      await camera.shutdown();
    },
  );
}
