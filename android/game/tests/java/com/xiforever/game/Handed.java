package com.xiforever.game;

/* For the tests: what PLAY ON THIS PHONE handed to the Hub page's side (LocalWorld), taken as the page takes it. */
public final class Handed {
    private Handed() {
    }

    /* {address, account, password, key} of the sign-in that waits, or null: it is handed out once. */
    public static String[] take() {
        LocalWorld.SignIn s = LocalWorld.take();
        return s == null ? null : new String[] {s.host, s.login, s.password, s.pin};
    }
}
