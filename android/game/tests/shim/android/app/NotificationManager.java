package android.app;

public final class NotificationManager {
    public static final int IMPORTANCE_LOW = 2;
    public static boolean allowed = true;

    public void createNotificationChannel(NotificationChannel channel) {
    }

    public boolean areNotificationsEnabled() {
        return allowed;
    }

    public void cancel(int id) {
    }
}
