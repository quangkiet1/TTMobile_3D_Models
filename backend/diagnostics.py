"""Explain known reconstruction failures without exposing raw log paths."""
import json


def reconstruction_failure(report):
    code = report.get('error_code')
    if code == 'FEATURE_MODEL_MISSING':
        return {'code': code, 'message': 'PC thiếu mô hình LightGlue được kiểm hash. Kiểm tra thư mục .tools/feature-models; video gốc vẫn được giữ.'}
    if code == 'RECONSTRUCTION_BUSY':
        return {'code': code, 'message': 'PC đang dựng một mô hình khác. Giữ một worker thật và thử lại sau; video gốc được giữ nguyên.'}
    if code in {'SFM_NO_MODEL', 'SFM_QUALITY_FAILED', 'SFM_INVALID_MODEL'}:
        return {'code': code, 'message': 'Chưa đạt chất lượng camera/điểm 3D nên đã dừng trước OpenMVS. Xem sparse_quality.json và log sparse trên PC; video gốc được giữ nguyên.'}
    if code in {'RECONSTRUCTION_LOW_MEMORY', 'RECONSTRUCTION_MEMORY_LIMIT', 'RECONSTRUCTION_TIMEOUT', 'RECONSTRUCTION_LOW_DISK', 'MODEL_TOO_LARGE'}:
        return {'code': code, 'message': 'Pipeline đã dừng vì giới hạn RAM, thời gian, dung lượng đĩa hoặc kích thước GLB. Xem báo cáo bước lỗi trên PC; đóng bớt ứng dụng hoặc giảm độ phân giải rồi thử phiên mới.'}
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
