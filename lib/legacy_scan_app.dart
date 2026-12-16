import 'dart:async';

import 'package:material_ui/material_ui.dart';

import 'screens/home_screen.dart';
import 'services/photo_session_controller.dart';
import 'services/scan_transfer_controller.dart';

class Object3DScannerApp extends StatefulWidget {
  const Object3DScannerApp({super.key, this.session, this.transfer});
  final PhotoSessionController? session;
  final ScanTransferController? transfer;

  @override
  State<Object3DScannerApp> createState() => _Object3DScannerAppState();
}

class _Object3DScannerAppState extends State<Object3DScannerApp>
    with WidgetsBindingObserver {
  late final PhotoSessionController _session;
  late final ScanTransferController _transfer;

  @override
  void initState() {
    super.initState();
    _session = widget.session ?? PhotoSessionController();
    _transfer = widget.transfer ?? ScanTransferController();
    WidgetsBinding.instance.addObserver(this);
    unawaited(_session.initialize());
    unawaited(
      _transfer.initialize().then((_) {
        if (mounted) _transfer.startConnectionMonitoring();
      }),
    );
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    _transfer.setForeground(state == AppLifecycleState.resumed);
  }

  @override
  void dispose() {
    if (widget.session == null) _session.dispose();
    WidgetsBinding.instance.removeObserver(this);
    if (widget.transfer == null) _transfer.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'Quét vật thể 3D',
    debugShowCheckedModeBanner: false,
    locale: const Locale('vi'),
    supportedLocales: const [Locale('vi'), Locale('en')],
    localizationsDelegates: GlobalMaterialLocalizations.delegates,
    theme: ThemeData(
      colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF176B59)),
      useMaterial3: true,
    ),
    home: HomeScreen(session: _session, transfer: _transfer),
  );
}
