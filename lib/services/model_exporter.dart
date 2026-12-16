import 'dart:io';
import 'dart:ui';

import 'package:share_plus/share_plus.dart';

import '../models/scan_history.dart';
import '../models/scan_job.dart';
import 'api/scan_api.dart';

class ModelExporter {
  ModelExporter({Future<ShareResult> Function(ShareParams)? share})
    : _share = share ?? SharePlus.instance.share;
  final Future<ShareResult> Function(ShareParams) _share;

  Future<ShareResult> export(
    ScanHistoryEntry entry,
    String path, {
    Rect? origin,
  }) async {
    if (entry.status != HistoryStatus.completed ||
        entry.model == null ||
        entry.scanId == null ||
        !validScanId(entry.scanId!) ||
        entry.modelFile != 'model_${entry.scanId}.glb' ||
        File(path).uri.pathSegments.last != entry.modelFile) {
      throw const FormatException('Scan has no verified GLB to export');
    }
    await checkDownloadedModel(path, entry.model!);
    return _share(
      ShareParams(
        files: [XFile(path, mimeType: 'model/gltf-binary')],
        fileNameOverrides: [entry.modelFile!],
        title: entry.isTestData
            ? 'Xuất GLB đối chứng — ${entry.name}'
            : 'Xuất GLB — ${entry.name}',
        subject: entry.name,
        sharePositionOrigin: origin,
        mailToFallbackEnabled: false,
        downloadFallbackEnabled: false,
      ),
    );
  }
}
