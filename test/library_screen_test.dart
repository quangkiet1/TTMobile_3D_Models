import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:object_3d_scanner/library/library_screen.dart';
import 'package:object_3d_scanner/library/library_store.dart';

Future<void> waitForLibrary(WidgetTester tester) async {
  for (var i = 0; i < 100; i++) {
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 20)),
    );
    await tester.pump(const Duration(milliseconds: 50));
    if (find.byType(LinearProgressIndicator).evaluate().isEmpty) return;
  }
  fail('Library did not finish loading');
}

void main() {
  late Directory directory;
  late LibraryStore store;
  setUp(() async {
    directory = await Directory.systemTemp.createTemp('library_ui_test_');
    store = LibraryStore(documents: directory);
  });
  tearDown(() async => directory.delete(recursive: true));

  testWidgets('empty imported list explains sample and displays useful size', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(360, 640);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
    await tester.pumpWidget(MaterialApp(home: LibraryScreen(store: store)));
    await waitForLibrary(tester);
    expect(find.textContaining('Bạn chưa nhập mô hình nào'), findsOneWidget);
    expect(find.text('Khối hộp · Cesium'), findsOneWidget);
    expect(find.textContaining('1.6 KiB'), findsOneWidget);
    expect(find.byType(PopupMenuButton<String>), findsNothing);
    expect(tester.takeException(), isNull);
  });

  testWidgets('rename validates in dialog, delete cancellation preserves GLB', (
    tester,
  ) async {
    final model = await tester.runAsync(
      () => store.importFile('assets/models/Box.glb', 'Imported.glb'),
    );
    await tester.pumpWidget(MaterialApp(home: LibraryScreen(store: store)));
    await waitForLibrary(tester);
    await tester.tap(find.byTooltip('Tùy chọn Imported'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Đổi tên'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byType(TextFormField), '   ');
    await tester.tap(find.text('Lưu tên'));
    await tester.pumpAndSettle();
    expect(find.text('Hãy nhập tên mô hình.'), findsOneWidget);
    expect(find.byType(AlertDialog), findsOneWidget);
    await tester.enterText(find.byType(TextFormField), 'Mô hình demo');
    await tester.tap(find.text('Lưu tên'));
    await waitForLibrary(tester);
    await tester.pumpAndSettle();
    expect(find.text('Mô hình demo'), findsOneWidget);
    await tester.tap(find.byTooltip('Tùy chọn Mô hình demo'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Xóa mô hình'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Hủy'));
    await tester.pumpAndSettle();
    expect(await tester.runAsync(() => File(model!.path).exists()), isTrue);
    expect(find.text('Mô hình demo'), findsOneWidget);
    await tester.tap(find.byTooltip('Tùy chọn Mô hình demo'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Xóa mô hình'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Xóa'));
    await waitForLibrary(tester);
    await tester.pumpAndSettle();
    expect(
      await tester.runAsync(() => File(model!.path).parent.exists()),
      isFalse,
    );
    expect(find.textContaining('Bạn chưa nhập mô hình nào'), findsOneWidget);
    expect(find.text('Khối hộp · Cesium'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
