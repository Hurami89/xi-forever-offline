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
    private GameActivity promotedGame;

    public static boolean attach(GameActivity game) {
        if (activity != null) {
            // A duplicate may share both the live game's task and SDL's static state.
            game.finish();
            return false;
        }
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
        return true;
    }

    private static boolean recover(GameActivity game) {
        try {
            game.startActivity(new Intent(game, HubActivity.class).putExtra(GameSession.CLOSED, true)
                    .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TOP
                            | Intent.FLAG_ACTIVITY_SINGLE_TOP));
        } catch (RuntimeException e) {
            Log.w("XIFO", "Could not reopen the Hub", e);
        } finally {
            // Finish this stale activity only. A valid launch may already be queued for its task.
            game.finish();
        }
        return false;
    }

    public static void promote(GameActivity game) {
        if (activity != game || session == null || !session.background)
            return;
        try {
            game.startForegroundService(session.identify(new Intent(game, ClientForegroundService.class)
                    .putExtra(FOREGROUND, true)));
        } catch (RuntimeException e) {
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
        game.stopService(new Intent(game, ClientForegroundService.class));
    }

    static boolean requestExit(Activity launcher, GameSession current) {
        if (!current.isCurrentGame(launcher))
            return false;
        try {
            launcher.startService(current.identify(new Intent(launcher, ClientForegroundService.class).setAction(EXIT)));
        } catch (RuntimeException e) {
            Log.w("XIFO", "Could not send the game an exit request", e);
            Toast.makeText(launcher, "Could not close the current game.", Toast.LENGTH_SHORT).show();
        }
        return true;
    }

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        boolean expectForeground = intent != null && intent.getBooleanExtra(FOREGROUND, false);
        GameActivity game = activity;
        if (game == null || intent == null || !session.matches(intent)) {
            if (promotedGame == null) {
                if (expectForeground)
                    promoteClosing();
                stopSelf(startId);
            }
            return START_NOT_STICKY;
        }

        if (EXIT.equals(intent.getAction())) {
            finishGame(game);
            return START_NOT_STICKY;
        }

        if (!expectForeground || !session.background || promotedGame == game)
            return START_NOT_STICKY;
        try {
            promoteNow(GameSession.NOTIFICATION_ID, game.isFinishing() ? placeholderNotification() : notification());
            promotedGame = game;
            if (!game.isFinishing())
                game.setBackgroundGameplay(true);
        } catch (RuntimeException e) {
            showFailure(game, e);
            stopSelf(startId);
        }
        return START_NOT_STICKY;
    }

    private static void finishGame(GameActivity game) {
        // GameActivity stops the service after SDL sends quit and waits for its native thread.
        if (!game.isFinishing())
            game.finishAndRemoveTask();
    }

    private void promoteClosing() {
        // Honour startForegroundService even if its activity has already gone away.
        try {
            promoteNow(GameSession.NOTIFICATION_ID, placeholderNotification());
            stopForeground(STOP_FOREGROUND_REMOVE);
        } catch (RuntimeException e) {
            Log.w("XIFO", "Cancelled foreground start cleanup failed", e);
        }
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
                .setContentText("Gameplay active \u00B7 " + session.world.label)
                .setContentIntent(back)
                .addAction(new Notification.Action.Builder(null, "Return to Game", back).build())
                .addAction(new Notification.Action.Builder(null, "Exit Game", exit).build())
                .setOngoing(true)
                .setOnlyAlertOnce(true)
                .build();
    }

    @Override
    public void onTaskRemoved(Intent rootIntent) {
        if (activity != null && rootIntent != null && rootIntent.getComponent() != null
                && GameActivity.class.getName().equals(rootIntent.getComponent().getClassName())
                && session.matches(rootIntent))
            finishGame(activity);
    }

    @Override
    public void onDestroy() {
        if (promotedGame != null) {
            if (activity == promotedGame && !activity.isFinishing())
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
