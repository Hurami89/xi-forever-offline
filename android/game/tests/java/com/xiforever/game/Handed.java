package com.xiforever.game;

import android.app.Activity;
import android.content.Intent;

import java.io.IOException;
import java.lang.reflect.Field;
import java.nio.channels.FileLock;

/* For the tests: what PLAY ON THIS PHONE handed to the Hub page's side (LocalWorld), taken as the page takes it. */
public final class Handed {
    private Handed() {
    }

    /* {address, account, password, key} of the sign-in that waits, or null: it is handed out once. */
    public static String[] take() {
        LocalWorld.SignIn s = LocalWorld.take();
        if (s == null)
            return null;
        s.launch.abandonLaunch(new Activity());
        return new String[] {s.host, s.login, s.password, s.pin};
    }

    public static void startPhoneGame(Activity page) throws IOException {
        GameSession pending = GameSession.reserve(page, GameSession.World.PHONE);
        if (pending == null || GameSession.claim(page, pending.identify(new Intent())) == null)
            throw new AssertionError("the test game did not start");
    }

    public static void gameDied() throws Exception {
        Field field = GameSession.class.getDeclaredField("processLock");
        field.setAccessible(true);
        FileLock lock = (FileLock) field.get(null);
        if (lock != null) {
            lock.channel().close();
            field.set(null, null);
        }
    }
}
