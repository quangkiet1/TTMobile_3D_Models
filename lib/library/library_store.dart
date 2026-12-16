import 'dart:convert';
import 'dart:io';
import 'dart:math';

import 'package:crypto/crypto.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';
import 'package:path_provider/path_provider.dart';

const maxModelBytes = 100 * 1024 * 1024;

String modelSizeLabel(int bytes) {
  if (bytes < 1024) return '$bytes B';
  if (bytes < 1024 * 1024) return '${(bytes / 1024).toStringAsFixed(1)} KiB';
  return '${(bytes / (1024 * 1024)).toStringAsFixed(1)} MiB';
}

class LibraryModel {
  const LibraryModel({
    required this.id,
    required this.name,
    required this.bytes,
    required this.sha256,
    required this.createdAt,
    required this.path,
    this.sample = false,
    this.mock = false,
    this.sourceJobId,
  });
  final String id, name, sha256, path;
  final int bytes;
  final DateTime createdAt;
  final bool sample;
  final bool mock;
  final String? sourceJobId;

  Map<String, Object?> toJson() => {
    'id': id,
    'name': name,
    'bytes': bytes,
    'sha256': sha256,
    'createdAt': createdAt.toIso8601String(),
    'mock': mock,
    'sourceJobId': sourceJobId,
  };
}

/// Validate the self-contained GLB before giving it to the offline renderer.
Future<Map<String, Object>> inspectGlb(String path) =>
    compute(_inspectGlb, path);

Map<String, Object> _inspectGlb(String path) {
  final file = File(path);
  final length = file.lengthSync();
  if (length < 28 || length > maxModelBytes) {
    throw const FormatException('GLB rỗng, bị cắt hoặc vượt 100 MiB.');
  }
  final data = file.readAsBytesSync();
  final header = ByteData.sublistView(data);
  if (header.getUint32(0, Endian.little) != 0x46546c67 ||
      header.getUint32(4, Endian.little) != 2 ||
      header.getUint32(8, Endian.little) != data.length) {
    throw const FormatException('Tệp không có header GLB 2.0 hợp lệ.');
  }
  Map<String, dynamic>? document;
  var offset = 12;
  var binBytes = -1;
  final types = <int>{};
  while (offset < data.length) {
    if (offset + 8 > data.length) {
      throw const FormatException('GLB thiếu dữ liệu.');
    }
    final count = header.getUint32(offset, Endian.little);
    final type = header.getUint32(offset + 4, Endian.little);
    if (count % 4 != 0 ||
        offset + 8 + count > data.length ||
        !types.add(type)) {
      throw const FormatException('Cấu trúc GLB bị hỏng.');
    }
    if (offset == 12 && type != 0x4e4f534a) {
      throw const FormatException('GLB thiếu JSON đầu tệp.');
    }
    if (type == 0x4e4f534a) {
      document = jsonDecode(
        utf8.decode(data.sublist(offset + 8, offset + 8 + count)),
      ) as Map<String, dynamic>;
    } else if (type == 0x004e4942) {
      binBytes = count;
    }
    offset += 8 + count;
  }
  if (document == null ||
      document['asset']?['version'] != '2.0' ||
      binBytes < 0) {
    throw const FormatException('GLB thiếu tài nguyên nhúng.');
  }
  final buffers = document['buffers'] as List?;
  if (buffers == null ||
      buffers.length != 1 ||
      buffers.first['uri'] != null ||
      buffers.first['byteLength'] is! int ||
      buffers.first['byteLength'] <= 0 ||
      buffers.first['byteLength'] > binBytes) {
    throw const FormatException('GLB cần chứa dữ liệu bên trong tệp.');
  }
  for (final image in document['images'] as List? ?? []) {
    if (image['uri'] != null) {
      throw const FormatException(
        'Hãy xuất GLB có texture nhúng để xem ngoại tuyến.',
      );
    }
  }
  const networkDecoders = {
    'KHR_draco_mesh_compression',
    'EXT_meshopt_compression',
    'KHR_texture_basisu',
  };
  if ((document['extensionsUsed'] as List? ?? []).any(
    networkDecoders.contains,
  )) {
    throw const FormatException(
      'Hãy xuất GLB không nén Draco, Meshopt hoặc KTX2 để xem ngoại tuyến.',
    );
  }
  final meshes = document['meshes'] as List? ?? [];
  if (!meshes.any((mesh) => (mesh['primitives'] as List? ?? []).isNotEmpty)) {
    throw const FormatException('GLB không có lưới 3D.');
  }
  return {'bytes': length, 'sha256': sha256.convert(data).toString()};
}

class LibraryStore {
  LibraryStore({this.documents});
  Directory? documents;

  Future<Directory> root() async {
    documents ??= await getApplicationDocumentsDirectory();
    return Directory('${documents!.path}/model_library_v1')
        .create(recursive: true);
  }

  Future<Directory> _entry(String id) async {
    if (!RegExp(r'^[a-f0-9]{32}$').hasMatch(id)) {
      throw const FormatException('Mã mô hình không hợp lệ.');
    }
    return Directory('${(await root()).path}/$id');
  }

  Future<List<LibraryModel>> load() async {
    final entries = <LibraryModel>[];
    await for (final entity in (await root()).list()) {
      if (entity is! Directory) continue;
      final id = entity.uri.pathSegments.where((part) => part.isNotEmpty).last;
      if (!RegExp(r'^[a-f0-9]{32}$').hasMatch(id)) continue;
      for (final suffix in ['', '.bak']) {
        try {
          final json = jsonDecode(
            await File('${entity.path}/info.json$suffix').readAsString(),
          ) as Map<String, dynamic>;
          final name = json['name'] as String;
          if (json['id'] != id ||
              name.trim().isEmpty ||
              name.length > 80 ||
              json['bytes'] is! int ||
              json['bytes'] > maxModelBytes ||
              !RegExp(r'^[a-f0-9]{64}$').hasMatch(json['sha256'] as String)) {
            continue;
          }
          entries.add(
            LibraryModel(
              id: id,
              name: json['mock'] == true && !name.startsWith('MOCK · ')
                  ? 'MOCK · $name'
                  : name,
              bytes: json['bytes'] as int,
              sha256: json['sha256'] as String,
              createdAt: DateTime.parse(json['createdAt'] as String),
              path: '${entity.path}/model.glb',
              mock: json['mock'] == true,
              sourceJobId: json['sourceJobId'] as String?,
            ),
          );
          break;
        } catch (_) {
          // A broken entry must not prevent the rest of the library from opening.
        }
      }
    }
    entries.sort((a, b) => b.createdAt.compareTo(a.createdAt));
    return entries;
  }

  Future<void> _save(LibraryModel model) async {
    final folder = await _entry(model.id);
    final target = File('${folder.path}/info.json');
    final temp = File('${target.path}.tmp');
    final backup = File('${target.path}.bak');
    await temp.writeAsString(jsonEncode(model.toJson()), flush: true);
    if (await target.exists()) {
      if (await backup.exists()) await backup.delete();
      await target.rename(backup.path);
    }
    await temp.rename(target.path);
  }

  Future<LibraryModel> importFile(
    String path,
    String name, {
    bool mock = false,
    String? sourceJobId,
  }) async {
    if (!name.toLowerCase().endsWith('.glb')) {
      throw const FormatException('Chỉ nhập tệp .glb.');
    }
    final source = File(path);
    if (await source.length() > maxModelBytes) {
      throw const FormatException('GLB tối đa 100 MiB.');
    }
    final random = Random.secure();
    final id = List.generate(
      16,
      (_) => random.nextInt(256).toRadixString(16).padLeft(2, '0'),
    ).join();
    final folder = await (await _entry(id)).create();
    try {
      final target = File('${folder.path}/model.glb');
      final writer = target.openWrite();
      var total = 0;
      try {
        await for (final chunk in source.openRead()) {
          total += chunk.length;
          if (total > maxModelBytes) {
            throw const FormatException('GLB tối đa 100 MiB.');
          }
          writer.add(chunk);
        }
        await writer.flush();
      } finally {
        await writer.close();
      }
      final metadata = await inspectGlb(target.path);
      var label = name
          .replaceAll(RegExp(r'[\x00-\x1f]'), '')
          .replaceAll(RegExp(r'\.glb$', caseSensitive: false), '')
          .trim();
      if (mock && !label.startsWith('MOCK · ')) label = 'MOCK · $label';
      final model = LibraryModel(
        id: id,
        name: label.isEmpty
            ? 'Mô hình'
            : label.substring(0, min(label.length, 80)),
        bytes: metadata['bytes'] as int,
        sha256: metadata['sha256'] as String,
        createdAt: DateTime.now().toUtc(),
        path: target.path,
        mock: mock,
        sourceJobId: sourceJobId,
      );
      await _save(model);
      return model;
    } catch (_) {
      await folder.delete(recursive: true);
      rethrow;
    }
  }

  Future<LibraryModel> sample() async {
    final data = await rootBundle.load('assets/models/Box.glb');
    final target = File('${(await root()).path}/sample_box.glb');
    await target.writeAsBytes(
      data.buffer.asUint8List(data.offsetInBytes, data.lengthInBytes),
      flush: true,
    );
    final meta = await inspectGlb(target.path);
    return LibraryModel(
      id: 'sample_box',
      name: 'Khối hộp · Cesium',
      bytes: meta['bytes'] as int,
      sha256: meta['sha256'] as String,
      createdAt: DateTime.utc(2026),
      path: target.path,
      sample: true,
    );
  }

  Future<void> verify(LibraryModel model) async {
    final metadata = await inspectGlb(model.path);
    if (metadata['sha256'] != model.sha256 ||
        metadata['bytes'] != model.bytes) {
      throw const FormatException('Tệp mô hình đã thay đổi hoặc bị hỏng.');
    }
  }

  Future<void> rename(LibraryModel model, String name) async {
    if (model.sample) {
      throw const FormatException('Mô hình mẫu được đóng gói sẵn.');
    }
    if (name.trim().isEmpty || name.trim().length > 80) {
      throw const FormatException('Tên cần từ 1–80 ký tự.');
    }
    final label = model.mock && !name.trim().startsWith('MOCK · ')
        ? 'MOCK · ${name.trim()}'
        : name.trim();
    await _save(
      LibraryModel(
        id: model.id,
        name: label.substring(0, min(label.length, 80)),
        bytes: model.bytes,
        sha256: model.sha256,
        createdAt: model.createdAt,
        path: model.path,
        mock: model.mock,
        sourceJobId: model.sourceJobId,
      ),
    );
  }

  Future<void> remove(LibraryModel model) async {
    if (model.sample) {
      throw const FormatException('Mô hình mẫu được đóng gói sẵn.');
    }
    final folder = await _entry(model.id);
    final deleted = Directory('${folder.path}.deleted');
    if (await folder.exists()) {
      if (await deleted.exists()) await deleted.delete(recursive: true);
      await folder.rename(deleted.path);
    }
    // A retry can finish cleanup after a previous deletion was interrupted.
    if (await deleted.exists()) await deleted.delete(recursive: true);
  }
}
