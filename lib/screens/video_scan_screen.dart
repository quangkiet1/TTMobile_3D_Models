import 'dart:async';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../library/library_store.dart';
import '../library/viewer_screen.dart';
import '../models/scan_job.dart';
import '../models/video_input.dart';
import '../services/api/scan_api.dart';
import '../services/scan_library_bridge.dart';
import '../services/scan_transfer_controller.dart';
import '../services/storage/scan_transfer_store.dart';

class VideoScanScreen extends StatefulWidget {
  const VideoScanScreen({
    super.key,
    required this.library,
    this.transfer,
    this.pickVideo,
    this.videoInfo,
  });
  final LibraryStore library;
  final ScanTransferController? transfer;
  final Future<XFile?> Function(ImageSource)? pickVideo;
  final Future<Map<String, dynamic>> Function(String)? videoInfo;
  @override
  State<VideoScanScreen> createState() => _VideoScanScreenState();
}

class _VideoScanScreenState extends State<VideoScanScreen>
    with WidgetsBindingObserver {
  static const channel = MethodChannel('object3d/model_files');
  final _ip = TextEditingController();
  final _port = TextEditingController(text: '8001');
  final _name = TextEditingController(text: 'Video kiểm thử');
  late final ScanTransferController transfer;
  late final ScanLibraryBridge bridge;
  VideoInput? _video;
  LibraryModel? _saved;
  String? _error, _connectionMessage, _saveAttempt;
  bool _loading = true,
      _picking = false,
      _checking = false,
      _saving = false,
      _submitting = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    transfer =
        widget.transfer ??
        ScanTransferController(
          store: ScanTransferStore(
            documents: widget.library.documents,
            directoryName: 'video_scan_transfer',
          ),
          apiFactory: (address) =>
              ScanApi(address, localOnly: true, requiredMode: 'mock'),
          autoDownloadVideo: true,
          allowLanHttp: true,
        );
    bridge = ScanLibraryBridge(widget.library, transfer.store);
    transfer.addListener(_changed);
    unawaited(_boot());
  }

  Future<void> _boot() async {
    try {
      await transfer.initialize();
      if (!mounted) return;
      if (transfer.request != null) _name.text = transfer.request!.name;
      if (transfer.baseUrl.isNotEmpty) {
        final uri = Uri.parse(transfer.baseUrl);
        _ip.text = uri.host;
        _port.text = '${uri.port}';
      }
      _video = await transfer.store.loadVideoDraft();
      if (transfer.storageReady) transfer.startConnectionMonitoring();
      if (widget.pickVideo == null && Platform.isAndroid) {
        final lost = await ImagePicker().retrieveLostData();
        if (lost.files?.isNotEmpty == true) {
          await _acceptVideo(lost.files!.first);
        }
      }
    } catch (_) {
      _error =
          'Không khôi phục được video đã chọn. Bạn có thể chọn lại video gốc.';
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _changed() {
    final request = transfer.request;
    if (mounted &&
        request?.modelFile != null &&
        request?.scan?.status == ScanStatus.completed &&
        !_saving &&
        _saveAttempt != request!.scan!.id) {
      unawaited(_saveToLibrary());
    }
  }

  Future<void> _saveToLibrary() async {
    final request = transfer.request;
    if (request == null || _saving) return;
    setState(() {
      _saving = true;
      _saveAttempt = request.scan?.id;
      _error = null;
    });
    try {
      final model = await bridge.save(request);
      if (mounted) setState(() => _saved = model);
    } catch (_) {
      if (mounted) {
        setState(
          () => _error = 'Chưa lưu được GLB vào thư viện. Kiểm tra dung lượng và bấm thử lưu lại.',
        );
      }
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  Future<void> _configure() async {
    setState(() {
      _checking = true;
      _connectionMessage = null;
      _error = null;
    });
    try {
      final port = int.tryParse(_port.text.trim());
      if (port == null || port < 1 || port > 65535) {
        throw const FormatException('Cổng cần từ 1 đến 65535.');
      }
      final address = lanBackendAddress('http://${_ip.text.trim()}:$port');
      final worker = await transfer.configure(address);
      if (mounted) {
        setState(
          () => _connectionMessage = worker
              ? 'Đã kết nối server MOCK và lưu địa chỉ PC.'
              : 'Đã kết nối server MOCK. Worker chưa chạy; video sẽ chờ trong hàng đợi.',
        );
      }
    } catch (error) {
      if (mounted) {
        setState(
          () => _error = error.toString().replaceFirst('FormatException: ', ''),
        );
      }
    } finally {
      if (mounted) setState(() => _checking = false);
    }
  }

  Future<void> _acceptVideo(XFile file, {String? displayName}) async {
    final info = widget.videoInfo == null
        ? await channel.invokeMapMethod<String, dynamic>('videoInfo', {
            'path': file.path,
          })
        : await widget.videoInfo!(file.path);
    if (info == null) {
      throw const FormatException('Không đọc được thời lượng video.');
    }
    final duration = (info['durationMilliseconds'] as num).toInt();
    if (duration < 1000 || duration > 60050) {
      throw const FormatException('Chọn video từ 1 đến 60 giây.');
    }
    final video = await transfer.store.saveVideoDraft(
      file.path,
      displayName: displayName ?? file.name,
      durationMilliseconds: duration,
    );
    if (transfer.request?.scan?.terminal == true) {
      await transfer.clearCurrent();
    }
    if (mounted) {
      setState(() {
        _video = video;
        _saved = null;
        _saveAttempt = null;
        _error = null;
      });
    }
  }

  Future<void> _pick(ImageSource source) async {
    setState(() {
      _picking = true;
      _error = null;
    });
    try {
      XFile? file;
      if (widget.pickVideo != null) {
        file = await widget.pickVideo!(source);
      } else if (source == ImageSource.gallery) {
        final selected = await channel.invokeMapMethod<String, dynamic>(
          'pickVideo',
        );
        if (selected != null) {
          file = XFile(
            selected['path'] as String,
            name: selected['name'] as String,
          );
          await _acceptVideo(file, displayName: selected['name'] as String);
        }
        return;
      } else {
        file = await ImagePicker().pickVideo(
          source: source,
          maxDuration: const Duration(seconds: 60),
        );
      }
      if (file != null) await _acceptVideo(file);
    } catch (_) {
      if (mounted) {
        setState(
          () => _error = 'Không đọc được video. Chọn clip 1–60 giây, tối đa 250 MiB và 4K; kiểm tra quyền Camera nếu được hỏi.',
        );
      }
    } finally {
      if (mounted) setState(() => _picking = false);
    }
  }

  Future<void> _submit() async {
    final video = _video;
    if (video == null || _submitting) return;
    setState(() => _submitting = true);
    try {
      if (transfer.request != null) await transfer.clearCurrent();
      if (!mounted) return;
      setState(() {
        _saved = null;
        _saveAttempt = null;
        _error = null;
      });
      await transfer.startVideo(
        video.path,
        _name.text,
        displayName: video.displayName,
        durationMilliseconds: video.durationMilliseconds,
      );
    } catch (_) {
      if (mounted) {
        setState(
          () => _error =
              'Không lưu được phiên video. Kiểm tra dung lượng rồi thử lại.',
        );
      }
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _closeJob() async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Đóng theo dõi job?'),
        content: const Text(
          'Job trên PC có thể vẫn chạy. Video gốc và GLB đã lưu được giữ nguyên.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: const Text('Hủy'),
          ),
          TextButton(
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Đóng theo dõi'),
          ),
        ],
      ),
    );
    if (confirmed == true) {
      await transfer.clearCurrent();
      if (mounted) {
        setState(() {
          _saved = null;
          _saveAttempt = null;
        });
      }
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) =>
      transfer.setForeground(state == AppLifecycleState.resumed);
  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    transfer.removeListener(_changed);
    transfer.dispose();
    _ip.dispose();
    _port.dispose();
    _name.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: transfer,
    builder: (context, _) {
      final busy =
          _loading ||
          _picking ||
          _checking ||
          _saving ||
          _submitting ||
          transfer.busy;
      final request = transfer.request;
      final scan = request?.scan;
      final pending = transfer.hasPending;
      final video = request?.video ?? _video;
      return Scaffold(
        appBar: AppBar(title: const Text('Video → PC LAN · MOCK')),
        body: SafeArea(
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: [
              const Text(
                'MOCK — mô hình mẫu kiểm thử truyền nhận, không phải kết quả scan 3D.',
                style: TextStyle(fontWeight: FontWeight.bold),
              ),
              const SizedBox(height: 16),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _ip,
                      enabled: !busy && !pending,
                      keyboardType: TextInputType.number,
                      decoration: const InputDecoration(labelText: 'IP PC'),
                    ),
                  ),
                  const SizedBox(width: 12),
                  SizedBox(
                    width: 100,
                    child: TextField(
                      controller: _port,
                      enabled: !busy && !pending,
                      keyboardType: TextInputType.number,
                      decoration: const InputDecoration(labelText: 'Cổng'),
                    ),
                  ),
                ],
              ),
              FilledButton(
                onPressed: busy || pending ? null : _configure,
                child: const Text('Kiểm tra và lưu'),
              ),
              if (_connectionMessage != null) Text(_connectionMessage!),
              if (transfer.configured) Text('PC đã lưu: ${transfer.baseUrl}'),
              const SizedBox(height: 16),
              const Text(
                'Quay 1×, 1080p, đi chậm quanh vật đứng yên khoảng 25–45 giây. Không xoay vật. Chỉ chọn một video, tối đa 60 giây / 250 MiB.',
              ),
              Wrap(
                spacing: 8,
                children: [
                  OutlinedButton.icon(
                    onPressed: busy || pending
                        ? null
                        : () => _pick(ImageSource.camera),
                    icon: const Icon(Icons.videocam_outlined),
                    label: const Text('Quay video'),
                  ),
                  OutlinedButton.icon(
                    onPressed: busy || pending
                        ? null
                        : () => _pick(ImageSource.gallery),
                    icon: const Icon(Icons.video_library_outlined),
                    label: const Text('Chọn video'),
                  ),
                ],
              ),
              if (video != null) ...[
                Text('Video: ${video.displayName ?? 'Video đã lưu'}'),
                Text(
                  'Thời lượng: ${video.durationMilliseconds == null ? 'chưa xác nhận' : '${(video.durationMilliseconds! / 1000).toStringAsFixed(1)} giây'} · ${modelSizeLabel(video.bytes)}',
                ),
              ],
              TextField(
                controller: _name,
                maxLength: 80,
                enabled: !busy && !pending,
                decoration: const InputDecoration(labelText: 'Tên vật thể'),
              ),
              FilledButton(
                onPressed:
                    busy ||
                        pending ||
                        !transfer.configured ||
                        !transfer.storageReady ||
                        _video == null
                    ? null
                    : _submit,
                child: const Text('Gửi video (MOCK)'),
              ),
              if (scan != null) ...[
                SelectableText('Job: ${scan.id}'),
                Text(switch (scan.status) {
                  ScanStatus.queued => 'Đang chờ worker trên PC',
                  ScanStatus.processing =>
                    'PC đang xử lý: ${scan.stage ?? 'đang bắt đầu'}',
                  ScanStatus.completed =>
                    'Job MOCK hoàn tất · GLB mẫu, không phải scan',
                  ScanStatus.failed =>
                    'Job thất bại · không có mô hình kết quả',
                }),
              ],
              if (transfer.phase == TransferPhase.uploading) ...[
                const Text('Đang tải video lên PC'),
                LinearProgressIndicator(value: transfer.uploadProgress),
                if (transfer.uploadProgress != null)
                  Text(
                    '${(transfer.uploadProgress! * 100).toStringAsFixed(0)}% tải lên',
                  ),
              ],
              if (transfer.phase == TransferPhase.downloading) ...[
                const Text('Đang tải GLB mẫu MOCK về điện thoại'),
                LinearProgressIndicator(value: transfer.downloadProgress),
                if (transfer.downloadProgress != null)
                  Text(
                    '${(transfer.downloadProgress! * 100).toStringAsFixed(0)}% tải xuống',
                  ),
              ],
              if (scan?.status == ScanStatus.queued ||
                  scan?.status == ScanStatus.processing)
                const LinearProgressIndicator(),
              if (busy) const LinearProgressIndicator(),
              if (_saving) const Text('Đang lưu GLB mẫu MOCK vào thư viện…'),
              if (_error != null) Text(_error!),
              if (transfer.message != null) Text(transfer.message!),
              if (request != null &&
                  transfer.phase == TransferPhase.paused &&
                  transfer.retryable)
                OutlinedButton(
                  onPressed: busy ? null : transfer.retry,
                  child: const Text('Kết nối lại job hiện tại'),
                ),
              if (scan?.status == ScanStatus.completed &&
                  request?.modelFile == null)
                OutlinedButton(
                  onPressed: busy ? null : transfer.download,
                  child: const Text('Tải lại GLB mẫu MOCK'),
                ),
              if (request?.modelFile != null && _saved == null)
                OutlinedButton(
                  onPressed: busy ? null : _saveToLibrary,
                  child: const Text('Thử lưu vào thư viện'),
                ),
              if (_saved != null) ...[
                const Text(
                  'Đã lưu GLB mẫu MOCK vào thư viện. Có thể xem khi tắt Internet.',
                ),
                FilledButton(
                  onPressed: () => Navigator.push<void>(
                    context,
                    MaterialPageRoute(
                      builder: (_) => LibraryViewerScreen(
                        model: _saved!,
                        store: widget.library,
                      ),
                    ),
                  ),
                  child: const Text('Mở GLB mẫu MOCK'),
                ),
              ],
              if (request != null)
                TextButton(
                  onPressed: busy ? null : _closeJob,
                  child: const Text('Đóng theo dõi job'),
                ),
            ],
          ),
        ),
      );
    },
  );
}
