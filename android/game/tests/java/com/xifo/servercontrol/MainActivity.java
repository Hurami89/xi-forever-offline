package com.xifo.servercontrol;

import android.app.AlertDialog;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.Switch;
import android.widget.TextView;

import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/*
 * A stand-in for the tests, never in the app: XIFO Server's page (android/server/app/src/com/xifo/servercontrol/
 * MainActivity.java) as far as PlayHere uses it. A command for the phone's tools waits here until the test
 * answers it, the way Termux answers on a phone. json(), problem() and lastLines() are the page's own, word for
 * word: PlayTests checks that they still are.
 */
public class MainActivity extends android.app.Activity {
    static int TEXT = 0xFFEEEEEE, MUTED = 0xFF999999, ACCENT = 0xFFCCAA55;

    interface Done {
        void run(Result r);
    }

    static class Result {
        String out = "";
        String errOut = "";
        String errmsg = "";
        int exit = -1;
        int err = -1; // Termux: -1 (Activity.RESULT_OK) when it ran the command

        boolean ran() {
            return err == -1;
        }
    }

    /* what the page knows of the world */
    String state = "", fingerprint = "", addrModeNow = "";
    boolean updating, serverBusy;

    /* the test's handles */
    final List<String[]> sent = new ArrayList<>();
    final List<Done> waiting = new ArrayList<>();
    final List<String> toasts = new ArrayList<>();
    final List<Switch> switches = new ArrayList<>();
    int statusRefreshes, updateChecks, keyboardHides;

    void ctl(final Done done, String... args) {
        sent.add(args);
        waiting.add(done);
    }

    /* Termux's answer to the oldest command that waits. */
    void answer(String out, int exit) {
        Result r = new Result();
        r.out = out;
        r.exit = exit;
        waiting.remove(0).run(r);
    }

    /* The command never ran: Termux, or Android, said why. */
    void refuse(String why) {
        Result r = new Result();
        r.err = 1;
        r.errmsg = why;
        waiting.remove(0).run(r);
    }

    int dp(int v) {
        return v * 3;
    }

    TextView text(String s, int sp, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextColor(color);
        return t;
    }

    Button button(String label, boolean primary) {
        Button b = new Button(this);
        b.setText(label);
        return b;
    }

    EditText edit(String hint, int type) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setInputType(type);
        return e;
    }

    Switch switchView() {
        Switch s = new Switch(this);
        switches.add(s);
        return s;
    }

    AlertDialog.Builder dialog() {
        return new AlertDialog.Builder(this);
    }

    AlertDialog styled(AlertDialog d) {
        return d;
    }

    View space(int h) {
        return new View(this);
    }

    void toast(String s) {
        toasts.add(s);
    }

    void hideKeyboard() {
        keyboardHides++;
    }

    void refreshStatus() {
        statusRefreshes++;
    }

    void checkUpdates() {
        updateChecks++;
    }

    // ----- the page's own, word for word -----
    /** The JSON answer: the last line of stdout that is a JSON object (proot can print warnings first). */
    static JSONObject json(Result r) {
        String[] lines = r.out.split("\n");
        for (int i = lines.length - 1; i >= 0; i--) {
            String l = lines[i].trim();
            if (l.startsWith("{")) {
                try {
                    return new JSONObject(l);
                } catch (Exception ignored) {
                    return null;
                }
            }
        }
        return null;
    }

    /** What went wrong, in words, or null when it worked. */
    static String problem(Result r) {
        if (!r.ran()) {
            String m = r.errmsg;
            if (m.contains("allow-external-apps")) {
                return "Termux isn't taking commands from other apps yet. Tap Start setup on the setup screen and run it in Termux "
                        + "(it switches this on), or put allow-external-apps = true in ~/.termux/termux.properties.";
            }
            if (m.contains("xifo-ctl")) {
                return "Termux doesn't have the xifo-ctl command yet. Tap Start setup on the setup screen.\n\n(" + m + ")";
            }
            return m.isEmpty() ? "Termux reported an error." : m;
        }
        if (r.exit == 127 || r.errOut.contains("xifo-ctl: No such file")) {
            return "The server tools aren't installed in Termux. Tap Start setup on the setup screen.";
        }
        JSONObject o = json(r);
        if (o != null && !o.optBoolean("ok", true)) {
            return o.optString("error", "It didn't work.");
        }
        if (r.exit != 0) {
            String t = (r.out + "\n" + r.errOut).trim();
            if (t.isEmpty()) {
                return "The command failed (exit " + r.exit + ").";
            }
            return lastLines(t, 8);
        }
        return null;
    }

    static String lastLines(String s, int n) {
        String[] lines = s.trim().split("\n");
        StringBuilder sb = new StringBuilder();
        for (int i = Math.max(0, lines.length - n); i < lines.length; i++) {
            if (sb.length() > 0) {
                sb.append('\n');
            }
            sb.append(lines[i]);
        }
        return sb.toString();
    }
}
