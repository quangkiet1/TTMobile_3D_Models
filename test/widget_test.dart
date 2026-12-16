import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:object_3d_scanner/legacy_scan_app.dart';
import 'package:object_3d_scanner/models/photo_batch.dart';
import 'package:object_3d_scanner/services/gallery_service.dart';
import 'package:object_3d_scanner/services/photo_session_controller.dart';
import 'package:object_3d_scanner/services/scan_transfer_controller.dart';
import 'package:object_3d_scanner/services/storage/photo_draft_store.dart';

class EmptyStore extends PhotoDraftStore {
  @override
  Future<PhotoBatch> load() async => PhotoBatch.empty();
}

class CancelledGallery extends GalleryService {
  @override
  Future<List<PhotoCandidate>> recover() async => [];
  @override
  Future<List<PhotoCandidate>> pick({required int limit}) async => [];
}

class ReadyTransfer extends ScanTransferController {
  @override
  Future<void> initialize() async {
    initialized = storageReady = true;
    notifyListeners();
  }
}

void main() {
  testWidgets(
    'Cancelled gallery selection leaves an empty review with confirmation disabled',
    (tester) async {
      final session = PhotoSessionController(
        store: EmptyStore(),
        gallery: CancelledGallery(),
      );
      addTearDown(session.dispose);
      final transfer = ReadyTransfer();
      addTearDown(transfer.dispose);
      await tester.pumpWidget(
        Object3DScannerApp(session: session, transfer: transfer),
      );
      await tester.pumpAndSettle();
      expect(find.text('Quét bằng camera'), findsOneWidget);
      final galleryButton = find.widgetWithText(
        OutlinedButton,
        'Tạo 3D từ ảnh',
      );
      await tester.scrollUntilVisible(galleryButton, 200);
      await Scrollable.ensureVisible(
        tester.element(galleryButton),
        alignment: 0.5,
      );
      await tester.pumpAndSettle();
      await tester.tap(galleryButton);
      await tester.pumpAndSettle();
      expect(find.text('Kiểm tra ảnh (0)'), findsOneWidget);
      expect(find.textContaining('Chưa có ảnh.'), findsOneWidget);
      expect(
        tester
            .widget<FilledButton>(
              find.widgetWithText(FilledButton, 'Xác nhận bộ ảnh'),
            )
            .onPressed,
        isNull,
      );
      expect(session.batch.photos, isEmpty);
      expect(tester.takeException(), isNull);
    },
  );

  testWidgets(
    'Home and empty review scroll without overflow on a small screen with large text',
    (tester) async {
      tester.view.physicalSize = const Size(320, 480);
      tester.view.devicePixelRatio = 1;
      tester.platformDispatcher.textScaleFactorTestValue = 2;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      final session = PhotoSessionController(
        store: EmptyStore(),
        gallery: CancelledGallery(),
      );
      addTearDown(session.dispose);
      final transfer = ReadyTransfer();
      addTearDown(transfer.dispose);
      await tester.pumpWidget(
        Object3DScannerApp(session: session, transfer: transfer),
      );
      await tester.pumpAndSettle();
      final galleryButton = find.widgetWithText(
        OutlinedButton,
        'Tạo 3D từ ảnh',
      );
      await tester.scrollUntilVisible(galleryButton, 200);
      await Scrollable.ensureVisible(
        tester.element(galleryButton),
        alignment: 0.5,
      );
      await tester.pumpAndSettle();
      await tester.tap(galleryButton);
      await tester.pumpAndSettle();
      expect(find.text('Kiểm tra ảnh (0)'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );
}
