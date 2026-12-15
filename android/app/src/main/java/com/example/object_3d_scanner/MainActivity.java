package com.example.object_3d_scanner;

import io.flutter.embedding.android.FlutterActivity;
import io.flutter.embedding.engine.FlutterEngine;
import io.flutter.plugin.common.MethodChannel;
import android.content.Intent;
import java.io.File;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.json.JSONObject;

public class MainActivity extends FlutterActivity {
    private static final String UNITY_ACTIVITY = "com.example.object3d.viewer.ScanUnityActivity";
    private final ExecutorService viewerChecks = Executors.newSingleThreadExecutor();
    private boolean openingViewer;

    @Override
    public void configureFlutterEngine(FlutterEngine engine) {
        super.configureFlutterEngine(engine);
        new MethodChannel(engine.getDartExecutor().getBinaryMessenger(), "object3d/unity_viewer")
                .setMethodCallHandler((call, result) -> {
                    Intent intent = new Intent().setClassName(this, UNITY_ACTIVITY);
                    if (call.method.equals("available")) {
                        result.success(intent.resolveActivity(getPackageManager()) != null);
                        return;
                    }
                    if (!call.method.equals("open")) { result.notImplemented(); return; }
                    if (openingViewer) { result.error("busy", "Viewer is opening", null); return; }
                    if (intent.resolveActivity(getPackageManager()) == null) {
                        result.error("unity_unavailable", "APK has no exported Unity runtime", null);
                        return;
                    }
                    String path = call.argument("path");
                    String scanId = call.argument("scanId");
                    String hash = call.argument("sha256");
                    String title = call.argument("title");
                    Boolean test = call.argument("isTestData");
                    Boolean flip = call.argument("flipUpright");
                    openingViewer = true;
                    viewerChecks.execute(() -> {
                        try {
                            File root = new File(getApplicationInfo().dataDir, "app_flutter");
                            File file = ViewerFile.verify(root, path, scanId, hash);
                            JSONObject request = new JSONObject();
                            request.put("path", file.getPath()); request.put("scanId", scanId);
                            request.put("sha256", hash); request.put("title", title);
                            request.put("isTestData", Boolean.TRUE.equals(test));
                            request.put("flipUpright", Boolean.TRUE.equals(flip));
                            intent.putExtra("viewerRequest", request.toString());
                            runOnUiThread(() -> {
                                openingViewer = false;
                                if (isFinishing() || isDestroyed()) {
                                    result.error("activity_closed", "Activity closed", null); return;
                                }
                                try { startActivity(intent); result.success(null); }
                                catch (Exception error) { result.error("unity_launch", "Cannot start Unity", null); }
                            });
                        } catch (Exception error) {
                            runOnUiThread(() -> {
                                openingViewer = false;
                                result.error("invalid_model", "GLB validation failed: " + error.getMessage(), null);
                            });
                        }
                    });
                });
    }

    @Override protected void onDestroy() {
        viewerChecks.shutdown();
        super.onDestroy();
    }
}
