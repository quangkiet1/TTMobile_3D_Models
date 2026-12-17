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

String videoStageLabel(String? stage) =>
    const {
      'extracting_video': 'Trích khung hình',
      'analyzing_frames': 'Kiểm tra độ rõ và vùng chồng lấp',
      'frames_ready': 'Đã chọn khung hình',
      '01_features': 'Tìm đặc trưng ảnh',
      '02_matching': 'Ghép các góc nhìn',
      '03_sparse': 'Tính vị trí camera',
      '04_sparse_export': 'Kiểm tra mô hình camera',
      '05_undistort': 'Hiệu chỉnh ảnh',
      '06_dense_camera_export': 'Chuẩn bị dữ liệu camera',
      '07_import_mvs': 'Chuẩn bị dựng bề mặt',
      '08_dense_cpu': 'Dựng đám mây điểm dày',
      '09_mesh': 'Dựng lưới bề mặt',
      '10_texture_glb': 'Phủ màu và texture',
      '11_embed_textures': 'Đóng gói GLB',
      '12_orient': 'Đặt hướng mô hình',
    }[stage] ??
    'Đang chuẩn bị xử lý';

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
      _submitting = false,
      _viewerOpened = false;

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
              ScanApi(address, localOnly: true, requiredMode: 'real'),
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
        request?.scan?.canDownloadModel == true &&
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
              ? 'Đã kết nối backend dựng thật và lưu địa chỉ PC.'
              : 'Đã kết nối backend dựng thật. Worker chưa chạy; video sẽ chờ trong hàng đợi.',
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
        _viewerOpened = false;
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
        _viewerOpened = false;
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
          _viewerOpened = false;
        });
      }
    }
  }

  Future<void> _receiveExisting() async {
    final video = _video;
    if (video == null || _submitting) return;
    setState(() => _submitting = true);
    try {
      if (transfer.request != null) await transfer.clearCurrent();
      if (!mounted) return;
      setState(() {
        _saved = null;
        _saveAttempt = null;
        _viewerOpened = false;
        _error = null;
      });
      await transfer.receiveExistingVideo(
        video.path,
        _name.text,
        displayName: video.displayName,
        durationMilliseconds: video.durationMilliseconds,
      );
    } catch (_) {
      if (mounted) {
        setState(
          () => _error = 'Chưa khôi phục được phiên trên PC. Kiểm tra kết nối và dung lượng rồi thử lại.',
        );
      }
    } finally {
      if (mounted) setState(() => _submitting = false);
    }
  }

  Future<void> _openModel() async {
    await Navigator.push<void>(
      context,
      MaterialPageRoute(
        builder: (_) =>
            LibraryViewerScreen(model: _saved!, store: widget.library),
      ),
    );
    if (mounted) setState(() => _viewerOpened = true);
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
        appBar: AppBar(title: const Text('Dựng 3D từ video · PC LAN')),
        body: SafeArea(
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: [
              Text(
                scan?.isMock == true
                    ? 'MOCK — phiên kiểm thử cũ, không phải kết quả scan 3D. Chọn Nhận kết quả video đã gửi để tìm phiên dựng thật.'
                    : 'PC dựng hình từ video bằng CPU. Chất lượng phụ thuộc độ rõ, vùng chồng lấp và góc quay; không dùng GLB mẫu khi dựng lỗi.',
                style: const TextStyle(fontWeight: FontWeight.bold),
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
                child: const Text('Gửi video để dựng 3D'),
              ),
              OutlinedButton(
                onPressed:
                    busy || pending || !transfer.configured || _video == null
                    ? null
                    : _receiveExisting,
                child: const Text('Nhận kết quả video đã gửi'),
              ),
              if (scan != null) ...[
                SelectableText('Job: ${scan.id}'),
                Text(switch (scan.status) {
                  ScanStatus.queued => 'Đang chờ worker trên PC',
                  ScanStatus.processing =>
                    scan.awaitingViewer
                        ? 'GLB đã dựng · chờ bạn mở và đánh giá'
                        : 'PC đang xử lý: ${videoStageLabel(scan.stage)}',
                  ScanStatus.completed =>
                    scan.isMock
                        ? 'Job MOCK cũ · GLB mẫu, không phải scan'
                        : 'Đã mở và nghiệm thu mô hình trên điện thoại',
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
                const Text('Đang tải GLB về điện thoại'),
                LinearProgressIndicator(value: transfer.downloadProgress),
                if (transfer.downloadProgress != null)
                  Text(
                    '${(transfer.downloadProgress! * 100).toStringAsFixed(0)}% tải xuống',
                  ),
              ],
              if (scan?.status == ScanStatus.queued ||
                  (scan?.status == ScanStatus.processing &&
                      scan?.awaitingViewer != true))
                const LinearProgressIndicator(),
              if (busy) const LinearProgressIndicator(),
              if (_saving) const Text('Đang lưu GLB vào thư viện…'),
              if (_error != null) Text(_error!),
              if (transfer.message != null) Text(transfer.message!),
              if (request != null &&
                  transfer.phase == TransferPhase.paused &&
                  transfer.retryable)
                OutlinedButton(
                  onPressed: busy ? null : transfer.retry,
                  child: const Text('Kết nối lại job hiện tại'),
                ),
              if (scan?.canDownloadModel == true && request?.modelFile == null)
                OutlinedButton(
                  onPressed: busy ? null : transfer.download,
                  child: const Text('Tải lại GLB'),
                ),
              if (request?.modelFile != null && _saved == null)
                OutlinedButton(
                  onPressed: busy ? null : _saveToLibrary,
                  child: const Text('Thử lưu vào thư viện'),
                ),
              if (_saved != null) ...[
                Text(
                  scan?.isMock == true
                      ? 'Đã lưu GLB mẫu MOCK cũ.'
                      : 'Đã lưu GLB vào thư viện. Có thể xem khi tắt Internet.',
                ),
                FilledButton(
                  onPressed: _openModel,
                  child: Text(
                    scan?.isMock == true
                        ? 'Mở GLB mẫu MOCK cũ'
                        : 'Mở mô hình 3D',
                  ),
                ),
                if (scan?.awaitingViewer == true && _viewerOpened) ...[
                  const Text(
                    'Sau khi xem, xác nhận đúng tình trạng mô hình. Mở được chưa có nghĩa hình dạng đã đạt.',
                  ),
                  FilledButton(
                    onPressed: busy
                        ? null
                        : () => transfer.reviewCurrent(
                            loaded: true,
                            accepted: true,
                          ),
                    child: const Text('Đã mở được và chấp nhận mô hình'),
                  ),
                  OutlinedButton(
                    onPressed: busy
                        ? null
                        : () => transfer.reviewCurrent(
                            loaded: true,
                            accepted: false,
                          ),
                    child: const Text('Đã mở nhưng hình chưa đạt'),
                  ),
                  TextButton(
                    onPressed: busy
                        ? null
                        : () => transfer.reviewCurrent(
                            loaded: false,
                            accepted: false,
                          ),
                    child: const Text('Không mở được mô hình'),
                  ),
                ],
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
