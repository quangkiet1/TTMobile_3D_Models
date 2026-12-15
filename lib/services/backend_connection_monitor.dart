import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';

import '../models/scan_job.dart';
import 'api/scan_api.dart';

enum BackendConnectionState {
  unconfigured,
  checking,
  offline,
  ready,
  workerOffline,
}

class BackendConnectionMonitor extends ChangeNotifier {
  BackendConnectionMonitor({
    Future<bool> Function(String, CancelToken)? probe,
    this.interval = const Duration(seconds: 5),
  }) : _probe = probe ?? _check;

  final Future<bool> Function(String, CancelToken) _probe;
  final Duration interval;
  String address = '';
  BackendConnectionState state = BackendConnectionState.unconfigured;
  bool checking = false;
  bool _active = true;
  bool _disposed = false;
  int _generation = 0;
  Timer? _timer;
  CancelToken? _cancel;

  static Future<bool> _check(String address, CancelToken cancel) async {
    final api = ScanApi(address);
    api.client.options.connectTimeout = const Duration(seconds: 3);
    api.client.options.receiveTimeout = const Duration(seconds: 3);
    try {
      return await api.check(cancelToken: cancel);
    } finally {
      api.close();
    }
  }

  bool get reachable =>
      state == BackendConnectionState.ready ||
      state == BackendConnectionState.workerOffline;

  String get label => switch (state) {
    BackendConnectionState.unconfigured => 'Chưa có địa chỉ máy chủ',
    BackendConnectionState.checking => 'Đang tự kiểm tra kết nối…',
    BackendConnectionState.offline => 'Đang chờ kết nối tới máy tính',
    BackendConnectionState.ready => 'Đã kết nối máy chủ · Sẵn sàng dựng 3D',
    BackendConnectionState.workerOffline => 'Đã kết nối · Đang chờ bộ xử lý 3D',
  };

  void setAddress(String value) {
    final normalized = value.isEmpty ? '' : backendAddress(value);
    if (address == normalized && (checking || _timer != null)) return;
    _generation++;
    _timer?.cancel();
    _timer = null;
    _cancel?.cancel();
    _cancel = null;
    checking = false;
    address = normalized;
    state = address.isEmpty
        ? BackendConnectionState.unconfigured
        : BackendConnectionState.checking;
    if (!_disposed) notifyListeners();
    if (address.isNotEmpty && _active) unawaited(checkNow());
  }

  Future<void> checkNow() async {
    if (_disposed || !_active || checking || address.isEmpty) return;
    _timer?.cancel();
    _timer = null;
    final generation = _generation;
    final cancel = CancelToken();
    _cancel = cancel;
    checking = true;
    if (!_disposed) notifyListeners();
    try {
      final worker = await _probe(address, cancel);
      if (!_disposed && generation == _generation && _active) {
        state = worker
            ? BackendConnectionState.ready
            : BackendConnectionState.workerOffline;
      }
    } catch (_) {
      if (!_disposed && generation == _generation && _active) {
        state = BackendConnectionState.offline;
      }
    } finally {
      if (!_disposed && generation == _generation) {
        checking = false;
        _cancel = null;
        notifyListeners();
        if (_active) _timer = Timer(interval, checkNow);
      }
    }
  }

  void setForeground(bool active) {
    _active = active;
    if (!active) {
      _generation++;
      _cancel?.cancel();
      _cancel = null;
      _timer?.cancel();
      _timer = null;
      checking = false;
    } else if (address.isNotEmpty) {
      unawaited(checkNow());
    }
  }

  @override
  void dispose() {
    _disposed = true;
    _generation++;
    _timer?.cancel();
    _cancel?.cancel();
    super.dispose();
  }
}
