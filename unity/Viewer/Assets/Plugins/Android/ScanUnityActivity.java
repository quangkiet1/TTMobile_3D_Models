package com.example.object3d.viewer;

import android.os.Bundle;
import android.util.Log;
import com.unity3d.player.UnityPlayerActivity;
import java.io.File;
import java.io.IOException;

/** Separate private process: Unity Quit cannot terminate the Flutter host. */
public final class ScanUnityActivity extends UnityPlayerActivity {
    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        if (getIntent().getStringExtra("viewerRequest") == null) finish();
    }
    public String getViewerRequest() { return getIntent().getStringExtra("viewerRequest"); }
    public String getViewerRoot() {
        // Match the canonical GLB path produced by the Flutter host's ViewerFile.
        // /data/data and /data/user/0 can name the same directory on Android.
        try { return new File(getApplicationInfo().dataDir, "app_flutter").getCanonicalPath(); }
        catch (IOException error) { throw new IllegalStateException("Cannot resolve app storage", error); }
    }
    public void reportViewerState(String state, String detail) {
        Log.i("Object3DUnity", state + " " + detail);
    }
    // UnityPlayerActivity.onDestroy() calls destroy() in Unity 6000.3.
    public void closeViewer() { runOnUiThread(this::finish); }
    @Override public void onUnityPlayerQuitted() { finish(); }
    @Override public void onUnityPlayerUnloaded() { closeViewer(); }
}
