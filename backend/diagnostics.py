"""Explain known reconstruction failures without exposing raw log paths."""
import json


def reconstruction_failure(report):
    error = report.get('error')
    if not isinstance(error, str):
        return None
    error = error.casefold()
    if any(marker in error for marker in (
        'no good initial image pair found', 'failed to create any sparse model',
        'no images with matches', 'no registered model', 'cameras registered',
    )):
        return {
            'code': 'INSUFFICIENT_OVERLAP',
            'message': 'Chưa ghép được đủ vị trí camera từ bộ ảnh nên chưa tạo được mô hình 3D. '
                       'Giữ vật thể cố định, chụp các góc gần nhau và chồng lấp nhiều; '
                       'tránh bề mặt bóng hoặc trơn. Ảnh gốc vẫn được giữ.',
        }
    return None


def saved_reconstruction_failure(folder):
    """Read-only diagnosis for older jobs with a generic failure message."""
    try:
        path = folder / 'work/report.json'
        if path.stat().st_size > 4 * 1024 * 1024:
            return None
        report = json.loads(path.read_text(encoding='utf-8'))
        return reconstruction_failure(report) if isinstance(report, dict) else None
    except (OSError, ValueError, TypeError):
        return None
