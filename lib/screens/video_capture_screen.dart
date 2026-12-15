import 'dart:io';

import 'package:image_picker/image_picker.dart';
import 'package:material_ui/material_ui.dart';

import '../models/video_input.dart';
import '../services/scan_transfer_controller.dart';
import 'backend_settings_screen.dart';
import 'scan_transfer_screen.dart';

class VideoCaptureScreen extends StatefulWidget {
  const VideoCaptureScreen({super.key, required this.transfer, this.pickVideo});
  final ScanTransferController transfer;
  final Future<XFile?> Function(ImageSource source)? pickVideo;

  @override
  State<VideoCaptureScreen> createState() => _VideoCaptureScreenState();
}

class _VideoCaptureScreenState extends State<VideoCaptureScreen> {
  final _name = TextEditingController(text: 'Vật thể từ video');
  XFile? _video;
  int _bytes = 0;
  bool _picking = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _loadDraft();
  }

  Future<void> _loadDraft() async {
    setState(() {
      _picking = true;
    });
    try {
      final video = await widget.transfer.store.loadVideoDraft();
      if (mounted && video != null) {
        setState(() {
          _video = XFile(video.path, name: 'Video đã lưu');
          _bytes = video.bytes;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _error =
              'Không khôi phục được bản video đã lưu. Hãy chọn lại video gốc.';
        });
      }
    } finally {
      if (mounted) {
        setState(() {
          _picking = false;
        });
      }
    }
  }

  @override
  void dispose() {
    _name.dispose();
    super.dispose();
  }

  Future<void> _pick(ImageSource source) async {
    setState(() {
      _picking = true;
      _error = null;
    });
    try {
      final file =
          await (widget.pickVideo?.call(source) ??
              ImagePicker().pickVideo(
                source: source,
                maxDuration: const Duration(seconds: 60),
              ));
      if (file == null) return;
      final bytes = await File(file.path).length();
      if (bytes < 1 || bytes > VideoInput.maxBytes) {
        throw const FormatException(
          'Chọn một video không rỗng, tối đa 250 MiB.',
        );
      }
      final saved = await widget.transfer.store.saveVideoDraft(file.path);
      if (mounted) {
        setState(() {
          _video = XFile(saved.path, name: file.name);
          _bytes = saved.bytes;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _error = 'Không mở được video. Kiểm tra quyền Camera/thư viện và chọn clip tối đa 60 giây, 250 MiB.';
        });
      }
    } finally {
      if (mounted) {
        setState(() {
          _picking = false;
        });
      }
    }
  }

  Future<void> _submit() async {
    final transfer = widget.transfer;
    try {
      if (transfer.request != null && !transfer.hasPending && !transfer.busy) {
        await transfer.clearCurrent();
      }
      await transfer.startVideo(_video!.path, _name.text);
      if (mounted && transfer.request?.video != null) {
        await Navigator.of(context).pushReplacement(
          MaterialPageRoute<void>(
            builder: (_) => ScanTransferScreen(transfer: transfer),
          ),
        );
      }
    } catch (_) {
      if (mounted) {
        setState(() {
          _error =
              'Không lưu được phiên video. Kiểm tra dung lượng rồi thử lại.';
        });
      }
    }
  }

  @override
  Widget build(BuildContext context) => ListenableBuilder(
    listenable: widget.transfer,
    builder: (context, _) {
      final transfer = widget.transfer;
      final busy = _picking || transfer.busy;
      return Scaffold(
        appBar: AppBar(title: const Text('Tạo 3D từ một video')),
        body: SafeArea(
          child: ListView(
            padding: const EdgeInsets.all(20),
            children: [
              const Text(
                'Quay một lần quanh vật đứng yên',
                style: TextStyle(fontSize: 22),
              ),
              const SizedBox(height: 12),
              const Text(
                'Quay chậm khoảng 30–45 giây, tối đa 60 giây. Dùng camera 1×, 1080p; đi quanh vật, giữ vật trọn khung và ánh sáng ổn định. Không cầm xoay vật hoặc chỉ đứng tại chỗ xoay camera.',
              ),
              const SizedBox(height: 12),
              const Text(
                'Bạn chỉ quay một video. Máy chủ tự chọn 12–60 khung hình khác góc có phần chung để xử lý; giới hạn 9 ảnh áp dụng cho luồng ảnh thủ công. Không bảo đảm dựng được vật bóng/trơn hoặc phần bị che.',
              ),
              const SizedBox(height: 16),
              FilledButton.icon(
                onPressed: busy ? null : () => _pick(ImageSource.camera),
                icon: const Icon(Icons.videocam_outlined),
                label: const Text('Quay một video'),
              ),
              OutlinedButton.icon(
                onPressed: busy ? null : () => _pick(ImageSource.gallery),
                icon: const Icon(Icons.video_library_outlined),
                label: const Text('Chọn một video có sẵn'),
              ),
              if (_video != null) ...[
                const SizedBox(height: 12),
                Text(
                  'Đã chọn: ${_video!.name} · ${(_bytes / 1024 / 1024).toStringAsFixed(1)} MiB',
                ),
                const Text(
                  'Giới hạn thời lượng và khả năng giải mã được máy chủ kiểm tra trước khi dựng.',
                ),
                const SizedBox(height: 12),
                TextField(
                  controller: _name,
                  maxLength: 80,
                  enabled: !busy,
                  decoration: const InputDecoration(
                    labelText: 'Tên vật thể',
                    border: OutlineInputBorder(),
                  ),
                ),
                FilledButton(
                  onPressed:
                      busy ||
                          !transfer.configured ||
                          !transfer.storageReady ||
                          transfer.hasPending
                      ? null
                      : _submit,
                  child: const Text('Tải một video và dựng 3D'),
                ),
              ],
              if (busy) const LinearProgressIndicator(),
              if (_error != null) Text(_error!),
              if (transfer.message != null) Text(transfer.message!),
              const SizedBox(height: 12),
              OutlinedButton(
                onPressed: busy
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
            ],
          ),
        ),
      );
    },
  );
}
