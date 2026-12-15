import 'dart:convert';
import 'dart:io';
import 'dart:math';
import 'dart:ui' as ui;

import 'package:crypto/crypto.dart' as crypto;
import 'package:flutter/foundation.dart';
import 'package:path_provider/path_provider.dart';

import '../../models/photo_batch.dart';

class PhotoDraftStore {
  PhotoDraftStore({Directory? rootDirectory}) : _root = rootDirectory;

  Directory? _root;
  String? restoreNotice;

  Future<Directory> _directory() async {
    final root = _root ??= Directory(
      '${(await getApplicationDocumentsDirectory()).path}/photo_draft',
    );
    await Directory('${root.path}/photos').create(recursive: true);
    return root;
  }

  Future<PhotoBatch> load() async {
    restoreNotice = null;
    final root = await _directory();
    var foundManifest = false;
    for (final name in ['draft.json', 'draft.json.bak', 'draft.json.tmp']) {
      final file = File('${root.path}/$name');
      if (!await file.exists()) continue;
      foundManifest = true;
      try {
        final json =
            jsonDecode(await file.readAsString()) as Map<String, dynamic>;
        final batch = PhotoBatch.fromJson(json, '${root.path}/photos');
        final available = <ScanPhoto>[];
        for (final photo in batch.photos) {
          if (await File(photo.path).exists() &&
              await File(photo.path).length() > 0) {
            available.add(photo);
          }
        }
        if (available.length != batch.photos.length) {
          restoreNotice =
              '${batch.photos.length - available.length} bản sao ảnh không còn trên thiết bị đã được bỏ khỏi bộ ảnh.';
        } else if (name != 'draft.json') {
          restoreNotice = 'Bộ ảnh đã được khôi phục từ bản lưu dự phòng.';
        }
        return batch.withPhotos(available);
      } on FormatException {
        continue;
      } on TypeError {
        continue;
      } on ArgumentError {
        continue;
      }
    }
    if (foundManifest) {
      throw const PhotoStorageException(
        'Không đọc được bộ ảnh đã lưu. Hãy thử mở lại ứng dụng; không có ảnh gốc nào bị xóa.',
      );
    }
    return PhotoBatch.empty();
  }

  Future<void> _save(PhotoBatch batch) async {
    final root = await _directory();
    final file = File('${root.path}/draft.json');
    final temporary = File('${file.path}.tmp');
    final backup = File('${file.path}.bak');
    try {
      await temporary.writeAsString(jsonEncode(batch.toJson()), flush: true);
      if (await file.exists()) {
        if (await backup.exists()) await backup.delete();
        await file.rename(backup.path);
      }
      await temporary.rename(file.path);
    } on FileSystemException {
      if (!await file.exists() && await backup.exists()) {
        await backup.copy(file.path);
      }
      throw const PhotoStorageException(
        'Không lưu được bộ ảnh. Hãy kiểm tra dung lượng trống và thử lại.',
      );
    }
  }

  Future<({int width, int height, int bytes, String extension, String hash})>
  _inspect(File file) async {
    try {
      final size = await file.length();
      if (size == 0) {
        throw const PhotoInputException('Ảnh rỗng hoặc chưa tải xong.');
      }
      if (size > PhotoLimits.maxFileBytes) {
        throw const PhotoInputException(
          'Ảnh lớn hơn 50 MiB. Hãy chọn ảnh nhỏ hơn.',
        );
      }
      final handle = await file.open();
      late List<int> header;
      try {
        header = await handle.read(8);
      } finally {
        await handle.close();
      }
      final jpeg =
          header.length >= 3 &&
          header[0] == 0xff &&
          header[1] == 0xd8 &&
          header[2] == 0xff;
      final png = listEquals(header, const [137, 80, 78, 71, 13, 10, 26, 10]);
      if (!jpeg && !png) {
        throw const PhotoInputException(
          'Chỉ hỗ trợ JPG/PNG. Hãy chuyển HEIC hoặc định dạng khác sang JPG trước.',
        );
      }
      final buffer = await ui.ImmutableBuffer.fromFilePath(file.path);
      ui.ImageDescriptor? descriptor;
      ui.Codec? codec;
      try {
        descriptor = await ui.ImageDescriptor.encoded(buffer);
        final width = descriptor.width;
        final height = descriptor.height;
        if (min(width, height) < 320) {
          throw const PhotoInputException(
            'Ảnh quá nhỏ: cạnh ngắn cần ít nhất 320 px.',
          );
        }
        if (width * height > 120000000) {
          throw const PhotoInputException(
            'Ảnh vượt quá 120 megapixel. Hãy giảm kích thước trước.',
          );
        }
        final scale = min(1.0, 512 / max(width, height));
        codec = await descriptor.instantiateCodec(
          targetWidth: max(1, (width * scale).round()),
          targetHeight: max(1, (height * scale).round()),
        );
        final frame = await codec.getNextFrame();
        frame.image.dispose();
        final hash = (await crypto.sha256.bind(file.openRead()).first)
            .toString();
        return (
          width: width,
          height: height,
          bytes: size,
          extension: jpeg ? 'jpg' : 'png',
          hash: hash,
        );
      } finally {
        codec?.dispose();
        descriptor?.dispose();
        buffer.dispose();
      }
    } on PhotoInputException {
      rethrow;
    } on Exception {
      throw const PhotoInputException(
        'Không đọc được ảnh hoặc ảnh đã hỏng. Hãy chọn lại bản gốc.',
      );
    }
  }

  Future<PhotoBatch> add(
    PhotoBatch batch,
    PhotoCandidate candidate, {
    String? replaceId,
  }) async {
    final replaceIndex = replaceId == null
        ? -1
        : batch.photos.indexWhere((photo) => photo.id == replaceId);
    if (replaceId != null && replaceIndex < 0) {
      throw const PhotoInputException(
        'Ảnh cần chụp lại không còn trong bộ ảnh.',
      );
    }
    if (replaceIndex < 0 && batch.photos.length >= PhotoLimits.maxPhotos) {
      throw const PhotoInputException('Mỗi bộ thủ công tối đa 9 ảnh.');
    }
    final metadata = await _inspect(File(candidate.path));
    if (batch.photos.any(
      (photo) => photo.sha256 == metadata.hash && photo.id != replaceId,
    )) {
      throw const PhotoInputException('Ảnh trùng hoàn toàn với một ảnh đã có.');
    }
    final root = await _directory();
    final id =
        '${DateTime.now().microsecondsSinceEpoch}_${Random.secure().nextInt(1 << 30).toRadixString(36)}';
    final destination = File(
      '${root.path}/photos/photo_$id.${metadata.extension}',
    );
    try {
      await File(candidate.path).copy(destination.path);
    } on FileSystemException {
      throw const PhotoStorageException(
        'Không sao chép được ảnh. Hãy kiểm tra dung lượng trống và thử lại.',
      );
    }
    final photo = ScanPhoto(
      id: id,
      path: destination.path,
      originalName: candidate.name,
      source: candidate.source,
      sha256: metadata.hash,
      width: metadata.width,
      height: metadata.height,
      bytes: metadata.bytes,
      addedAt: DateTime.now(),
    );
    final photos = [...batch.photos];
    if (replaceIndex >= 0) {
      photos[replaceIndex] = photo;
    } else {
      photos.add(photo);
    }
    final next = batch.withPhotos(photos);
    try {
      await _save(next);
    } catch (_) {
      await _deleteOwned(photo);
      rethrow;
    }
    if (replaceIndex >= 0) await _deleteOwned(batch.photos[replaceIndex]);
    return next;
  }

  Future<PhotoBatch> remove(PhotoBatch batch, String photoId) async {
    final index = batch.photos.indexWhere((photo) => photo.id == photoId);
    if (index < 0) return batch;
    final next = batch.withPhotos([...batch.photos]..removeAt(index));
    await _save(next);
    await _deleteOwned(batch.photos[index]);
    return next;
  }

  Future<PhotoBatch> clear(PhotoBatch batch) async {
    final next = PhotoBatch.empty();
    await _save(next);
    for (final photo in batch.photos) {
      await _deleteOwned(photo);
    }
    return next;
  }

  Future<void> _deleteOwned(ScanPhoto photo) async {
    final root = await _directory();
    final expected = File('${root.path}/photos/${photo.fileName}');
    if (File(photo.path).absolute.path != expected.absolute.path) return;
    try {
      if (await expected.exists()) await expected.delete();
    } on FileSystemException {
      debugPrint(
        'Không dọn được một bản sao ảnh trong vùng dữ liệu của ứng dụng.',
      );
    }
  }
}
