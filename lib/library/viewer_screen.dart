import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:flutter/gestures.dart';
import 'package:material_ui/material_ui.dart';
import 'package:webview_flutter/webview_flutter.dart';

import '../services/local_model_server.dart';
import 'library_store.dart';

class LibraryViewerScreen extends StatefulWidget {
  const LibraryViewerScreen({
    super.key,
    required this.model,
    required this.store,
  });
  final LibraryModel model;
  final LibraryStore store;
  @override
  State<LibraryViewerScreen> createState() => _LibraryViewerScreenState();
}

class _LibraryViewerScreenState extends State<LibraryViewerScreen> {
  LocalModelServer? _server;
  WebViewController? _web;
  Timer? _timeout;
  bool _ready = false;
  String? _error;
  int _generation = 0;
  @override
  void initState() {
    super.initState();
    unawaited(_open());
  }

  void _fail(String message) {
    _timeout?.cancel();
    if (mounted) {
      setState(() {
        _ready = false;
        _error = message;
      });
    }
  }

  Future<void> _open() async {
    final generation = ++_generation;
    bool active() => mounted && generation == _generation;
    _timeout?.cancel();
    setState(() {
      _ready = false;
      _error = null;
      _web = null;
    });
    final previous = _server;
    _server = null;
    await previous?.close();
    LocalModelServer? local;
    try {
      await widget.store.verify(widget.model);
      if (!active()) return;
      local = await LocalModelServer.start(widget.model.path);
      if (!active()) {
        await local.close();
        return;
      }
      _server = local;
      final address = local.address;
      final web = WebViewController();
      await web.setJavaScriptMode(JavaScriptMode.unrestricted);
      await web.setBackgroundColor(const Color(0xffedf3ef));
      await web.addJavaScriptChannel(
        'ViewerEvents',
        onMessageReceived: (event) {
          if (!active()) return;
          try {
            final data = jsonDecode(event.message) as Map;
            if (kDebugMode) debugPrint('LIBRARY_VIEWER ${event.message}');
            if (data['type'] == 'ready') {
              if (_error != null) return;
              _timeout?.cancel();
              setState(() => _ready = true);
            } else if (data['type'] == 'error') {
              _fail(
                'Không hiển thị được GLB. Hãy xuất lại tệp có lưới và texture nhúng.',
              );
            }
          } catch (_) {
            /* Ignore malformed renderer messages. */
          }
        },
      );
      await web.setNavigationDelegate(
        NavigationDelegate(
          onNavigationRequest: (request) {
            final uri = Uri.tryParse(request.url);
            return uri?.origin == address.origin
                ? NavigationDecision.navigate
                : NavigationDecision.prevent;
          },
          onWebResourceError: (error) {
            if (active() && error.isForMainFrame == true) {
              _fail('Không tải được trình xem cục bộ. Hãy thử lại.');
            }
          },
        ),
      );
      if (!active()) {
        await local.close();
        return;
      }
      _timeout = Timer(const Duration(seconds: 45), () {
        if (active() && !_ready) {
          _fail(
            'Mô hình tải quá lâu. Hãy thử lại hoặc cập nhật Android System WebView.',
          );
        }
      });
      await web.loadRequest(address);
      if (active()) setState(() => _web = web);
    } catch (_) {
      await local?.close();
      if (active()) {
        _fail(
          'Tệp mô hình không còn tồn tại hoặc đã hỏng. Hãy nhập lại tệp .glb.',
        );
      }
    }
  }

  Future<void> _command(String value) async {
    try {
      await _web?.runJavaScript(value);
    } catch (_) {
      _fail('Không điều khiển được mô hình. Hãy thử mở lại.');
    }
  }

  @override
  void dispose() {
    _generation++;
    _timeout?.cancel();
    final server = _server;
    if (server != null) unawaited(server.close());
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(
        widget.model.name,
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
      ),
    ),
    body: SafeArea(
      child: Column(
        children: [
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: Text(
              widget.model.sample
                  ? 'Mẫu của Cesium · CC BY 4.0'
                  : 'Mô hình đã nhập · ${modelSizeLabel(widget.model.bytes)}',
            ),
          ),
          Expanded(
            child: Stack(
              children: [
                if (_web != null && _error == null)
                  Positioned.fill(
                    child: WebViewWidget(
                      key: ValueKey(_generation),
                      controller: _web!,
                      gestureRecognizers: {
                        Factory<OneSequenceGestureRecognizer>(
                          EagerGestureRecognizer.new,
                        ),
                      },
                    ),
                  ),
                if (!_ready && _error == null)
                  const Center(child: CircularProgressIndicator()),
                if (_error != null)
                  Center(
                    child: SingleChildScrollView(
                      child: Padding(
                        padding: const EdgeInsets.all(24),
                        child: Column(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(_error!, textAlign: TextAlign.center),
                            TextButton(
                              onPressed: _open,
                              child: const Text('Thử mở lại'),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
              ],
            ),
          ),
          if (_error == null)
            Text(_ready ? 'Mô hình sẵn sàng' : 'Đang tải mô hình…'),
          Wrap(
            alignment: WrapAlignment.center,
            children: [
              IconButton(
                tooltip: 'Xoay trái',
                onPressed: _ready
                    ? () => _command('scanView.rotate(-0.392699);')
                    : null,
                icon: const Icon(Icons.rotate_left),
              ),
              IconButton(
                tooltip: 'Phóng to',
                onPressed: _ready
                    ? () => _command('scanView.zoom(0.8);')
                    : null,
                icon: const Icon(Icons.zoom_in),
              ),
              IconButton(
                tooltip: 'Thu nhỏ',
                onPressed: _ready
                    ? () => _command('scanView.zoom(1.25);')
                    : null,
                icon: const Icon(Icons.zoom_out),
              ),
              IconButton(
                tooltip: 'Đặt lại góc nhìn',
                onPressed: _ready ? () => _command('scanView.reset();') : null,
                icon: const Icon(Icons.restart_alt),
              ),
            ],
          ),
          const Padding(
            padding: EdgeInsets.fromLTRB(16, 0, 16, 8),
            child: Text(
              'Kéo để xoay · Chụm hoặc tách hai ngón để thu phóng',
              textAlign: TextAlign.center,
            ),
          ),
        ],
      ),
    ),
  );
}
