import '../library/library_store.dart';
import '../models/scan_job.dart';
import 'api/scan_api.dart';
import 'storage/scan_transfer_store.dart';

class ScanLibraryBridge {
  ScanLibraryBridge(this.library, this.transfers);
  final LibraryStore library;
  final ScanTransferStore transfers;

  Future<LibraryModel> save(ScanRequest request) async {
    final scan = request.scan;
    if (request.source != 'video' ||
        scan?.status != ScanStatus.completed ||
        request.modelFile == null ||
        scan!.model!.bytes > maxModelBytes) {
      throw const FormatException(
        'Chưa có GLB đã tải hợp lệ để lưu vào thư viện (tối đa 100 MiB).',
      );
    }
    for (final existing in await library.load()) {
      if (existing.sourceJobId == scan.id) {
        if (existing.mock != scan.isMock) {
          throw const FormatException('Nhãn MOCK không khớp.');
        }
        await library.verify(existing);
        return existing;
      }
    }
    final path = '${(await transfers.directory()).path}/${request.modelFile}';
    await checkDownloadedModel(path, scan.model!);
    return library.importFile(
      path,
      '${request.name}.glb',
      mock: scan.isMock,
      sourceJobId: scan.id,
    );
  }
}
