package com.example.object_3d_scanner;

import android.app.Instrumentation;
import android.app.Activity;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.InputDevice;
import android.view.MotionEvent;

/** Standalone two-finger input test; never restarts the scanner target package. */
public final class ViewerGestureInstrumentation extends Instrumentation {
    private Bundle arguments;
    @Override public void onCreate(Bundle value) { super.onCreate(value); arguments = value; start(); }
    @Override public void onStart() {
        Bundle result = new Bundle();
        try {
            float width = Float.parseFloat(arguments.getString("width"));
            float height = Float.parseFloat(arguments.getString("height"));
            float start = Float.parseFloat(arguments.getString("start", "0.10"));
            float end = Float.parseFloat(arguments.getString("end", "0.25"));
            if (width < 100 || height < 100 || start <= 0 || end <= 0 || start > .4 || end > .4)
                throw new IllegalArgumentException("Invalid screen/gesture bounds");
            long down = SystemClock.uptimeMillis();
            send(down, MotionEvent.ACTION_DOWN, width, height, start, 1);
            send(down, MotionEvent.ACTION_POINTER_DOWN | (1 << MotionEvent.ACTION_POINTER_INDEX_SHIFT), width, height, start, 2);
            for (int step = 1; step <= 30; step++) {
                SystemClock.sleep(20);
                send(down, MotionEvent.ACTION_MOVE, width, height, start + (end - start) * step / 30, 2);
            }
            send(down, MotionEvent.ACTION_POINTER_UP | (1 << MotionEvent.ACTION_POINTER_INDEX_SHIFT), width, height, end, 2);
            send(down, MotionEvent.ACTION_UP, width, height, end, 1);
            result.putString("result", "two_pointer_events_injected");
            finish(Activity.RESULT_OK, result);
        } catch (Exception error) { result.putString("error", error.toString()); finish(Activity.RESULT_CANCELED, result); }
    }
    private void send(long down, int action, float width, float height, float spread, int count) {
        MotionEvent.PointerProperties[] properties = new MotionEvent.PointerProperties[count];
        MotionEvent.PointerCoords[] coordinates = new MotionEvent.PointerCoords[count];
        for (int i = 0; i < count; i++) {
            properties[i] = new MotionEvent.PointerProperties();
            properties[i].id = i; properties[i].toolType = MotionEvent.TOOL_TYPE_FINGER;
            coordinates[i] = new MotionEvent.PointerCoords();
            coordinates[i].x = width * (.5f + (i == 0 ? -spread : spread));
            coordinates[i].y = height * .70f;
            coordinates[i].pressure = 1; coordinates[i].size = .1f;
        }
        MotionEvent event = MotionEvent.obtain(down, SystemClock.uptimeMillis(), action, count,
                properties, coordinates, 0, 0, 1, 1, 0, 0, InputDevice.SOURCE_TOUCHSCREEN, 0);
        try { if (!getUiAutomation().injectInputEvent(event, true)) throw new IllegalStateException("Input injection refused"); }
        finally { event.recycle(); }
    }
}
