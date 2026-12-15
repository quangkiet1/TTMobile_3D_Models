import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:object_3d_scanner/models/scan_job.dart';
import 'package:object_3d_scanner/widgets/scan_failure_help.dart';

import 'scan_transfer_test.dart' as fixture;

void main() {
  test('Known reconstruction error codes survive cached scan serialization; old responses still load', () {
    final source = fixture.scanJson(status: 'failed', error: 'Thiếu góc chụp');
    final legacy = ServerScan.fromJson(source);
    expect(legacy.errorCode, isNull);
    source['error'] = {
      'code': 'INSUFFICIENT_OVERLAP',
      'message': 'Chưa ghép đủ vị trí camera',
    };
    final scan = ServerScan.fromJson(source);
    final restored = ServerScan.fromJson(scan.toJson());
    expect(restored.errorCode, 'INSUFFICIENT_OVERLAP');
    expect(restored.id, fixture.scanId);
    expect(restored.model, isNull);
  });

  testWidgets(
    'Failed scan offers readable capture guidance on a small screen with large text',
    (tester) async {
      tester.view.physicalSize = const Size(320, 480);
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.resetPhysicalSize);
      addTearDown(tester.view.resetDevicePixelRatio);
      await tester.pumpWidget(
        MaterialApp(
          builder: (context, child) => MediaQuery(
            data: MediaQuery.of(context)
                .copyWith(textScaler: TextScaler.linear(2)),
            child: child!,
          ),
          home: const Scaffold(
            body: SingleChildScrollView(
              child: ScanFailureHelp(errorCode: 'INSUFFICIENT_OVERLAP'),
            ),
          ),
        ),
      );
      expect(find.text('Chưa có mô hình 3D để mở'), findsOneWidget);
      final guide = find.text('Cách chụp bộ ảnh dễ dựng hơn');
      await tester.ensureVisible(guide);
      await tester.tap(guide);
      await tester.pumpAndSettle();
      expect(find.textContaining('Tối thiểu 8 ảnh'), findsOneWidget);
      expect(tester.takeException(), isNull);
    },
  );
}
