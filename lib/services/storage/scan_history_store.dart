import 'dart:convert';
import 'dart:io';

import '../../models/scan_history.dart';

class HistorySnapshot {
  const HistorySnapshot(this.entries, this.unreadable);
  final List<ScanHistoryEntry> entries;
  final int unreadable;
}

class ScanHistoryStore {
  ScanHistoryStore({required this.rootProvider});
  final Future<Directory> Function() rootProvider;
  Future<void> _tail = Future.value();

  Future<Directory> _directory() async {
    final root = await rootProvider();
    return Directory('${root.path}/history').create(recursive: true);
  }

  Future<void> save(ScanHistoryEntry entry) {
    final result = _tail.then((_) async {
      // Validate before using the request ID as a filename.
      ScanHistoryEntry.fromJson(Map<String, dynamic>.from(entry.toJson()));
      final root = await _directory();
      final target = File('${root.path}/entry_${entry.requestId}.json');
      final temp = File('${target.path}.tmp');
      final backup = File('${target.path}.bak');
      await temp.writeAsString(jsonEncode(entry.toJson()), flush: true);
      if (await target.exists()) {
        if (await backup.exists()) await backup.delete();
        await target.rename(backup.path);
      }
      await temp.rename(target.path);
    });
    _tail = result.then<void>(
      (_) {},
      onError: (Object error, StackTrace stack) {},
    );
    return result;
  }

  Future<HistorySnapshot> load() async {
    await _tail;
    final root = await _directory();
    final ids = <String>{};
    final pattern = RegExp(r'^entry_([0-9a-f-]{36})\.json(?:\.(?:bak|tmp))?$');
    await for (final item in root.list()) {
      if (item is! File) continue;
      final match = pattern.firstMatch(item.uri.pathSegments.last);
      if (match != null) ids.add(match.group(1)!);
    }
    final entries = <ScanHistoryEntry>[];
    var unreadable = 0;
    for (final id in ids) {
      ScanHistoryEntry? entry;
      for (final suffix in ['', '.bak', '.tmp']) {
        try {
          final file = File('${root.path}/entry_$id.json$suffix');
          if (!await file.exists()) continue;
          entry = ScanHistoryEntry.fromJson(
            jsonDecode(await file.readAsString()) as Map<String, dynamic>,
          );
          if (entry.requestId != id) {
            throw const FormatException('Sai mã phiên.');
          }
          break;
        } on FormatException {
          entry = null;
        } on TypeError {
          entry = null;
        } on ArgumentError {
          entry = null;
        }
      }
      if (entry == null) {
        unreadable++;
      } else {
        entries.add(entry);
      }
    }
    entries.sort((a, b) => b.createdAt.compareTo(a.createdAt));
    return HistorySnapshot(List.unmodifiable(entries), unreadable);
  }
}
