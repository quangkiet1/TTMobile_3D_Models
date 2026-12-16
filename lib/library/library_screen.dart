import 'dart:async';
import 'dart:io';

import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import 'library_store.dart';
import 'viewer_screen.dart';
import '../screens/video_scan_screen.dart';

class LibraryScreen extends StatefulWidget {
  const LibraryScreen({super.key, this.store});
  final LibraryStore? store;
  @override
  State<LibraryScreen> createState() => _LibraryScreenState();
}

class _LibraryScreenState extends State<LibraryScreen> {
  late final store = widget.store ?? LibraryStore();
  List<LibraryModel> _models = [];
  bool _busy = true;
  String? _error;
  static const picker = MethodChannel('object3d/model_files');

  @override
  void initState() {
    super.initState();
    unawaited(_load());
  }

  Future<void> _load() async {
    if (mounted) setState(() => _busy = true);
    try {
      final models = [await store.sample(), ...await store.load()];
      if (mounted) {
        setState(() {
          _models = models;
          _error = null;
        });
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => _error =
              'Không đọc được thư viện. Kiểm tra dung lượng và thử lại.',
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _showError(Object error) {
    if (!mounted) return;
    final message = error is FormatException
        ? error.message
        : error is PlatformException
        ? error.message ?? 'Không đọc được tệp đã chọn.'
        : 'Không mở hoặc lưu được tệp. Kiểm tra quyền truy cập và dung lượng.';
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(message)));
  }

  Future<void> _import() async {
    if (_busy) return;
    setState(() => _busy = true);
    String? temporary;
    try {
      final selected = await picker.invokeMapMethod<String, dynamic>('pick');
      if (selected == null) return;
      temporary = selected['path'] as String;
      final model = await store.importFile(
        temporary,
        selected['name'] as String,
      );
      await _load();
      if (mounted) await _open(model);
    } catch (error) {
      _showError(error);
    } finally {
      if (temporary != null) {
        try {
          await File(temporary).delete();
        } catch (_) {
          /* Cache may already be removed. */
        }
      }
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _open(LibraryModel model) => Navigator.push<void>(
    context,
    MaterialPageRoute(
      builder: (_) => LibraryViewerScreen(model: model, store: store),
    ),
  );

  Future<void> _edit(LibraryModel model, String action) async {
    if (_busy || model.sample) return;
    final input = TextEditingController(text: model.name);
    final form = GlobalKey<FormState>();
    try {
      final confirmed = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(action == 'rename' ? 'Đổi tên mô hình' : 'Xóa mô hình?'),
          content: action == 'rename'
              ? Form(
                  key: form,
                  child: TextFormField(
                    controller: input,
                    maxLength: 80,
                    autofocus: true,
                    decoration: const InputDecoration(labelText: 'Tên mô hình'),
                    validator: (value) => value == null || value.trim().isEmpty
                        ? 'Hãy nhập tên mô hình.'
                        : null,
                  ),
                )
              : Text('Xóa “${model.name}” khỏi thư viện ứng dụng?'),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(context, false),
              child: const Text('Hủy'),
            ),
            FilledButton(
              onPressed: () {
                if (action != 'rename' || form.currentState!.validate()) {
                  Navigator.pop(context, true);
                }
              },
              child: Text(action == 'rename' ? 'Lưu tên' : 'Xóa'),
            ),
          ],
        ),
      );
      if (confirmed != true || !mounted) return;
      setState(() => _busy = true);
      if (action == 'rename') {
        await store.rename(model, input.text);
      } else {
        await store.remove(model);
      }
      await _load();
    } catch (error) {
      _showError(error);
      await _load();
    } finally {
      await Future<void>.delayed(const Duration(milliseconds: 300));
      input.dispose();
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('Thư viện 3D'),
      actions: [
        IconButton(
          tooltip: 'Scan từ video (MOCK)',
          onPressed: _busy
              ? null
              : () async {
                  await Navigator.push<void>(
                    context,
                    MaterialPageRoute(
                      builder: (_) => VideoScanScreen(library: store),
                    ),
                  );
                  await _load();
                },
          icon: const Icon(Icons.video_camera_back_outlined),
        ),
        IconButton(
          tooltip: 'Tải lại thư viện',
          onPressed: _busy ? null : _load,
          icon: const Icon(Icons.refresh),
        ),
      ],
    ),
    floatingActionButton: FloatingActionButton.extended(
      onPressed: _busy ? null : _import,
      icon: const Icon(Icons.add),
      label: const Text('Nhập mô hình'),
    ),
    body: SafeArea(
      child: ListView(
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 110),
        children: [
          if (_busy) const LinearProgressIndicator(),
          if (_error != null) ...[
            Text(_error!),
            TextButton(onPressed: _load, child: const Text('Thử lại')),
          ],
          if (!_busy && _models.isEmpty)
            const Text('Thư viện chưa có mô hình. Nhập tệp .glb để bắt đầu.'),
          if (!_busy &&
              _error == null &&
              _models.isNotEmpty &&
              !_models.any((model) => !model.sample))
            const Padding(
              padding: EdgeInsets.only(bottom: 12),
              child: Text(
                'Bạn chưa nhập mô hình nào. Chọn “Nhập mô hình” để thêm tệp .glb.',
              ),
            ),
          for (final model in _models)
            Card(
              child: ListTile(
                leading: const Icon(Icons.view_in_ar_outlined),
                title: Text(
                  model.name,
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                ),
                subtitle: Text(
                  '${model.mock
                      ? 'MOCK · Cesium · CC BY 4.0 · Không phải scan'
                      : model.sample
                      ? 'Mẫu · Cesium · CC BY 4.0'
                      : 'Đã nhập · ${model.createdAt.toLocal().day}/${model.createdAt.toLocal().month}/${model.createdAt.toLocal().year}'} · ${modelSizeLabel(model.bytes)}',
                ),
                onTap: _busy ? null : () => _open(model),
                trailing: model.sample
                    ? const Icon(Icons.chevron_right)
                    : PopupMenuButton<String>(
                        enabled: !_busy,
                        tooltip: 'Tùy chọn ${model.name}',
                        onSelected: (action) => _edit(model, action),
                        itemBuilder: (_) => const [
                          PopupMenuItem(
                            value: 'rename',
                            child: Text('Đổi tên'),
                          ),
                          PopupMenuItem(
                            value: 'delete',
                            child: Text('Xóa mô hình'),
                          ),
                        ],
                      ),
              ),
            ),
        ],
      ),
    ),
  );
}
