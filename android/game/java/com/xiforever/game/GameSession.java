package com.xiforever.game;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.NotificationManager;
import android.content.Context;
import android.content.Intent;
import android.os.Process;
import android.os.SystemClock;
import android.util.AtomicFile;
import android.util.Log;
import android.widget.Toast;

import com.rubymatrix.xionanything.GameActivity;

import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.nio.channels.FileLock;
import java.util.List;
import java.util.UUID;

/** One launch at a time, shared by the launcher and :game. The record carries no sign-in data. */
public final class GameSession {
    public enum World {
        HUB("The Hub", 4104),
        OTHER("Other worlds", 4104),
        PHONE("My world on this phone", 4103);

        final String label;
        final int notificationId;

        World(String label, int notificationId) {
            this.label = label;
            this.notificationId = notificationId;
        }

        private String key() {
            return "background_" + name();
        }

        boolean background(Context context) {
            return context.getSharedPreferences("gameplay", Context.MODE_PRIVATE).getBoolean(key(), false);
        }

        boolean setBackground(Context context, boolean enabled) {
            return context.getSharedPreferences("gameplay", Context.MODE_PRIVATE).edit()
                    .putBoolean(key(), enabled).commit();
        }
    }

    static final String TOKEN = "com.xiforever.game.SESSION";
    static final String RETURN = "com.xiforever.game.RETURN";
    public static final String CLOSED = "com.xiforever.game.CLOSED";
    private static final String AUTO_PAUSE_PHONE = "auto_pause_phone";
    private static final long LAUNCH_TIMEOUT_MS = 30_000;

    static boolean autoPausePhone(Context context) {
        return context.getSharedPreferences("gameplay", Context.MODE_PRIVATE).getBoolean(AUTO_PAUSE_PHONE, false);
    }

    static boolean setAutoPausePhone(Context context, boolean enabled) {
        return context.getSharedPreferences("gameplay", Context.MODE_PRIVATE).edit()
                .putBoolean(AUTO_PAUSE_PHONE, enabled).commit();
    }

    static void cancelStaleNotifications(Context context) {
        try {
            NotificationManager notifications = context.getSystemService(NotificationManager.class);
            if (notifications != null) {
                notifications.cancel(World.PHONE.notificationId);
                notifications.cancel(World.HUB.notificationId);
            }
        } catch (RuntimeException e) {
            Log.w("XIFO", "Could not clear stale gameplay notifications", e);
        }
    }

    private final String token;
    final World world;
    final boolean background;
    private final long issuedAt;
    private final int pid;

    private GameSession(String token, World world, boolean background, long issuedAt, int pid) {
        this.token = token;
        this.world = world;
        this.background = background;
        this.issuedAt = issuedAt;
        this.pid = pid;
    }

    static GameSession reserve(Context context, World world) throws IOException {
        return locked(context, new RecordOperation<GameSession>() {
            @Override
            public GameSession run(AtomicFile file) throws IOException {
                if (valid(context, read(file)) != null)
                    return null;
                GameSession pending = new GameSession(UUID.randomUUID().toString(), world, world.background(context),
                        SystemClock.elapsedRealtime(), 0);
                pending.write(file);
                return pending;
            }
        });
    }

    static GameSession claim(Context context, Intent intent) throws IOException {
        String requested = intent.getStringExtra(TOKEN);
        if (requested == null || RETURN.equals(intent.getAction()))
            return null;
        return locked(context, new RecordOperation<GameSession>() {
            @Override
            public GameSession run(AtomicFile file) throws IOException {
                GameSession pending = valid(context, read(file));
                if (pending == null || pending.pid != 0 || !pending.token.equals(requested))
                    return null;
                GameSession active = new GameSession(pending.token, pending.world, pending.background,
                        pending.issuedAt, Process.myPid());
                active.write(file);
                return active;
            }
        });
    }

    static GameSession current(Context context) {
        try {
            return checkedCurrent(context);
        } catch (IOException e) {
            Log.w("XIFO", "Cannot read gameplay session", e);
            return null;
        }
    }

    /** Use before issuing credentials or rotating a phone-world account password. */
    public static boolean blockNewGame(Activity activity) {
        try {
            GameSession current = checkedCurrent(activity);
            if (current == null)
                return false;
            if (current.pid != 0)
                activity.startActivity(current.returnIntent(activity));
            else
                Toast.makeText(activity, "The game is opening.", Toast.LENGTH_SHORT).show();
        } catch (IOException e) {
            Toast.makeText(activity, "Could not check the current game.", Toast.LENGTH_SHORT).show();
        }
        return true;
    }

    boolean isStarting() {
        return pid == 0;
    }

    boolean matches(Intent intent) {
        return token.equals(intent.getStringExtra(TOKEN));
    }

    Intent identify(Intent intent) {
        return intent.putExtra(TOKEN, token);
    }

    Intent returnIntent(Context context) {
        return identify(new Intent(context, GameActivity.class).setAction(RETURN)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_SINGLE_TOP));
    }

    void abandonLaunch(Context context) {
        try {
            locked(context, new RecordOperation<Void>() {
                @Override
                public Void run(AtomicFile file) throws IOException {
                    GameSession pending = read(file);
                    if (pending != null && pending.pid == 0 && token.equals(pending.token))
                        file.delete();
                    return null;
                }
            });
        } catch (IOException e) {
            Log.w("XIFO", "Cannot remove pending game launch", e);
        }
    }

    private static GameSession checkedCurrent(Context context) throws IOException {
        return locked(context, new RecordOperation<GameSession>() {
            @Override
            public GameSession run(AtomicFile file) throws IOException {
                GameSession record = read(file);
                GameSession live = valid(context, record);
                if (record != null && live == null)
                    file.delete();
                return live;
            }
        });
    }

    private static GameSession valid(Context context, GameSession record) {
        if (record == null)
            return null;
        long age = SystemClock.elapsedRealtime() - record.issuedAt;
        if (age < 0)
            return null;
        if (record.pid == 0)
            return age <= LAUNCH_TIMEOUT_MS ? record : null;
        ActivityManager manager = context.getSystemService(ActivityManager.class);
        List<ActivityManager.RunningAppProcessInfo> running = manager.getRunningAppProcesses();
        if (running == null)
            return record;
        for (ActivityManager.RunningAppProcessInfo process : running)
            if (process.pid == record.pid && process.uid == Process.myUid()
                    && (context.getPackageName() + ":game").equals(process.processName))
                return record;
        return null;
    }

    private interface RecordOperation<T> {
        T run(AtomicFile file) throws IOException;
    }

    // AtomicFile handles interrupted writes. Lock the read/modify/write sequence across processes as well.
    private static synchronized <T> T locked(Context context, RecordOperation<T> use) throws IOException {
        File dir = context.getNoBackupFilesDir();
        try (RandomAccessFile lockFile = new RandomAccessFile(new File(dir, "game-session.lock"), "rw");
             FileLock lock = lockFile.getChannel().lock()) {
            return use.run(new AtomicFile(new File(dir, "game-session.v1")));
        }
    }

    private static GameSession read(AtomicFile file) throws IOException {
        try (DataInputStream in = new DataInputStream(file.openRead())) {
            return new GameSession(in.readUTF(), World.valueOf(in.readUTF()), in.readBoolean(), in.readLong(),
                    in.readInt());
        } catch (FileNotFoundException e) {
            return null;
        } catch (IllegalArgumentException e) {
            throw new IOException("Invalid gameplay session", e);
        }
    }

    private void write(AtomicFile file) throws IOException {
        FileOutputStream raw = file.startWrite();
        try {
            DataOutputStream out = new DataOutputStream(raw);
            out.writeUTF(token);
            out.writeUTF(world.name());
            out.writeBoolean(background);
            out.writeLong(issuedAt);
            out.writeInt(pid);
            file.finishWrite(raw);
        } catch (IOException e) {
            file.failWrite(raw);
            throw e;
        }
    }
}
