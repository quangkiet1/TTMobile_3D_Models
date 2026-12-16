import 'package:material_ui/material_ui.dart';

import '../models/photo_batch.dart';
import '../models/scan_job.dart';
import '../models/scan_history.dart';
import '../services/scan_transfer_controller.dart';
import 'backend_settings_screen.dart';
import 'model_viewer_screen.dart';
import 'meshy_photo_selection_screen.dart';
import 'scan_history_screen.dart';
import '../widgets/scan_failure_help.dart';

String localDateLabel(ScanRequest request) =>
    '${localScanDate(request.scan?.createdAt ?? request.createdAt)}${request.scan?.createdAt == null && request.dateEstimated ? ' (ước tính)' : ''}';

String transferLabel(ScanTransferController transfer) =>
    switch (transfer.phase) {
      TransferPhase.idle => 'Sẵn sàng gửi bộ ảnh',
      TransferPhase.checking => 'Đang kiểm tra phiên và kết nối…',
      TransferPhase.uploading =>
        transfer.request?.video == null
            ? 'Đang tải ảnh lên máy chủ…'
            : 'Đang tải một video lên máy chủ…',
      TransferPhase.watching =>
        transfer.request?.scan?.status == ScanStatus.queued
            ? 'Đang chờ đến lượt dựng 3D'
            : 'Máy chủ đang dựng mô hình 3D',
      TransferPhase.ready => 'Máy chủ đã dựng xong mô hình',
      TransferPhase.downloading => 'Đang tải và kiểm tra mô hình…',
      TransferPhase.completed => 'Mô hình đã tải và kiểm tra hợp lệ',
      TransferPhase.paused => 'Cần kiểm tra lại kết nối hoặc dữ liệu',
      TransferPhase.failed => 'Chưa hoàn tất dựng mô hình',
    };

String stageLabel(String? stage) => switch (stage) {
  'starting' || 'preparing_images' => 'Chuẩn bị ảnh',
  'extracting_video' => 'Trích khung hình từ video',
  'selecting_frames' || 'frames_ready' => 'Chọn khung rõ và có phần chung',
  'meshy_submitting' => 'Đang gửi ảnh đã chọn tới Meshy',
  'meshy_queued' => 'Đang chờ lượt xử lý tại Meshy',
  'meshy_generating' => 'Meshy đang dựng mô hình',
  'meshy_reconnecting' => 'Máy chủ đang kết nối lại với Meshy',
  'meshy_downloading' => 'Máy chủ đang tải GLB từ Meshy',
  '01_features' => 'Tìm chi tiết trong ảnh',
  '02_matching' => 'Ghép các góc chụp',
  '03_sparse' || '04_sparse_export' => 'Ước lượng vị trí camera',
  '05_undistort' ||
  '06_dense_camera_export' ||
  '07_import_mvs' => 'Chuẩn bị dựng bề mặt',
  '08_dense_cpu' => 'Dựng đám mây điểm dày',
  '09_mesh' => 'Tạo lưới bề mặt',
  '10_texture_glb' => 'Tạo texture',
  '11_embed_textures' || 'validating_model' => 'Đóng gói và kiểm tra mô hình',
  _ => 'Đang chờ thông tin từ máy chủ',
};

class ScanTransferScreen extends StatefulWidget {
  const ScanTransferScreen({super.key, required this.transfer, this.batch});
  final ScanTransferController transfer;
  final PhotoBatch? batch;
  @override
  State<ScanTransferScreen> createState() => _ScanTransferScreenState();
}

class _ScanTransferScreenState extends State<ScanTransferScreen> {
  final _name = TextEditingController(text: 'Vật thể');
  PhotoBatch? _meshyBatch;

  Future<void> _selectMeshyPhotos() async {
    final selected = await Navigator.push<PhotoBatch>(
      context,
      MaterialPageRoute(
        builder: (_) => MeshyPhotoSelectionScreen(
          batch: widget.batch!,
          initial: _meshyBatch,
        ),
      ),
    );
    if (mounted && selected != null) setState(() => _meshyBatch = selected);
  }

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _forget() async {
    final terminal = widget.transfer.request?.scan?.terminal == true;
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(
          terminal ? 'Đóng thông tin phiên?' : 'Bỏ theo dõi phiên này?',
        ),
        content: Text(
          terminal
              ? 'Phiên này đã kết thúc. Lịch sử, mô hình đã tải và bộ ảnh trên điện thoại được giữ nguyên. Bạn có thể kiểm tra/chụp thêm ảnh rồi tạo phiên mới.'
              : 'Tác vụ trên máy chủ có thể vẫn tiếp tục chạy. Bộ ảnh trên điện thoại được giữ nguyên. Thao tác này không hủy tác vụ trên máy chủ.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Tiếp tục giữ'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: Text(terminal ? 'Đóng phiên' : 'Bỏ theo dõi'),
          ),
        ],
      ),
    );
    if (confirmed == true) {
      try {
        await widget.transfer.clearCurrent();
        if (mounted) Navigator.pop(context);
      } catch (_) {
        if (mounted) {
          ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(
              content: Text(
                'Không lưu được thay đổi. Hãy kiểm tra dung lượng.',
              ),
            ),
          );
        }
      }
    }
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: widget.transfer,
    builder: (context, _) {
      final transfer = widget.transfer;
      final request = transfer.request;
      final scan = request?.scan;
      final uploading = transfer.phase == TransferPhase.uploading;
      final downloading = transfer.phase == TransferPhase.downloading;
      final starting = request == null;
      final archived = transfer.historyEntries.where(
        (e) => e.requestId == request?.requestId,
      );
      return Scaffold(
        appBar: AppBar(
          title: const Text('Dựng mô hình 3D'),
          actions: [
            IconButton(
              tooltip: 'Lịch sử phiên quét',
              onPressed: () => Navigator.push(
                context,
                MaterialPageRoute<void>(
                  builder: (_) => ScanHistoryScreen(transfer: transfer),
                ),
              ),
              icon: const Icon(Icons.history),
            ),
          ],
        ),
        body: SafeArea(
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: [
              Text(
                transferLabel(transfer),
                style: Theme.of(context).textTheme.headlineSmall,
              ),
              const SizedBox(height: 16),
              if (starting && widget.batch != null) ...[
                const SizedBox(height: 16),
                TextField(
                  controller: _name,
                  enabled: !transfer.busy,
                  maxLength: 80,
                  decoration: const InputDecoration(
                    labelText: 'Tên vật thể',
                    border: OutlineInputBorder(),
                  ),
                ),
                const SizedBox(height: 12),
                OutlinedButton(
                  onPressed: transfer.busy ? null : _selectMeshyPhotos,
                  child: Text(
                    _meshyBatch == null
                        ? 'Chọn 1–4 ảnh cho Meshy AI'
                        : 'Đổi ảnh hoặc thứ tự gửi',
                  ),
                ),
                if (_meshyBatch case final selected?) ...[
                  Text(
                    'Thứ tự gửi: ${selected.photos.map((photo) => 'ảnh ${widget.batch!.photos.indexOf(photo) + 1}').join(' → ')}. '
                    'Ảnh đầu tiên là mặt trước.',
                  ),
                  const Text(
                    'Ảnh đã chọn sẽ được gửi đến Meshy và tác vụ sử dụng credits.',
                  ),
                  FilledButton(
                    onPressed:
                        transfer.busy ||
                            !transfer.storageReady ||
                            !transfer.configured
                        ? null
                        : () => transfer.start(
                            selected,
                            _name.text,
                            useMeshy: true,
                          ),
                    child: const Text('Gửi ảnh và dựng bằng Meshy'),
                  ),
                ],
                const SizedBox(height: 16),
                const Text('COLMAP/OpenMVS thử nghiệm · Cần 8–9 ảnh'),
                OutlinedButton(
                  onPressed:
                      transfer.busy ||
                          !transfer.storageReady ||
                          !transfer.configured ||
                          !widget.batch!.meetsMinimumCount
                      ? null
                      : () => transfer.start(widget.batch!, _name.text),
                  child: const Text('Tải ảnh và dựng mô hình'),
                ),
              ],
              if (starting)
                OutlinedButton(
                  onPressed: transfer.busy
                      ? null
                      : () => Navigator.push(
                          context,
                          MaterialPageRoute<void>(
                            builder: (_) =>
                                BackendSettingsScreen(transfer: transfer),
                          ),
                        ),
                  child: const Text('Cấu hình kết nối máy chủ'),
                ),
              if (request != null) ...[
                if (request.useMeshy) const Text(aiModelLabel),
                Text(
                  request.video == null
                      ? 'Vật thể: ${request.name} · ${request.batch.photos.length} ảnh'
                      : 'Vật thể: ${request.name} · 1 video · ${scan?.imageCount ?? 0} khung hình được chọn',
                ),
                Text('Ngày tạo: ${localDateLabel(request)}'),
                const SizedBox(height: 8),
                SelectableText('Máy chủ: ${request.baseUrl}'),
                if (scan != null) ...[
                  const SizedBox(height: 8),
                  SelectableText('Mã phiên: ${scan.id}'),
                ],
              ],
              if (uploading) ...[
                const SizedBox(height: 20),
                LinearProgressIndicator(value: transfer.uploadProgress),
                const SizedBox(height: 8),
                Text(
                  '${((transfer.uploadProgress ?? 0) * 100).toStringAsFixed(0)}% · ${(transfer.sentBytes / 1048576).toStringAsFixed(1)} / ${(transfer.totalBytes / 1048576).toStringAsFixed(1)} MiB',
                ),
                const Text(
                  'Tải đủ 100% chưa có nghĩa máy chủ đã xác nhận nhận ảnh. Hãy chờ phản hồi.',
                ),
              ],
              if (transfer.phase == TransferPhase.checking ||
                  transfer.phase == TransferPhase.watching) ...[
                const SizedBox(height: 20),
                LinearProgressIndicator(
                  value: scan?.progress == null ? null : scan!.progress! / 100,
                ),
                if (scan?.progress != null) Text('${scan!.progress}%'),
                const SizedBox(height: 12),
                Text(
                  scan?.status == ScanStatus.processing
                      ? stageLabel(scan?.stage)
                      : 'Thông tin được cập nhật khi ứng dụng đang mở.',
                ),
                const SizedBox(height: 8),
                const Text(
                  'Dựng 3D có thể mất vài phút. Bạn có thể về trang chủ và mở lại phiên này để theo dõi.',
                ),
              ],
              if (downloading) ...[
                const SizedBox(height: 20),
                LinearProgressIndicator(value: transfer.downloadProgress),
                Text(
                  '${((transfer.downloadProgress ?? 0) * 100).toStringAsFixed(0)}%',
                ),
              ],
              if (transfer.message != null)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 20),
                  child: Text(transfer.message!),
                ),
              if (transfer.historyNotice != null) Text(transfer.historyNotice!),
              if (scan?.status == ScanStatus.failed) ...[
                OutlinedButton(
                  onPressed: transfer.busy ? null : transfer.retry,
                  child: const Text('Cập nhật lý do từ máy chủ'),
                ),
                if (request?.useMeshy != true)
                  ScanFailureHelp(errorCode: scan?.errorCode),
              ],
              if (transfer.phase == TransferPhase.paused &&
                  request != null &&
                  transfer.retryable)
                FilledButton(
                  onPressed: transfer.busy ? null : transfer.retry,
                  child: const Text('Thử kết nối lại và kiểm tra phiên'),
                ),
              if (scan?.status == ScanStatus.completed) ...[
                const SizedBox(height: 16),
                Text(
                  '${scan!.model!.triangles} tam giác · ${(scan.model!.bytes / 1048576).toStringAsFixed(2)} MiB',
                ),
                if (!downloading)
                  FilledButton(
                    onPressed: transfer.busy ? null : transfer.download,
                    child: Text(
                      transfer.phase == TransferPhase.completed
                          ? 'Tải và kiểm tra lại mô hình'
                          : 'Tải mô hình về điện thoại',
                    ),
                  ),
                if (request?.modelFile != null)
                  SelectableText(
                    'File đã lưu trong ứng dụng: ${request!.modelFile}',
                  ),
                const SizedBox(height: 12),
                if (transfer.phase == TransferPhase.completed &&
                    archived.isNotEmpty)
                  FilledButton.icon(
                    onPressed: () => Navigator.push(
                      context,
                      MaterialPageRoute<void>(
                        builder: (_) => ModelViewerScreen(
                          entry: archived.first,
                          transfer: transfer,
                        ),
                      ),
                    ),
                    icon: const Icon(Icons.view_in_ar_outlined),
                    label: const Text('Mở mô hình 3D'),
                  ),
                const Text(
                  'Mô hình đã tải có thể mở lại từ lịch sử khi không có kết nối máy chủ.',
                ),
              ],
              if (request != null && !transfer.busy) ...[
                const SizedBox(height: 24),
                TextButton(
                  onPressed: _forget,
                  child: Text(
                    scan?.terminal == true
                        ? 'Đóng thông tin phiên để tạo phiên mới'
                        : 'Bỏ theo dõi phiên này',
                  ),
                ),
              ],
            ],
          ),
        ),
      );
    },
  );
}
