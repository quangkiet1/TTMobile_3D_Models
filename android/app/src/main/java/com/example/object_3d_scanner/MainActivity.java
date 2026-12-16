package com.example.object_3d_scanner;

import android.app.Activity;
import android.content.Intent;
import android.database.Cursor;
import android.net.Uri;
import android.provider.OpenableColumns;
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
    private static final long MAX_BYTES = 100L * 1024 * 1024;
    private MethodChannel.Result pending;
    private final ExecutorService io = Executors.newSingleThreadExecutor();

    @Override public void configureFlutterEngine(FlutterEngine engine) {
        super.configureFlutterEngine(engine);
        new MethodChannel(engine.getDartExecutor().getBinaryMessenger(), "object3d/model_files")
            .setMethodCallHandler((call, result) -> {
                if (!call.method.equals("pick")) { result.notImplemented(); return; }
                if (pending != null) { result.error("busy", "Đang chọn tệp.", null); return; }
                pending = result;
                Intent intent = new Intent(Intent.ACTION_OPEN_DOCUMENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                // Android providers often advertise GLB as application/octet-stream.
                intent.setType("*/*");
                intent.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"model/gltf-binary", "application/octet-stream"});
                try { startActivityForResult(intent, PICK_GLB); }
                catch (Exception error) { pending = null; result.error("picker", "Không mở được trình chọn tệp.", null); }
            });
    }

    @Override protected void onActivityResult(int request, int status, Intent data) {
        super.onActivityResult(request, status, data);
        if (request != PICK_GLB || pending == null) return;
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
                if (name == null || !name.toLowerCase(java.util.Locale.ROOT).endsWith(".glb"))
                    throw new Exception("Chỉ chấp nhận tệp .glb.");
                File cache = new File(getCacheDir(), "model_imports");
                if (!cache.isDirectory() && !cache.mkdirs()) throw new Exception("Không tạo được bộ nhớ tạm.");
                File[] stale = cache.listFiles();
                if (stale != null) for (File file : stale) file.delete();
                temporary = File.createTempFile("selected_", ".glb", cache);
                try (InputStream input = getContentResolver().openInputStream(uri);
                     FileOutputStream output = new FileOutputStream(temporary)) {
                    if (input == null) throw new Exception("Tệp không còn đọc được.");
                    byte[] buffer = new byte[64 * 1024];
                    long total = 0;
                    int count;
                    while ((count = input.read(buffer)) != -1) {
                        total += count;
                        if (total > MAX_BYTES) throw new Exception("Tệp vượt giới hạn 100 MiB.");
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
