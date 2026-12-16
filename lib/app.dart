import 'package:material_ui/material_ui.dart';

import 'library/library_screen.dart';

class Object3DScannerApp extends StatelessWidget {
  const Object3DScannerApp({super.key});
  @override
  Widget build(BuildContext context) => MaterialApp(
    title: 'Thư viện 3D',
    debugShowCheckedModeBanner: false,
    locale: const Locale('vi'),
    supportedLocales: const [Locale('vi'), Locale('en')],
    localizationsDelegates: GlobalMaterialLocalizations.delegates,
    theme: ThemeData(
      colorScheme: ColorScheme.fromSeed(seedColor: const Color(0xFF176B59)),
      useMaterial3: true,
    ),
    home: const LibraryScreen(),
  );
}
