import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:flutter/gestures.dart';
import 'package:material_ui/material_ui.dart';
import 'package:webview_flutter/webview_flutter.dart';

import '../models/scan_history.dart';
import '../models/scan_job.dart';
import '../services/local_model_server.dart';
import '../services/scan_transfer_controller.dart';

class LegacyModelViewerScreen extends StatefulWidget {
  const LegacyModelViewerScreen({
    super.key,
    required this.entry,
    required this.transfer,
  });
  final ScanHistoryEntry entry;
  final ScanTransferController transfer;
  @override
  State<LegacyModelViewerScreen> createState() =>
      _LegacyModelViewerScreenState();
}

class _LegacyModelViewerScreenState extends State<LegacyModelViewerScreen> {
  LocalModelServer? _server;
  WebViewController? _controller;
  Timer? _timeout;
  bool _ready = false;
  String? _error;
  int _generation = 0;
  late bool _upright = widget.entry.flipUpright;
  String? _viewNotice;

  @override
  void initState() {
    super.initState();
    unawaited(_open());
  }

  Future<void> _open() async {
    final generation = ++_generation;
    _timeout?.cancel();
    final previous = _server;
    _server = null;
    setState(() {
      _ready = false;
      _error = null;
      _controller = null;
    });
    if (previous != null) await previous.close();
    LocalModelServer? local;
    bool active() => mounted && generation == _generation;
    try {
      final path = await widget.transfer.verifiedHistoryModel(widget.entry);
      if (!active()) return;
      local = await LocalModelServer.start(path, flipUpright: _upright);
      if (!active()) {
        await local.close();
        return;
      }
      _server = local;
      final address = local.address;
      final controller = WebViewController();
      await controller.setJavaScriptMode(JavaScriptMode.unrestricted);
      await controller.setBackgroundColor(const Color(0xFFEDF3EF));
      await controller.addJavaScriptChannel(
        'ViewerEvents',
        onMessageReceived: (event) {
          if (!active()) return;
          try {
            final message = jsonDecode(event.message) as Map<String, dynamic>;
            if (kDebugMode) debugPrint('SCAN_VIEWER ${jsonEncode(message)}');
            if (message['type'] == 'ready') {
              _timeout?.cancel();
              setState(() {
                _ready = true;
                _error = null;
              });
            } else if (message['type'] == 'error') {
              _fail(
                'Không hiển thị được mô hình. Hãy thử mở lại hoặc cập nhật Android System WebView.',
              );
            }
          } catch (_) {
            /* Ignore unexpected renderer messages. */
          }
        },
      );
      await controller.setNavigationDelegate(
        NavigationDelegate(
          onNavigationRequest: (request) {
            final uri = Uri.tryParse(request.url);
            return uri?.scheme == address.scheme &&
                    uri?.host == address.host &&
                    uri?.port == address.port
                ? NavigationDecision.navigate
                : NavigationDecision.prevent;
          },
          onWebResourceError: (error) {
            if (active() && error.isForMainFrame == true) {
              _fail('Trình xem gặp lỗi tải trang cục bộ. Hãy thử mở lại.');
            }
          },
        ),
      );
      if (!active()) {
        await local.close();
        return;
      }
      await controller.loadRequest(address);
      if (!active()) {
        await local.close();
        return;
      }
      setState(() => _controller = controller);
      _timeout = Timer(const Duration(seconds: 45), () {
        if (active() && !_ready) {
          _fail(
            'Trình xem chưa tải được mô hình. Hãy thử lại hoặc kiểm tra Android System WebView.',
          );
        }
      });
    } catch (_) {
      if (local != null) await local.close();
      if (active()) {
        _fail(
          'Không mở được GLB đã lưu: file bị thiếu, hỏng hoặc trình xem chưa khả dụng. Quay lại chi tiết phiên để tải lại nếu cần.',
        );
      }
    }
  }

  void _fail(String message) {
    _timeout?.cancel();
    if (mounted) {
      setState(() {
        _error = message;
        _ready = false;
      });
    }
  }

  Future<void> _command(String script) async {
    if (!_ready) return;
    try {
      await _controller?.runJavaScript(script);
    } catch (_) {
      _fail('Không điều khiển được mô hình. Hãy thử mở lại.');
    }
  }

  Future<void> _flip() async {
    final next = !_upright;
    await _command('scanView.upright($next);');
    if (!mounted || !_ready) return;
    setState(() => _upright = next);
    try {
      await widget.transfer.saveViewOrientation(widget.entry, next);
    } catch (_) {
      if (mounted) {
        setState(
          () =>
              _viewNotice = 'Đã đổi chiều nhìn, nhưng chưa lưu được lựa chọn.',
        );
      }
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
        widget.entry.name,
        maxLines: 1,
        overflow: TextOverflow.ellipsis,
      ),
    ),
    body: SafeArea(
      child: LayoutBuilder(
        builder: (context, constraints) => ListView(
          padding: const EdgeInsets.all(16),
          children: [
            if (widget.entry.source == meshySource) const Text(aiModelLabel),
            Text(
              'Ngày tạo: ${localScanDate(widget.entry.createdAt)}${widget.entry.dateEstimated ? ' (ước tính từ dữ liệu cũ)' : ''}',
            ),
            if (widget.entry.isTestData)
              const Padding(
                padding: EdgeInsets.only(top: 8),
                child: Text(
                  'Dữ liệu kiểm tra: dựng từ ảnh công khai Sceaux Castle.',
                ),
              ),
            const SizedBox(height: 12),
            SizedBox(
              height: max(280, constraints.maxHeight * 0.62),
              child: ClipRRect(
                borderRadius: BorderRadius.circular(16),
                child: ColoredBox(
                  color: const Color(0xFFEDF3EF),
                  child: Stack(
                    children: [
                      if (_controller != null && _error == null)
                        Positioned.fill(
                          child: WebViewWidget(
                            key: ValueKey(_generation),
                            controller: _controller!,
                            gestureRecognizers:
                                const <Factory<OneSequenceGestureRecognizer>>{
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
                              padding: const EdgeInsets.all(20),
                              child: Column(
                                mainAxisSize: MainAxisSize.min,
                                children: [
                                  Text(_error!, textAlign: TextAlign.center),
                                  const SizedBox(height: 12),
                                  FilledButton(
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
              ),
            ),
            const SizedBox(height: 12),
            Semantics(
              liveRegion: true,
              child: Text(
                _ready
                    ? 'Mô hình sẵn sàng'
                    : _error == null
                    ? 'Đang mở mô hình trên thiết bị…'
                    : 'Chưa mở được mô hình',
              ),
            ),
            const SizedBox(height: 8),
            Wrap(
              alignment: WrapAlignment.center,
              spacing: 8,
              children: [
                IconButton.outlined(
                  tooltip: 'Xoay trái',
                  onPressed: _ready
                      ? () => _command('scanView.rotate(-0.392699);')
                      : null,
                  icon: const Icon(Icons.rotate_left),
                ),
                IconButton.outlined(
                  tooltip: 'Phóng to',
                  onPressed: _ready
                      ? () => _command('scanView.zoom(0.8);')
                      : null,
                  icon: const Icon(Icons.zoom_in),
                ),
                IconButton.outlined(
                  tooltip: 'Thu nhỏ',
                  onPressed: _ready
                      ? () => _command('scanView.zoom(1.25);')
                      : null,
                  icon: const Icon(Icons.zoom_out),
                ),
                IconButton.outlined(
                  tooltip: 'Xoay phải',
                  onPressed: _ready
                      ? () => _command('scanView.rotate(0.392699);')
                      : null,
                  icon: const Icon(Icons.rotate_right),
                ),
                IconButton.outlined(
                  tooltip: 'Đặt lại góc nhìn',
                  onPressed: _ready
                      ? () => _command('scanView.reset();')
                      : null,
                  icon: const Icon(Icons.restart_alt),
                ),
              ],
            ),
            OutlinedButton.icon(
              onPressed: _ready ? _flip : null,
              icon: const Icon(Icons.flip),
              label: Text(_upright ? 'Trở lại chiều gốc' : 'Lật đứng mô hình'),
            ),
            if (_viewNotice != null) Text(_viewNotice!),
            const Text(
              'Kéo một ngón để xoay; chụm hoặc tách hai ngón để thu/phóng. Nếu mô hình bị ngược, dùng Lật đứng. Mô hình mở từ file đã tải, không cần backend đang chạy.',
              textAlign: TextAlign.center,
            ),
          ],
        ),
      ),
    ),
  );
}
