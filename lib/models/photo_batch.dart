enum PhotoSource { gallery, camera }

abstract final class PhotoLimits {
  static const minPhotos = 8;
  static const maxPhotos = 9;
  // Preserve old drafts/history; new manual submissions are limited to nine.
  static const maxStoredPhotos = 150;
  static const maxFileBytes = 50 * 1024 * 1024;
}

class ScanPhoto {
  const ScanPhoto({
    required this.id,
    required this.path,
    required this.originalName,
    required this.source,
    required this.sha256,
    required this.width,
    required this.height,
    required this.bytes,
    required this.addedAt,
  });

  final String id;
  final String path;
  final String originalName;
  final PhotoSource source;
  final String sha256;
  final int width;
  final int height;
  final int bytes;
  final DateTime addedAt;

  String get fileName => Uri.file(path).pathSegments.last;

  Map<String, Object?> toJson() => {
    'id': id,
    'fileName': fileName,
    'originalName': originalName,
    'source': source.name,
    'sha256': sha256,
    'width': width,
    'height': height,
    'bytes': bytes,
    'addedAt': addedAt.toIso8601String(),
  };

  factory ScanPhoto.fromJson(Map<String, dynamic> json, String photoDirectory) {
    final name = json['fileName'] as String;
    if (!RegExp(r'^photo_[0-9a-z_]+\.(jpg|png)$').hasMatch(name)) {
      throw const FormatException('Tên tệp ảnh đã lưu không hợp lệ.');
    }
    final photo = ScanPhoto(
      id: json['id'] as String,
      path: '$photoDirectory/$name',
      originalName: json['originalName'] as String,
      source: PhotoSource.values.byName(json['source'] as String),
      sha256: json['sha256'] as String,
      width: json['width'] as int,
      height: json['height'] as int,
      bytes: json['bytes'] as int,
      addedAt: DateTime.parse(json['addedAt'] as String),
    );
    if (photo.width <= 0 ||
        photo.height <= 0 ||
        photo.bytes <= 0 ||
        !RegExp(r'^[a-f0-9]{64}$').hasMatch(photo.sha256)) {
      throw const FormatException('Thông tin ảnh đã lưu không hợp lệ.');
    }
    return photo;
  }
}

class PhotoBatch {
  PhotoBatch({
    required this.id,
    required this.createdAt,
    required List<ScanPhoto> photos,
  }) : photos = List.unmodifiable(photos);

  factory PhotoBatch.empty() {
    final now = DateTime.now();
    return PhotoBatch(
      id: 'batch_${now.microsecondsSinceEpoch}',
      createdAt: now,
      photos: const [],
    );
  }

  final String id;
  final DateTime createdAt;
  final List<ScanPhoto> photos;

  bool get meetsMinimumCount =>
      photos.length >= PhotoLimits.minPhotos &&
      photos.length <= PhotoLimits.maxPhotos;

  PhotoBatch withPhotos(List<ScanPhoto> photos) =>
      PhotoBatch(id: id, createdAt: createdAt, photos: photos);

  Map<String, Object?> toJson() => {
    'version': 1,
    'id': id,
    'createdAt': createdAt.toIso8601String(),
    'photos': photos.map((photo) => photo.toJson()).toList(),
  };

  factory PhotoBatch.fromJson(
    Map<String, dynamic> json,
    String photoDirectory,
  ) {
    if (json['version'] != 1) {
      throw const FormatException('Phiên bản bộ ảnh không được hỗ trợ.');
    }
    final photos = (json['photos'] as List)
        .map(
          (photo) => ScanPhoto.fromJson(
            Map<String, dynamic>.from(photo as Map),
            photoDirectory,
          ),
        )
        .toList();
    if (photos.length > PhotoLimits.maxStoredPhotos ||
        photos.map((p) => p.id).toSet().length != photos.length) {
      throw const FormatException('Danh sách ảnh đã lưu không hợp lệ.');
    }
    return PhotoBatch(
      id: json['id'] as String,
      createdAt: DateTime.parse(json['createdAt'] as String),
      photos: photos,
    );
  }
}

class PhotoCandidate {
  const PhotoCandidate({
    required this.path,
    required this.name,
    required this.source,
  });
  final String path;
  final String name;
  final PhotoSource source;
}

class PhotoInputException implements Exception {
  const PhotoInputException(this.message);
  final String message;
  @override
  String toString() => message;
}

class PhotoStorageException implements Exception {
  const PhotoStorageException(this.message);
  final String message;
  @override
  String toString() => message;
}

class PhotoRejection {
  const PhotoRejection(this.name, this.reason);
  final String name;
  final String reason;
}

class PhotoImportResult {
  const PhotoImportResult({required this.added, required this.rejected});
  final int added;
  final List<PhotoRejection> rejected;
}
