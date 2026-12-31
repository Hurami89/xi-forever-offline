package android.os;

import java.util.ArrayDeque;
import java.util.Queue;

public final class Handler {
    private static final Queue<Runnable> delayed = new ArrayDeque<>();

    public Handler(Looper looper) {
    }

    public boolean postDelayed(Runnable action, long delayMillis) {
        delayed.add(action);
        return true;
    }

    public void removeCallbacks(Runnable action) {
        delayed.remove(action);
    }

    public static void runDelayed() {
        Runnable action = delayed.poll();
        if (action != null)
            action.run();
    }
}
