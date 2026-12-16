import 'dart:io';

import 'package:crypto/crypto.dart';
import 'package:exif/exif.dart';
import 'package:flutter/foundation.dart';

import '../models/photo_batch.dart';

/// Read-only camera hints. Only these allowlisted fields leave the isolate.
class PhotoCameraInfo {
  const PhotoCameraInfo({
    this.make,
    this.model,
    this.focalMm,
    this.equivalentMm,
  });
  final String? make;
  final String? model;
  final double? focalMm;
  final double? equivalentMm;

  String? get camera {
    if (model == null) return make;
    if (make == null || model!.toLowerCase().startsWith(make!.toLowerCase())) {
      return model;
    }
    return '$make $model';
  }

  bool get available =>
      camera != null || focalMm != null || equivalentMm != null;

  Map<String, Object?> toJson() => {
    'make': make,
    'model': model,
    'focalMm': focalMm,
    'equivalentMm': equivalentMm,
  };

  static Future<PhotoCameraInfo> inspect(ScanPhoto photo) async {
    final data = await compute(_inspectCamera, {
      'path': photo.path,
      'bytes': photo.bytes,
      'sha256': photo.sha256,
    });
    return PhotoCameraInfo(
      make: data['make'] as String?,
      model: data['model'] as String?,
      focalMm: data['focalMm'] as double?,
      equivalentMm: data['equivalentMm'] as double?,
    );
  }
}

Future<Map<String, Object?>> _inspectCamera(Map<String, Object> input) async {
  final file = File(input['path'] as String);
  final length = await file.length();
  if (length != input['bytes'] ||
      length == 0 ||
      length > PhotoLimits.maxFileBytes) {
    throw const FormatException('Photo has changed or exceeds size limits');
  }
  final bytes = await file.readAsBytes();
  if (sha256.convert(bytes).toString() != input['sha256']) {
    throw const FormatException('Photo checksum changed');
  }
  final tags = await readExifFromBytes(bytes, details: false);
  String? label(String name) {
    final value = tags[name]?.printable
        .replaceAll(RegExp(r'[\x00-\x1f\x7f]'), '')
        .trim();
    return value == null || value.isEmpty
        ? null
        : value.substring(0, value.length.clamp(0, 80));
  }

  double? number(String name) {
    final values = tags[name]?.values.toList();
    if (values == null || values.isEmpty) return null;
    final value = values.first;
    final result = value is Ratio
        ? value.toDouble()
        : value is num
        ? value.toDouble()
        : null;
    return result != null && result.isFinite && result > 0 && result <= 2000
        ? result
        : null;
  }

  return {
    'make': label('Image Make'),
    'model': label('Image Model'),
    'focalMm': number('EXIF FocalLength'),
    'equivalentMm': number('EXIF FocalLengthIn35mmFilm'),
  };
}
