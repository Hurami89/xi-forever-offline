package com.xiforever.game;

import android.app.Activity;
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
import java.io.EOFException;
import java.io.File;
import java.io.FileNotFoundException;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.RandomAccessFile;
import java.io.UTFDataFormatException;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.file.Files;
import java.nio.file.StandardOpenOption;
import java.util.UUID;

/** One launch at a time, shared by the launcher and :game. The record carries no sign-in data. */
public final class GameSession {
    public enum World {
        HUB("The Hub"),
        OTHER("Other worlds"),
        PHONE("My world on this phone");

        final String label;

        World(String label) {
            this.label = label;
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

    static final int NOTIFICATION_ID = 4104;
    static final String TOKEN = "com.xiforever.game.SESSION";
    static final String RETURN = "com.xiforever.game.RETURN";
    public static final String CLOSED = "com.xiforever.game.CLOSED";
    private static final long LAUNCH_TIMEOUT_MS = 60_000;

    // Held by :game until process exit, including crashes and cached-process teardown.
    private static FileLock processLock;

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

    public static GameSession prepareLaunch(Activity activity, World world) {
        try {
            GameSession pending = reserve(activity, world);
            if (pending != null)
                return pending;
            blockNewGame(activity);
        } catch (IOException e) {
            Log.w("XIFO", "Cannot reserve game launch", e);
            Toast.makeText(activity, "Could not prepare the game.", Toast.LENGTH_SHORT).show();
        }
        return null;
    }

    public boolean canLaunch(Context context) {
        GameSession pending = current(context);
        return pending != null && pending.isStarting() && pending.token.equals(token);
    }

    static GameSession reserve(Context context, World world) throws IOException {
        return locked(context, new RecordOperation<GameSession>() {
            @Override
            public GameSession run(AtomicFile file) throws IOException {
                if (readCurrent(context, file) != null)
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
                GameSession pending = readCurrent(context, file);
                if (pending == null || pending.pid != 0 || !pending.token.equals(requested))
                    return null;
                GameSession active = new GameSession(pending.token, pending.world, pending.background,
                        pending.issuedAt, Process.myPid());
                FileLock owner = tryProcessLock(context);
                if (owner == null)
                    return null;
                try {
                    active.write(file);
                    processLock = owner;
                    return active;
                } finally {
                    if (processLock != owner)
                        owner.channel().close();
                }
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

    boolean sameLaunch(GameSession other) {
        return other != null && token.equals(other.token);
    }

    boolean isCurrentGame(Context context) {
        GameSession live = current(context);
        return sameLaunch(live) && !live.isStarting();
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

    public void abandonLaunch(Context context) {
        try {
            locked(context, new RecordOperation<Void>() {
                @Override
                public Void run(AtomicFile file) throws IOException {
                    GameSession pending = readCurrent(context, file);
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
                return readCurrent(context, file);
            }
        });
    }

    // Probe the process owner and read the record under the same record lock.
    private static GameSession readCurrent(Context context, AtomicFile file) throws IOException {
        boolean running = gameOwnsLock(context);
        final GameSession record;
        try {
            record = read(file);
        } catch (EOFException | UTFDataFormatException | IllegalArgumentException e) {
            if (running)
                throw new IOException("Invalid record for a running game", e);
            Log.w("XIFO", "Discarding an invalid game session record", e);
            file.delete();
            return null;
        }
        if (running) {
            if (record == null || record.isStarting())
                throw new IOException("A game is running without an active record");
            return record;
        }
        if (record != null) {
            long age = SystemClock.elapsedRealtime() - record.issuedAt;
            if (record.isStarting() && age >= 0 && age <= LAUNCH_TIMEOUT_MS)
                return record;
            file.delete();
        }
        return null;
    }

    private static boolean gameOwnsLock(Context context) throws IOException {
        // Closing a second descriptor for this file could release our own lock on POSIX.
        if (processLock != null)
            return true;
        FileLock probe = tryProcessLock(context);
        if (probe == null)
            return true;
        probe.channel().close();
        return false;
    }

    private static FileLock tryProcessLock(Context context) throws IOException {
        File file = new File(context.getNoBackupFilesDir(), "game-process.lock");
        FileChannel channel = FileChannel.open(file.toPath(), StandardOpenOption.CREATE, StandardOpenOption.WRITE);
        FileLock lock = null;
        try {
            lock = channel.tryLock();
            return lock;
        } finally {
            if (lock == null)
                channel.close();
        }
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
            String token = in.readUTF();
            if (!UUID.fromString(token).toString().equals(token))
                throw new IllegalArgumentException("Invalid launch token");
            World world = World.valueOf(in.readUTF());
            int background = in.readUnsignedByte();
            long issuedAt = in.readLong();
            int pid = in.readInt();
            if (background > 1 || issuedAt < 0 || pid < 0 || in.read() != -1)
                throw new IllegalArgumentException("Invalid game session fields");
            return new GameSession(token, world, background == 1, issuedAt, pid);
        } catch (FileNotFoundException e) {
            File base = file.getBaseFile();
            if (Files.notExists(base.toPath()) && Files.notExists(new File(base.getPath() + ".bak").toPath()))
                return null;
            throw e;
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
