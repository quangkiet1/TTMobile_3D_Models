class VideoInput {
  const VideoInput({
    required this.path,
    required this.bytes,
    required this.sha256,
    this.displayName,
    this.durationMilliseconds,
  });
  static const maxBytes = 250 * 1024 * 1024;
  final String path;
  final int bytes;
  final String? displayName;
  final int? durationMilliseconds;
  final String sha256;
  String get fileName => Uri.file(path).pathSegments.last;
  Map<String, Object?> toJson() => {
    'fileName': fileName,
    'bytes': bytes,
    'sha256': sha256,
    'displayName': displayName,
    'durationMilliseconds': durationMilliseconds,
  };

  factory VideoInput.fromJson(Map<String, dynamic> json, String directory) {
    final name = json['fileName'] as String;
    final bytes = json['bytes'] as int;
    final hash = json['sha256'] as String;
    if (!RegExp(r'^video_[0-9a-f-]{36}\.video$').hasMatch(name) ||
        bytes < 1 ||
        bytes > maxBytes ||
        !RegExp(r'^[0-9a-f]{64}$').hasMatch(hash)) {
      throw const FormatException('Thông tin video đã lưu không hợp lệ.');
    }
    final duration = json['durationMilliseconds'] as int?;
    if (duration != null && (duration < 1000 || duration > 60050)) {
      throw const FormatException('Thời lượng video đã lưu không hợp lệ.');
    }
    return VideoInput(
      path: '$directory/$name',
      bytes: bytes,
      sha256: hash,
      displayName: json['displayName'] as String?,
      durationMilliseconds: duration,
    );
  }
}
