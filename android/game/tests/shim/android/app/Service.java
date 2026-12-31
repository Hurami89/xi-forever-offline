package android.app;

import android.content.Intent;
import android.os.IBinder;

/* Captures the service's requests. Tests drive the subsequent Android callbacks. */
public abstract class Service extends Activity {
    public static final int START_NOT_STICKY = 2, STOP_FOREGROUND_REMOVE = 1;
    public Notification foreground;
    public int foregroundType, stops;

    public abstract IBinder onBind(Intent intent);
    public int onStartCommand(Intent intent, int flags, int startId) { return START_NOT_STICKY; }
    public void onTaskRemoved(Intent rootIntent) {}
    public void onDestroy() { super.onDestroy(); }
    public void startForeground(int id, Notification notification) { startForeground(id, notification, 0); }
    public void startForeground(int id, Notification notification, int type) {
        foreground = notification;
        foregroundType = type;
    }
    public void stopForeground(int flags) { foreground = null; }
    public void stopSelf(int startId) { stops++; }
}
