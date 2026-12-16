package com.example.object_3d_scanner;

import android.app.Activity;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;
import android.media.MediaMetadataRetriever;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import io.flutter.embedding.android.FlutterActivity;
import io.flutter.embedding.engine.FlutterEngine;
import io.flutter.plugin.common.MethodChannel;
import java.util.HashMap;

public class MainActivity extends FlutterActivity {
    private static final int PICK_GLB = 781;
    private static final int PICK_VIDEO = 782;
    private int pendingRequest = PICK_GLB;
    private static final long MAX_BYTES = 100L * 1024 * 1024;
    private MethodChannel.Result pending;
    private final ExecutorService io = Executors.newSingleThreadExecutor();

    @Override public void configureFlutterEngine(FlutterEngine engine) {
        super.configureFlutterEngine(engine);
        new MethodChannel(engine.getDartExecutor().getBinaryMessenger(), "object3d/model_files")
            .setMethodCallHandler((call, result) -> {
                if (call.method.equals("videoInfo")) {
                    String path = call.argument("path");
                    io.execute(() -> {
                        MediaMetadataRetriever reader = new MediaMetadataRetriever();
                        try {
                            File file = new File(path == null ? "" : path);
                            if (!file.isFile() || file.length() < 1 || file.length() > 250L * 1024 * 1024)
                                throw new Exception("Video không đọc được hoặc vượt 250 MiB.");
                            reader.setDataSource(file.getAbsolutePath());
                            long duration = Long.parseLong(reader.extractMetadata(MediaMetadataRetriever.METADATA_KEY_DURATION));
                            int width = Integer.parseInt(reader.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_WIDTH));
                            int height = Integer.parseInt(reader.extractMetadata(MediaMetadataRetriever.METADATA_KEY_VIDEO_HEIGHT));
                            if (duration < 1000 || duration > 60050 || Math.min(width, height) < 320 || (long) width * height > 3840L * 2160)
                                throw new Exception("Chọn video 1–60 giây, cạnh ngắn ít nhất 320 px, tối đa 4K.");
                            HashMap<String, Object> value = new HashMap<>();
                            value.put("durationMilliseconds", duration);
                            value.put("bytes", file.length());
                            runOnUiThread(() -> result.success(value));
                        } catch (Exception error) {
                            runOnUiThread(() -> result.error("video", "Không đọc được video hợp lệ (1–60 giây, tối đa 250 MiB và 4K).", null));
                        } finally {
                            try { reader.release(); } catch (Exception ignored) { /* Already released. */ }
                        }
                    });
                    return;
                }
                boolean video = call.method.equals("pickVideo");
                if (!video && !call.method.equals("pick")) { result.notImplemented(); return; }
                if (pending != null) { result.error("busy", "Đang chọn tệp.", null); return; }
                pending = result;
                pendingRequest = video ? PICK_VIDEO : PICK_GLB;
                Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                // Android providers often advertise GLB as application/octet-stream.
                intent.setType("*/*");
                intent.putExtra(Intent.EXTRA_MIME_TYPES, video
                    ? new String[]{"video/mp4", "video/quicktime", "video/webm", "video/x-matroska", "application/octet-stream"}
                    : new String[]{"model/gltf-binary", "application/octet-stream"});
                try { startActivityForResult(intent, pendingRequest); }
                catch (Exception error) { pending = null; result.error("picker", "Không mở được trình chọn tệp.", null); }
            });
    }

    @Override protected void onActivityResult(int request, int status, Intent data) {
        super.onActivityResult(request, status, data);
        if (request != pendingRequest || pending == null) return;
        boolean video = request == PICK_VIDEO;
        MethodChannel.Result result = pending;
        if (status != Activity.RESULT_OK || data == null || data.getData() == null) {
            pending = null;
            result.success(null);
            return;
        }
        Uri uri = data.getData();
        io.execute(() -> {
            File temporary = null;
            try {
                String name = null;
                try (Cursor cursor = getContentResolver().query(uri, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) {
                    if (cursor != null && cursor.moveToFirst()) name = cursor.getString(0);
                }
                String lower = name == null ? "" : name.toLowerCase(java.util.Locale.ROOT);
                if (video ? !(lower.endsWith(".mp4") || lower.endsWith(".mov") || lower.endsWith(".m4v") || lower.endsWith(".webm") || lower.endsWith(".mkv")) : !lower.endsWith(".glb"))
                    throw new Exception(video ? "Chọn một tệp video MP4/MOV/WebM/MKV." : "Chỉ chấp nhận tệp .glb.");
                File cache = new File(getCacheDir(), video ? "video_imports" : "model_imports");
                if (!cache.isDirectory() && !cache.mkdirs()) throw new Exception("Không tạo được bộ nhớ tạm.");
                File[] stale = cache.listFiles();
                if (stale != null) for (File file : stale) file.delete();
                temporary = File.createTempFile("selected_", video ? ".video" : ".glb", cache);
                try (InputStream input = getContentResolver().openInputStream(uri);
                     FileOutputStream output = new FileOutputStream(temporary)) {
                    if (input == null) throw new Exception("Tệp không còn đọc được.");
                    byte[] buffer = new byte[64 * 1024];
                    long total = 0;
                    int count;
                    while ((count = input.read(buffer)) != -1) {
                        total += count;
                        if (total > (video ? 250L * 1024 * 1024 : MAX_BYTES)) throw new Exception(video ? "Video vượt 250 MiB." : "Tệp vượt giới hạn 100 MiB.");
                        output.write(buffer, 0, count);
                    }
                }
                HashMap<String, Object> value = new HashMap<>();
                value.put("path", temporary.getAbsolutePath());
                value.put("name", name);
                runOnUiThread(() -> { pending = null; result.success(value); });
            } catch (Exception error) {
                if (temporary != null) temporary.delete();
                String message = error.getMessage();
                runOnUiThread(() -> { pending = null; result.error("import", message == null ? "Không đọc được tệp." : message, null); });
            }
        });
    }

    @Override protected void onDestroy() {
        if (pending != null) { pending.error("closed", "Đã đóng màn hình chọn tệp.", null); pending = null; }
        io.shutdown();
        super.onDestroy();
    }
}
