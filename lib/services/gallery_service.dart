import 'dart:io';

import 'package:image_picker/image_picker.dart';

import '../models/photo_batch.dart';
import 'storage/scan_transfer_store.dart';

class GalleryService {
  GalleryService({ImagePicker? picker}) : _picker = picker ?? ImagePicker();
  final ImagePicker _picker;
  bool recoveredVideoRestored = false;

  Future<List<PhotoCandidate>> pick({required int limit}) async {
    if (limit < 1) return [];
    if (limit == 1) {
      final file = await _picker.pickImage(
        source: ImageSource.gallery,
        requestFullMetadata: false,
      );
      return file == null ? [] : [_candidate(file)];
    }
    final files = await _picker.pickMultiImage(
      limit: limit,
      requestFullMetadata: false,
    );
    return files.map(_candidate).toList();
  }

  Future<List<PhotoCandidate>> recover() async {
    if (!Platform.isAndroid) return [];
    final response = await _picker.retrieveLostData();
    if (response.exception != null) throw response.exception!;
    if (response.type == RetrieveType.video) {
      final files = response.files ?? [];
      if (files.isNotEmpty) {
        await ScanTransferStore().saveVideoDraft(files.first.path);
        recoveredVideoRestored = true;
      }
      return [];
    }
    return (response.files ?? []).map(_candidate).toList();
  }

  PhotoCandidate _candidate(XFile file) => PhotoCandidate(
    path: file.path,
    name: file.name,
    source: PhotoSource.gallery,
  );
}
