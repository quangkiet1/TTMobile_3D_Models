import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../models/scan_history.dart';
import '../models/scan_job.dart';
import '../services/scan_transfer_controller.dart';
import '../services/unity_viewer.dart';
import 'legacy_model_viewer_screen.dart';

class ModelViewerScreen extends StatefulWidget {
  const ModelViewerScreen({
    super.key,
    required this.entry,
    required this.transfer,
  });
  final ScanHistoryEntry entry;
  final ScanTransferController transfer;
  @override
  State<ModelViewerScreen> createState() => _ModelViewerScreenState();
}

class _ModelViewerScreenState extends State<ModelViewerScreen> {
  final _unity = UnityViewer();
  bool _busy = false, _available = false, _launched = false;
  String? _error, _verifiedPath;
  @override
  void initState() {
    super.initState();
    unawaited(_prepare());
  }

  Future<void> _prepare() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final path = await widget.transfer.verifiedHistoryModel(widget.entry);
      final available = await _unity.available();
      if (!mounted) return;
      setState(() {
        _verifiedPath = path;
        _available = available;
      });
      if (available) await _open();
    } catch (_) {
      if (mounted) {
        setState(
          () => _error = 'Không mở được GLB đã lưu: file bị thiếu, hỏng hoặc trình xem chưa khả dụng.',
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _open() async {
    if (_verifiedPath == null || !_available) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final checked = await widget.transfer.verifiedHistoryModel(widget.entry);
      if (!mounted) return;
      await _unity.open(widget.entry, checked);
      if (mounted) setState(() => _launched = true);
    } catch (_) {
      if (mounted) {
        setState(
          () => _error = 'Không mở được Unity hoặc GLB đã thay đổi. Hãy kiểm tra file và thử lại.',
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(widget.entry.name)),
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          if (widget.entry.source == meshySource) const Text(aiModelLabel),
          Text('Ngày tạo: ${localScanDate(widget.entry.createdAt)}'),
          if (widget.entry.isTestData)
            const Padding(
              padding: EdgeInsets.symmetric(vertical: 12),
              child: Text(
                'Dữ liệu thử: dựng từ ảnh công khai Sceaux Castle; không phải vật thể của bạn.',
              ),
            ),
          const SizedBox(height: 16),
          if (_busy) const Center(child: CircularProgressIndicator()),
          if (_error != null) ...[
            Text(_error!),
            FilledButton(
              onPressed: _busy ? null : _prepare,
              child: const Text('Thử mở lại'),
            ),
          ] else if (!_busy && !_available)
            const Text(
              'Bản cài này chưa có Unity runtime. Cần export và tích hợp Unity trước khi kiểm chứng Giai đoạn 3.',
            ),
          if (_available)
            FilledButton.icon(
              onPressed: _busy ? null : _open,
              icon: const Icon(Icons.view_in_ar),
              label: const Text('Mở Unity toàn màn hình'),
            ),
          if (_launched)
            const Text(
              'Đã gửi yêu cầu mở Unity. Kết quả tải mô hình được hiển thị trong Unity.',
            ),
          if (_verifiedPath != null) ...[
            const SizedBox(height: 20),
            OutlinedButton(
              onPressed: _busy
                  ? null
                  : () => Navigator.of(context).push(
                      MaterialPageRoute<void>(
                        builder: (_) => LegacyModelViewerScreen(
                          entry: widget.entry,
                          transfer: widget.transfer,
                        ),
                      ),
                    ),
              child: const Text('Xem 3D ngay trong ứng dụng'),
            ),
            const Text('Mở tệp GLB đã lưu để xoay, thu phóng và lật mô hình.'),
          ],
        ],
      ),
    ),
  );
}
