class VideoInput {
  const VideoInput({
    required this.path,
    required this.bytes,
    required this.sha256,
  });
  static const maxBytes = 250 * 1024 * 1024;
  final String path;
  final int bytes;
  final String sha256;
  String get fileName => Uri.file(path).pathSegments.last;
  Map<String, Object> toJson() => {
    'fileName': fileName,
    'bytes': bytes,
    'sha256': sha256,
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
    return VideoInput(path: '$directory/$name', bytes: bytes, sha256: hash);
  }
}
