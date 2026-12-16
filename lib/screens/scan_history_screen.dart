import 'package:dio/dio.dart';
import 'package:material_ui/material_ui.dart';

import '../models/scan_history.dart';
import '../models/scan_job.dart';
import '../services/scan_transfer_controller.dart';
import '../services/model_exporter.dart';

import 'package:share_plus/share_plus.dart';

import 'model_viewer_screen.dart';
import '../widgets/scan_failure_help.dart';

class ScanHistoryScreen extends StatelessWidget {
  const ScanHistoryScreen({super.key, required this.transfer});
  final ScanTransferController transfer;
  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: transfer,
    builder: (context, _) => Scaffold(
      appBar: AppBar(
        title: const Text('Lịch sử phiên quét'),
        actions: [
          IconButton(
            tooltip: 'Đọc lại lịch sử',
            onPressed: transfer.reloadHistory,
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            if (transfer.historyNotice != null)
              Padding(
                padding: const EdgeInsets.only(bottom: 16),
                child: Text(transfer.historyNotice!),
              ),
            if (transfer.historyEntries.isEmpty)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 60),
                child: Text(
                  'Chưa có phiên quét. Chọn hoặc chụp ảnh để bắt đầu.',
                  textAlign: TextAlign.center,
                ),
              ),
            for (final entry in transfer.historyEntries)
              Card(
                child: ListTile(
                  leading: Icon(
                    entry.status == HistoryStatus.completed
                        ? Icons.check_circle_outline
                        : entry.status == HistoryStatus.failed
                        ? Icons.error_outline
                        : Icons.schedule,
                    color: entry.status == HistoryStatus.failed
                        ? Theme.of(context).colorScheme.error
                        : null,
                  ),
                  title: Text(
                    entry.name,
                    maxLines: 2,
                    overflow: TextOverflow.ellipsis,
                  ),
                  subtitle: Text(
                    '${historyStatusLabel(entry.status)}\n${localScanDate(entry.createdAt)}${entry.dateEstimated ? ' (ước tính)' : ''} · ${entry.source == 'video' ? '1 video · ${entry.imageCount} khung hình' : '${entry.imageCount} ảnh'}${entry.source == meshySource ? '\n$aiModelLabel' : ''}${entry.isTestData ? '\nẢnh công khai kiểm tra' : ''}',
                  ),
                  isThreeLine: true,
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => Navigator.push(
                    context,
                    MaterialPageRoute<void>(
                      builder: (_) => ScanHistoryDetailScreen(
                        transfer: transfer,
                        requestId: entry.requestId,
                      ),
                    ),
                  ),
                ),
              ),
          ],
        ),
      ),
    ),
  );
}

class ScanHistoryDetailScreen extends StatefulWidget {
  const ScanHistoryDetailScreen({
    super.key,
    required this.transfer,
    required this.requestId,
  });
  final ScanTransferController transfer;
  final String requestId;
  @override
  State<ScanHistoryDetailScreen> createState() =>
      _ScanHistoryDetailScreenState();
}

class _ScanHistoryDetailScreenState extends State<ScanHistoryDetailScreen> {
  bool _downloading = false;
  bool _sharing = false;
  double? _progress;
  String? _message;
  CancelToken? _cancel;

  Future<void> _export(
    ScanHistoryEntry entry,
    BuildContext buttonContext,
  ) async {
    if (_sharing || _downloading) return;
    final box = buttonContext.findRenderObject() as RenderBox?;
    final origin = box == null
        ? null
        : box.localToGlobal(Offset.zero) & box.size;
    setState(() {
      _sharing = true;
      _message = null;
    });
    try {
      final path = await widget.transfer.verifiedHistoryModel(entry);
      final result = await ModelExporter().export(entry, path, origin: origin);
      if (mounted) {
        setState(
          () => _message = switch (result.status) {
            ShareResultStatus.dismissed => 'Đã đóng bảng chia sẻ.',
            ShareResultStatus.success =>
              'Đã chuyển tệp sang ứng dụng bạn chọn.',
            ShareResultStatus.unavailable =>
              'Thiết bị không báo kết quả xuất tệp.',
          },
        );
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _message =
              'Không xuất được GLB. Hãy kiểm tra tệp đã tải và thử lại.',
        );
      }
    } finally {
      if (mounted) setState(() => _sharing = false);
    }
  }

  @override
  void dispose() {
    _cancel?.cancel();
    super.dispose();
  }

  Future<void> _download(ScanHistoryEntry entry) async {
    setState(() {
      _downloading = true;
      _message = null;
      _progress = null;
    });
    _cancel = CancelToken();
    try {
      await widget.transfer.downloadArchived(
        entry,
        cancelToken: _cancel!,
        onProgress: (received, total) {
          if (mounted) {
            setState(() => _progress = total > 0 ? received / total : null);
          }
        },
      );
      if (mounted) setState(() => _message = 'Đã tải và kiểm tra GLB hợp lệ.');
    } catch (_) {
      if (mounted) {
        setState(
          () => _message = 'Không tải hoặc kiểm tra được mô hình. Kiểm tra kết nối máy chủ và thử lại; lịch sử được giữ nguyên.',
        );
      }
    } finally {
      if (mounted) setState(() => _downloading = false);
      _cancel = null;
    }
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: widget.transfer,
    builder: (context, _) {
      final matches = widget.transfer.historyEntries.where(
        (e) => e.requestId == widget.requestId,
      );
      final entry = matches.isEmpty ? null : matches.first;
      return Scaffold(
        appBar: AppBar(title: const Text('Chi tiết phiên quét')),
        body: SafeArea(
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: [
              if (entry == null)
                const Text(
                  'Chưa đọc được bản ghi này. Hãy quay lại và đọc lại lịch sử.',
                )
              else ...[
                Text(
                  entry.name,
                  style: Theme.of(context).textTheme.headlineSmall,
                ),
                const SizedBox(height: 12),
                Text(historyStatusLabel(entry.status)),
                if (entry.source == meshySource) const Text(aiModelLabel),
                Text(
                  'Ngày tạo: ${localScanDate(entry.createdAt)}${entry.dateEstimated ? ' (ước tính)' : ''}',
                ),
                if (entry.finishedAt != null)
                  Text('Hoàn tất: ${localScanDate(entry.finishedAt!)}'),
                Text(
                  entry.source == 'video'
                      ? '1 video · ${entry.imageCount} khung hình được chọn'
                      : '${entry.imageCount} ảnh',
                ),
                if (entry.isTestData)
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 12),
                    child: Text(
                      'Dữ liệu kiểm tra từ ảnh công khai Sceaux Castle, không phải bộ ảnh vật thể riêng.',
                    ),
                  ),
                if (entry.scanId != null)
                  SelectableText('Mã phiên: ${entry.scanId}'),
                if (entry.error != null)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 16),
                    child: Text(entry.error!),
                  ),
                if (entry.status == HistoryStatus.completed) ...[
                  const SizedBox(height: 16),
                  Text(
                    '${entry.model!.triangles} tam giác · ${(entry.model!.bytes / 1048576).toStringAsFixed(2)} MiB',
                  ),
                  Text(
                    entry.modelFile == null
                        ? 'Mô hình đã dựng trên máy chủ, chưa có bản tải đã xác nhận.'
                        : 'Có thông tin bản tải cục bộ. App kiểm tra lại file trước khi mở 3D.',
                  ),
                  const SizedBox(height: 12),
                  FilledButton.icon(
                    onPressed:
                        entry.modelFile == null || _downloading || _sharing
                        ? null
                        : () => Navigator.push(
                            context,
                            MaterialPageRoute<void>(
                              builder: (_) => ModelViewerScreen(
                                entry: entry,
                                transfer: widget.transfer,
                              ),
                            ),
                          ),
                    icon: const Icon(Icons.view_in_ar_outlined),
                    label: const Text('Mở mô hình 3D'),
                  ),
                  Builder(
                    builder: (buttonContext) => OutlinedButton.icon(
                      onPressed:
                          entry.modelFile == null || _downloading || _sharing
                          ? null
                          : () => _export(entry, buttonContext),
                      icon: const Icon(Icons.ios_share_outlined),
                      label: Text(_sharing ? 'Đang chuẩn bị GLB…' : 'Xuất GLB'),
                    ),
                  ),
                  OutlinedButton(
                    onPressed: _downloading || _sharing
                        ? null
                        : () => _download(entry),
                    child: Text(
                      entry.modelFile == null
                          ? 'Tải mô hình'
                          : 'Tải lại mô hình nếu file mất hoặc hỏng',
                    ),
                  ),
                ] else if (entry.status == HistoryStatus.failed &&
                    entry.source != meshySource)
                  ScanFailureHelp(errorCode: entry.errorCode)
                else if (entry.status != HistoryStatus.failed)
                  const Padding(
                    padding: EdgeInsets.only(top: 16),
                    child: Text(
                      'Phiên này chưa có kết quả thành công. Nếu là phiên hiện tại, mở từ trang chủ để tiếp tục theo dõi.',
                    ),
                  ),
                if (_downloading) LinearProgressIndicator(value: _progress),
                if (_message != null)
                  Padding(
                    padding: const EdgeInsets.only(top: 16),
                    child: Text(_message!),
                  ),
              ],
            ],
          ),
        ),
      );
    },
  );
}
