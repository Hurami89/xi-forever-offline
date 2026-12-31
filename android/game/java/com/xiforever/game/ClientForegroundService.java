package com.xiforever.game;

import android.app.Activity;
import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ServiceInfo;
import android.os.Build;
import android.os.IBinder;
import android.util.Log;
import android.widget.Toast;

import com.rubymatrix.xionanything.GameActivity;

import java.io.IOException;

/** One non-sticky foreground service in :game, owned by the live game activity. */
public final class ClientForegroundService extends Service {
    private static final String EXIT = "com.xiforever.game.EXIT";
    private static final String FOREGROUND = "com.xiforever.game.FOREGROUND";
    private static final String CHANNEL = "gameplay";
    private static GameActivity activity;
    private static GameSession session;
    private int notificationId;
    private static ClientForegroundService foreground;
    private static boolean paused;

    static String pauseLogin(GameActivity game) {
        return activity == game && session != null && session.world == GameSession.World.PHONE
                ? game.getIntent().getStringExtra(LocalWorld.PAUSE_LOGIN) : null;
    }

    static boolean autoPause(GameActivity game) {
        return activity == game && session != null && session.world == GameSession.World.PHONE
                && !session.background && game.getIntent().getBooleanExtra(LocalWorld.AUTO_PAUSE, false);
    }

    static void pauseChanged(GameActivity game, boolean value) {
        if (activity != game || session == null || paused == value)
            return;
        paused = value;
        if (paused && foreground == null) {
            start(game, true);
        } else if (!paused && !session.background) {
            game.stopService(new Intent(game, ClientForegroundService.class));
        } else if (foreground != null) {
            try {
                foreground.getSystemService(NotificationManager.class)
                        .notify(foreground.notificationId, foreground.notification());
            } catch (RuntimeException e) {
                Log.w("XIFO", "Could not update gameplay notification", e);
            }
        }
    }

    public static boolean attach(GameActivity game) {
        final GameSession claimed;
        try {
            claimed = GameSession.claim(game, game.getIntent());
        } catch (IOException e) {
            Log.w("XIFO", "Cannot claim game launch", e);
            return recover(game);
        }
        if (claimed == null)
            return recover(game);
        activity = game;
        session = claimed;
        paused = false;
        return true;
    }

    private static boolean recover(GameActivity game) {
        GameSession.cancelStaleNotifications(game);
        game.startActivity(new Intent(game, HubActivity.class).putExtra(GameSession.CLOSED, true)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP));
        game.finishAndRemoveTask();
        return false;
    }

    public static void promote(GameActivity game) {
        if (activity == game && session != null && session.background)
            start(game, false);
    }

    private static void start(GameActivity game, boolean forPause) {
        try {
            game.startForegroundService(session.identify(new Intent(game, ClientForegroundService.class)
                    .putExtra(FOREGROUND, true)));
        } catch (RuntimeException e) {
            if (forPause && (session == null || !session.background))
                Log.w("XIFO", "Could not start pause notification service", e);
            else
                showFailure(game, e);
        }
    }

    public static void detach(GameActivity game) {
        if (activity != game)
            return;
        // Leave the PID record in place until this process exits. Starting a replacement
        // while SDL is joining its game thread can attach to a dying process.
        activity = null;
        session = null;
        paused = false;
        game.stopService(new Intent(game, ClientForegroundService.class));
    }

    static void requestExit(Activity launcher, GameSession current) {
        try {
            launcher.startService(current.identify(new Intent(launcher, ClientForegroundService.class).setAction(EXIT)));
        } catch (RuntimeException e) {
            Log.w("XIFO", "Could not send the game an exit request", e);
            Toast.makeText(launcher, "Could not close the current game.", Toast.LENGTH_SHORT).show();
        }
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        boolean expectForeground = intent != null && intent.getBooleanExtra(FOREGROUND, false);
        if (activity == null || activity.isFinishing() || session == null) {
            finishCancelledStart(expectForeground, startId);
            return START_NOT_STICKY;
        }
        if (intent == null || !session.matches(intent)) {
            finishCancelledStart(expectForeground, startId);
            return START_NOT_STICKY;
        }
        if (EXIT.equals(intent.getAction())) {
            activity.closeOfflinePause();
            activity.finishAndRemoveTask();
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf(startId);
            return START_NOT_STICKY;
        }

        if (!session.background && !paused) {
            finishCancelledStart(expectForeground, startId);
            return START_NOT_STICKY;
        }
        try {
            promoteNow(session.world.notificationId, notification());
            notificationId = session.world.notificationId;
            foreground = this;
            activity.setBackgroundGameplay(session.background);
        } catch (RuntimeException e) {
            if (session.background)
                showFailure(activity, e);
            else
                Log.w("XIFO", "Could not promote pause notification service", e);
            stopSelf(startId);
        }
        return START_NOT_STICKY;
    }

    private void finishCancelledStart(boolean expectForeground, int startId) {
        // If startForegroundService() raced with a rapid pause refusal or exit, satisfy Android's
        // foreground-start contract briefly before stopping so the system never raises a crash.
        if (expectForeground && foreground == null) {
            try {
                promoteNow(GameSession.World.PHONE.notificationId, placeholderNotification());
                stopForeground(STOP_FOREGROUND_REMOVE);
            } catch (RuntimeException e) {
                Log.w("XIFO", "Cancelled foreground start cleanup failed", e);
            }
        }
        stopSelf(startId);
    }

    private void promoteNow(int id, Notification notification) {
        if (Build.VERSION.SDK_INT >= 34)
            startForeground(id, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_SPECIAL_USE);
        else
            startForeground(id, notification);
    }

    private void ensureChannel() {
        NotificationManager manager = getSystemService(NotificationManager.class);
        if (manager != null)
            manager.createNotificationChannel(new NotificationChannel(CHANNEL, "Gameplay", NotificationManager.IMPORTANCE_LOW));
    }

    private Notification placeholderNotification() {
        ensureChannel();
        return new Notification.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.ic_media_play)
                .setContentTitle("XIFO Hub")
                .setContentText("Closing gameplay session")
                .setOnlyAlertOnce(true)
                .build();
    }

    private Notification notification() {
        ensureChannel();
        // Cancel the previous action tokens when a replacement session posts its controls.
        int flags = PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_CANCEL_CURRENT;
        PendingIntent back = PendingIntent.getActivity(this, 0, session.returnIntent(this), flags);
        PendingIntent exit = PendingIntent.getService(this, 0,
                session.identify(new Intent(this, ClientForegroundService.class).setAction(EXIT)), flags);
        return new Notification.Builder(this, CHANNEL)
                .setSmallIcon(android.R.drawable.ic_media_play)
                .setContentTitle("XIFO Hub")
                .setContentText((paused ? "Gameplay paused · " : "Gameplay active · ") + session.world.label)
                .setContentIntent(back)
                .addAction(new Notification.Action.Builder(null, "Return to Game", back).build())
                .addAction(new Notification.Action.Builder(null, "Exit Game", exit).build())
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .build();
    }

    @Override
    public void onTaskRemoved(Intent rootIntent) {
        if (rootIntent != null && rootIntent.getComponent() != null
                && GameActivity.class.getName().equals(rootIntent.getComponent().getClassName())) {
            if (activity != null) {
                activity.closeOfflinePause();
                activity.finishAndRemoveTask();
            }
            stopForeground(STOP_FOREGROUND_REMOVE);
            stopSelf();
        }
    }

    @Override
    public void onDestroy() {
        if (foreground == this)
            foreground = null;
        if (notificationId != 0) {
            if (activity != null && !activity.isFinishing())
                activity.setBackgroundGameplay(false);
            stopForeground(STOP_FOREGROUND_REMOVE);
        }
        super.onDestroy();
    }

    private static void showFailure(Context context, RuntimeException problem) {
        Log.w("XIFO", "Could not start background gameplay service", problem);
        Toast.makeText(context, "Background gameplay could not start for this session.", Toast.LENGTH_LONG).show();
    }
}
