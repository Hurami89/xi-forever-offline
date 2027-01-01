package com.xifo.servercontrol;

import android.content.Context;
import android.content.DialogInterface;
import android.content.SharedPreferences;
import android.text.InputFilter;
import android.text.InputType;
import android.util.TypedValue;
import android.view.View;
import android.widget.Button;
import android.widget.CompoundButton;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Switch;
import android.widget.TextView;

import com.xiforever.game.LocalWorld;

import org.json.JSONArray;
import org.json.JSONObject;

/**
 * (XIFO Hub) What ties UnNamedKiller's XIFO Server pages to the game in the same app. android/game/xifoserver.py adds
 * the few lines to MainActivity that call this.
 *
 * PLAY ON THIS PHONE, on the Server card: the game this app carries, in the world that runs on this phone. The
 * app signs in with an account of this world that the player names once. Each time it gives that account a new
 * password through the phone's own tools (xifo-ctl account-password, as the Players page does) and hands it to
 * the game with the world's key (LocalWorld), so no password is kept anywhere and none is typed. An account that
 * was in the world before is only used after its owner was told what that does to a PC's saved password.
 *
 * The Updates card's switch: released versions, the ones PC players have, or the newest work on GitHub.
 */
final class PlayHere {
    /** Where the game finds this phone's own world. The address "Only this phone" starts the world on, too. */
    static final String HOST = "127.0.0.1";
    /** The account PLAY signs in with, and the same name again once that account is known to be the player's. */
    static final String ACCOUNT = "play_account", READY = "play_account_ready";
    private static final String IMPORTED = "play_imported_players";
    static final String LETTERS = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789";

    private final MainActivity a;
    private final Button play;
    private final TextView note, account;
    private Switch newest;
    private TextView newestNote;
    private boolean busy, quiet;
    /** The address the running world gives the game for its zones (the status' zoneip): where the game must get to. */
    String zone = "";

    PlayHere(MainActivity activity, LinearLayout card) {
        a = activity;
        card.addView(a.space(14));
        play = a.button("PLAY ON THIS PHONE", true);
        play.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                start();
            }
        });
        card.addView(play);
        note = a.text("", 13, MainActivity.MUTED, false);
        note.setPadding(0, a.dp(6), 0, 0);
        card.addView(note);
        account = a.text("", 13, MainActivity.ACCENT, false);
        account.setPadding(0, a.dp(6), 0, a.dp(2));
        account.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                if (!busy && !a.importing) {
                    askAccount(false);
                }
            }
        });
        card.addView(account);
        update();
    }

    private SharedPreferences prefs() {
        return a.getSharedPreferences("xifo", Context.MODE_PRIVATE);
    }

    static boolean goodName(String login) {
        return login != null && login.matches("[A-Za-z0-9]{3,16}");
    }

    /** 16 letters and numbers: nothing the game's start line or the server's own rules would stumble over. */
    static String newPassword() {
        java.security.SecureRandom random = new java.security.SecureRandom();
        StringBuilder made = new StringBuilder();
        for (int i = 0; i < 16; i++) {
            made.append(LETTERS.charAt(random.nextInt(LETTERS.length())));
        }
        return made.toString();
    }

    /** Whether the game on this phone gets to that address with nothing switched on: the phone's own. */
    static boolean onThisPhone(String address) {
        return address != null && address.startsWith("127.");
    }

    /** Called whenever the server's state is shown again. */
    void update() {
        boolean running = "running".equals(a.state);
        String name = prefs().getString(ACCOUNT, "");
        play.setEnabled(running && !busy && !a.serverBusy && !a.updating && !a.importing);
        play.setAlpha(play.isEnabled() ? 1f : 0.4f);
        if (a.importing) {
            note.setText("Wait for the world import to finish.");
        } else if (busy) {
            note.setText("One moment\u2026");
        } else if (a.loading) {
            note.setText("The world is still loading its zones. PLAY lights up when it is ready, usually after a few "
                    + "minutes.");
        } else if (!running) {
            note.setText("Start the world, then play it on this phone. Without Wi-Fi, choose Only this phone "
                    + "under Players first.");
        } else if (onThisPhone(zone) || (zone.isEmpty() && "local".equals(a.addrModeNow))) {
            note.setText("Starts the game on this phone, in this world. No Wi-Fi needed.");
        } else {
            // the game is sent to the zones' address like any other player's
            note.setText("Starts the game on this phone, in this world. The world is running for other players too"
                    + (zone.isEmpty() ? "" : ", at " + zone) + ", and the game here goes the same way. If it cannot "
                    + "get in (no Wi-Fi, or an internet address your router does not send back), choose Only this "
                    + "phone under Players and restart the world.");
        }
        account.setText(name.isEmpty() ? "" : "Plays as " + name + " (tap to change)");
        account.setVisibility(name.isEmpty() ? View.GONE : View.VISIBLE);
    }

    private void start() {
        if (busy || a.importing) {
            return;
        }
        if (!"running".equals(a.state)) {
            a.toast(a.loading ? "The world is still loading. PLAY lights up when it is ready." : "Start the world first.");
            return;
        }
        if (!a.fingerprint.matches("SHA256:[A-Za-z0-9+/]{43}")) {
            a.toast("The world has not shown its key yet. Wait a moment, then press PLAY again.");
            a.refreshStatus();
            return;
        }
        String name = prefs().getString(ACCOUNT, "");
        if (goodName(name)) {
            signIn(name);
        } else {
            askAccount(true);
        }
    }

    // Import can replace the DB before failing or outlive this Activity. Persist
    // the reset before handing off to Termux, even if no result ever comes back.
    boolean beforeImport() {
        if (busy || a.importing) {
            a.toast("Wait for the current operation to finish before importing.");
            return false;
        }
        if (!prefs().edit().remove(ACCOUNT).remove(READY).putString(IMPORTED, "yes").commit()) {
            a.toast("Could not reset the selected account. Check free space before importing.");
            return false;
        }
        return true;
    }

    // The new world can have a different owner for the very same login.
    void imported(boolean hasPlayers) {
        prefs().edit().remove(ACCOUNT).remove(READY).putString(IMPORTED, hasPlayers ? "yes" : "").apply();
        update();
    }

    private boolean choosingAfterImport() {
        return "yes".equals(prefs().getString(IMPORTED, ""));
    }

    // ----- the account -----
    private void askAccount(final boolean thenPlay) {
        LinearLayout box = new LinearLayout(a);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(a.dp(22), a.dp(8), a.dp(22), 0);
        box.addView(a.text(choosingAfterImport()
                ? "Enter the account name shown under Players for the character you brought over. "
                + "A new account starts without your characters or squad."
                : "The account you play with on this phone. If this world has no account of that name, "
                + "it is made when you play.", 14, MainActivity.MUTED, false));
        box.addView(a.space(10));
        final EditText name = a.edit("3-16 letters and numbers", InputType.TYPE_CLASS_TEXT);
        name.setSingleLine(true);
        name.setFilters(new InputFilter[] { new InputFilter.LengthFilter(16) });
        String now = prefs().getString(ACCOUNT, "");
        name.setText(now.isEmpty() && !choosingAfterImport() ? "player" : now);
        box.addView(name);
        box.addView(a.space(8));
        box.addView(a.text("The app gives this account a new password each time you play here, so nothing has to "
                + "be typed.", 12, MainActivity.MUTED, false));
        a.styled(a.dialog()
                .setTitle("Your account on this phone")
                .setView(box)
                .setNegativeButton("Cancel", null)
                .setPositiveButton(thenPlay ? "Play" : "Save", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        String login = name.getText().toString().trim();
                        a.hideKeyboard();
                        if (!goodName(login)) {
                            a.toast("An account name is 3 to 16 letters and numbers.");
                            return;
                        }
                        choose(login, thenPlay);
                    }
                })
                .show());
    }

    /** The name is kept at once when the account is this player's already; else the world is asked who has it. */
    private void choose(final String login, final boolean thenPlay) {
        if (a.importing) return;
        if (login.equalsIgnoreCase(prefs().getString(READY, ""))) {
            keep(login, true, thenPlay);
            return;
        }
        busy = true;
        update();
        a.ctl(new MainActivity.Done() {
            public void run(MainActivity.Result r) {
                if (a.isFinishing() || a.isDestroyed()) return;
                busy = false;
                update();
                String problem = MainActivity.problem(r);
                JSONObject o = MainActivity.json(r);
                JSONArray list = o == null ? null : o.optJSONArray("accounts");
                if (problem != null || list == null) {
                    a.toast(problem != null ? problem : "The phone's tools gave no list of accounts. Try again.");
                    return;
                }
                for (int i = 0; i < list.length(); i++) {
                    JSONObject item = list.optJSONObject(i);
                    if (item != null && login.equalsIgnoreCase(item.optString("login"))) {
                        confirmExisting(item.optString("login"), item.optInt("characters"), thenPlay);
                        return;
                    }
                }
                if (choosingAfterImport()) {
                    a.styled(a.dialog()
                            .setTitle("Create a new account?")
                            .setMessage("No imported account matches " + login + ". Check the login under Players "
                                    + "to use your existing characters and squad.")
                            .setNegativeButton("Cancel", null)
                            .setPositiveButton("Create " + login, new DialogInterface.OnClickListener() {
                                public void onClick(DialogInterface d, int which) {
                                    keep(login, false, thenPlay);
                                }
                            }).show());
                    return;
                }
                keep(login, false, thenPlay);      // no player has it: it is made at the first play
            }
        }, "accounts");
    }

    /** An account that was here before PLAY: its password is about to be replaced, which its owner must know. */
    private void confirmExisting(final String login, int characters, final boolean thenPlay) {
        a.styled(a.dialog()
                .setTitle("Play as " + login + "?")
                .setMessage(login + " is an account of this world already, with " + characters
                        + (characters == 1 ? " character" : " characters") + ".\n\nPlaying it from here gives it a new "
                        + "password every time. A PC or another phone that signs in to " + login + " with a password "
                        + "is refused after that, until you set one again under Players.\n\nFor an account you also "
                        + "play from elsewhere, press Cancel and choose another name here, or open the game with "
                        + "Play on another world on the app's first page and sign in as on a PC.")
                .setNegativeButton("Cancel", null)
                .setPositiveButton("Play as " + login, new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        keep(login, true, thenPlay);
                    }
                })
                .show());
    }

    private void keep(String login, boolean ready, boolean thenPlay) {
        if (a.importing) return;
        // The imported world can outlive this login. Keep its extra confirmation
        // until the next import, including after reopening the app.
        SharedPreferences.Editor e = prefs().edit().putString(ACCOUNT, login);
        if (ready) {
            e.putString(READY, login);
        } else {
            e.remove(READY);
        }
        e.apply();
        update();
        if (thenPlay) {
            start();
        }
    }

    /**
     * A new password for the account, then the game. An account that is not known to be the player's yet is made
     * here, never taken over: a name that a visitor of an open world or a bot player holds is refused by the
     * phone's tools.
     */
    private void signIn(final String login) {
        final String password = newPassword();
        final boolean ready = login.equalsIgnoreCase(prefs().getString(READY, ""));
        busy = true;
        update();
        a.ctl(new MainActivity.Done() {
            public void run(MainActivity.Result r) {
                if (a.isFinishing() || a.isDestroyed()) return;
                String problem = MainActivity.problem(r);
                if (ready && problem != null && problem.startsWith("There is no player account")) {
                    if (choosingAfterImport()) {
                        // Recreating a missing login would start an empty roster.
                        prefs().edit().remove(ACCOUNT).remove(READY).apply();
                        busy = false;
                        update();
                        a.toast("That imported account is missing. Check Players and select your account again.");
                        return;
                    }
                    prefs().edit().remove(READY).apply();       // deleted under Players since: made again
                    make(login, password);
                    return;
                }
                if (!ready) {
                    made(login, password, problem);
                    return;
                }
                enter(login, password, problem);
            }
        }, ready ? "account-password" : "account-add", login, password);
    }

    private void make(final String login, final String password) {
        a.ctl(new MainActivity.Done() {
            public void run(MainActivity.Result r) {
                if (a.isFinishing() || a.isDestroyed()) return;
                made(login, password, MainActivity.problem(r));
            }
        }, "account-add", login, password);
    }

    private void made(String login, String password, String problem) {
        if (problem == null) {
            prefs().edit().putString(READY, login).apply();
        } else if (problem.contains("already exists")) {
            problem = "The name " + login + " is taken in this world. Tap \"Plays as " + login + "\" under the "
                    + "button and choose it again, or another name.";
        }
        enter(login, password, problem);
    }

    private void enter(String login, String password, String problem) {
        busy = false;
        update();
        if (problem == null) {
            problem = LocalWorld.play(a, HOST, login, password, a.fingerprint);
        }
        if (problem != null) {
            a.toast(problem);
        }
    }

    // ----- which versions the phone builds -----
    void addChannel(LinearLayout card) {
        newest = a.switchView();
        newest.setText("Follow the newest work (for testers)");
        newest.setTextColor(MainActivity.TEXT);
        newest.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        newest.setPadding(0, a.dp(6), 0, a.dp(6));
        newest.setEnabled(false);       // until the phone has said which it follows
        newest.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            public void onCheckedChanged(CompoundButton b, final boolean on) {
                if (quiet) {
                    return;
                }
                a.ctl(new MainActivity.Done() {
                    public void run(MainActivity.Result r) {
                        String problem = MainActivity.problem(r);
                        if (problem != null) {
                            a.toast(problem);
                            set(!on);
                            return;
                        }
                        a.checkUpdates();
                    }
                }, "update-channel", on ? "dev" : "release");
            }
        });
        card.addView(newest);
        newestNote = a.text("", 13, MainActivity.MUTED, false);
        card.addView(newestNote);
        channel(null, null);
    }

    private void set(boolean on) {
        quiet = true;
        newest.setChecked(on);
        quiet = false;
    }

    /**
     * What the phone's update check said: which code it follows ("release", "dev", or nothing from phone tools
     * older than this app's), and what is installed (a release like v0.5.8, else the start of a commit).
     */
    void channel(String follows, String installed) {
        if (newest == null) {
            return;
        }
        if (follows == null) {
            newestNote.setText("Off: the phone builds released versions, the ones PC players have, so friends who "
                    + "join match. On: it builds whatever is newest on GitHub, also between releases.");
            return;
        }
        if (follows.isEmpty()) {
            set(true);
            newest.setEnabled(false);
            newestNote.setText("These phone tools follow the newest work on GitHub. Update the phone tools (above) "
                    + "to choose released versions, the ones PC players have.");
            return;
        }
        boolean dev = "dev".equals(follows);
        set(dev);
        newest.setEnabled(true);
        if (!dev && installed != null && !installed.isEmpty() && !installed.matches("v[0-9]+\\.[0-9]+\\.[0-9]+")) {
            newestNote.setText("This phone holds newer work (" + installed + ") than the newest released version. "
                    + "It keeps it, and moves to released versions with the next release.");
            return;
        }
        channel(null, null);
    }
}
