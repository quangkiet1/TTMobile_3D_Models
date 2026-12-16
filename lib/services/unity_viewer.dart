import 'package:flutter/services.dart';

import '../models/scan_history.dart';
import '../models/scan_job.dart';

/// Launch acknowledgement is not a renderer-ready acknowledgement.
class UnityViewer {
  static const channel = MethodChannel('object3d/unity_viewer');

  Future<bool> available() async {
    try {
      return await channel.invokeMethod<bool>('available') ?? false;
    } on MissingPluginException {
      return false;
    }
  }

  Future<void> open(ScanHistoryEntry entry, String verifiedPath) async {
    if (entry.status != HistoryStatus.completed ||
        entry.model == null ||
        entry.scanId == null ||
        !validScanId(entry.scanId!) ||
        entry.modelFile != 'model_${entry.scanId}.glb') {
      throw const FormatException('Phiên chưa có mô hình hợp lệ.');
    }
    await channel.invokeMethod<void>('open', {
      'path': verifiedPath,
      'scanId': entry.scanId,
      'sha256': entry.model!.sha256,
      'title': entry.source == meshySource ? aiModelLabel : entry.name,
      'isTestData': entry.isTestData,
      'flipUpright': entry.flipUpright,
    });
  }
}
