package android.app;

import android.content.Context;
import android.content.Intent;

public final class PendingIntent {
    public static final int FLAG_IMMUTABLE = 1, FLAG_CANCEL_CURRENT = 2;
    public final Intent intent;

    private PendingIntent(Intent intent) { this.intent = intent; }
    public static PendingIntent getActivity(Context context, int request, Intent intent, int flags) {
        return new PendingIntent(intent);
    }
    public static PendingIntent getService(Context context, int request, Intent intent, int flags) {
        return new PendingIntent(intent);
    }
}
