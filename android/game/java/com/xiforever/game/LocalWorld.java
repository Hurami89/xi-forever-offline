package com.xiforever.game;

import android.app.Activity;
import android.content.Intent;

/*
 * The way from the phone's own world to the game. "My world on this phone" is UnNamedKiller's XIFO Server
 * (com.xifo.servercontrol), whose pages run a whole world on the phone. Its PLAY ON THIS PHONE hands over a
 * sign-in to that world here, and the Hub page starts the game with it exactly as it does for The Hub: the same
 * start line, the world's own key checked by the game before any password leaves.
 *
 * The sign-in is for this phone alone (an address that starts with 127.), is kept in memory only, and is used
 * once.
 */
public final class LocalWorld {
    /* XIFO Server's pages (android/game/xifoserver.py: PAGES). Named, not referred to: the Hub page stands alone. */
    static final String PAGES = "com.xifo.servercontrol.MainActivity";
    static final String PAUSE_LOGIN = "com.xiforever.game.PAUSE_LOGIN";
    static final String AUTO_PAUSE = "com.xiforever.game.AUTO_PAUSE";

    static String pauseLogin(GameSession.World world, String host, String login) {
        return world == GameSession.World.PHONE && "127.0.0.1".equals(host)
                && login != null && login.matches("[A-Za-z0-9]{3,16}") ? login : null;
    }

    static boolean autoPause(GameSession launch, String pauseLogin, boolean configured) {
        return launch != null && launch.world == GameSession.World.PHONE
                && !launch.background && pauseLogin != null && configured;
    }

    private static final long FRESH = 60000L * 1000000L;   // a minute, in nanoseconds

    static final class SignIn {
        final String host, login, password, pin;
        final long made = System.nanoTime();

        SignIn(String host, String login, String password, String pin) {
            this.host = host;
            this.login = login;
            this.password = password;
            this.pin = pin;
        }
    }

    private static SignIn waiting;

    private LocalWorld() {
    }

    /* Why this sign-in cannot be used, in words for the player, or null. */
    public static String problem(String host, String login, String password, String pin) {
        if (host == null || !host.matches("127(\\.(25[0-5]|2[0-4][0-9]|1[0-9][0-9]|[1-9]?[0-9])){3}"))
            return "The game can only be sent to a world on this phone.";
        if (login == null || !login.matches("[A-Za-z0-9]{3,16}"))
            return "An account name is 3 to 16 letters and numbers.";
        if (password == null || !password.matches("[A-Za-z0-9]{6,32}"))
            return "The sign-in for this phone's world is not usable.";
        if (!Pin.valid(pin))
            return "The world has not shown its key yet. Start it, wait a moment, then press PLAY again.";
        return null;
    }

    /*
     * Start the game in the world on this phone: the Hub page comes to the front and does it. Returns why it
     * cannot, or null when the Hub page has been asked.
     */
    public static String play(Activity from, String host, String login, String password, String pin) {
        String why = problem(host, login, password, pin);
        if (why != null)
            return why;
        synchronized (LocalWorld.class) {
            waiting = new SignIn(host, login, password, pin);
        }
        from.startActivity(new Intent(from, HubActivity.class)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP));
        return null;
    }

    /* The sign-in that waits, handed out once. Null when there is none, or it has waited longer than a minute. */
    static synchronized SignIn take() {
        SignIn found = waiting;
        waiting = null;
        return found != null && System.nanoTime() - found.made <= FRESH ? found : null;
    }
}
