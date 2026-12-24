package com.xiforever.game;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.os.Build;
import android.os.Environment;
import android.provider.Settings;
import android.util.Log;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.Spinner;
import android.widget.TextView;

import com.rubymatrix.xionanything.BuildActivity;
import com.rubymatrix.xionanything.GameActivity;

import java.io.File;
import java.lang.reflect.Field;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.Security;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import java.util.concurrent.TimeUnit;

/*
 * The Hub page itself (HubActivity), walked through on a PC the way a player would: every page is opened and
 * every button pressed, against the stand-in Hub and file host that run_tests.py starts and the stand-ins for
 * Android in tests/shim. It catches a page that breaks or says the wrong thing. It cannot tell how a page
 * looks, or what a real phone does differently: only a phone shows that.
 *   Pages <work folder> <assets folder> <the Hub key's hex> <a visit code> <the kit the stand-in Hub runs>
 */
public final class Pages {
    private static HubActivity app;
    private static int checks;
    private static File phone, shared;

    private static void ok(boolean condition, String what) {
        checks++;
        if (!condition)
            throw new AssertionError(what + "\n--- on screen ---\n" + screen() + "\n--- note ---\n" + note());
    }

    private static void same(Object want, Object got, String what) {
        ok(want == null ? got == null : want.equals(got), what + ": wanted " + want + ", got " + got);
    }

    // ----- looking at the page -----
    private static Object get(String name) {
        try {
            Field f = HubActivity.class.getDeclaredField(name);
            f.setAccessible(true);
            return f.get(app);
        } catch (ReflectiveOperationException e) {
            throw new AssertionError(e);
        }
    }

    private static void walk(View v, boolean shownOnly, List<View> out) {
        if (v == null || (shownOnly && v.getVisibility() != View.VISIBLE))
            return;
        out.add(v);
        if (v instanceof ViewGroup)
            for (int i = 0; i < ((ViewGroup) v).getChildCount(); i++)
                walk(((ViewGroup) v).getChildAt(i), shownOnly, out);
    }

    private static List<View> views(boolean shownOnly) {
        List<View> out = new ArrayList<>();
        walk(app.content, shownOnly, out);
        return out;
    }

    private static String screen() {
        StringBuilder all = new StringBuilder();
        if (app == null || app.content == null)
            return "";
        for (View v : views(true))
            if (v instanceof TextView && v != get("note"))
                all.append(v instanceof Button ? "[" + ((TextView) v).getText() + "]" : ((TextView) v).getText())
                        .append('\n');
        return all.toString();
    }

    private static String note() {
        TextView n = app == null ? null : (TextView) get("note");
        return n == null || n.getVisibility() != View.VISIBLE ? "" : n.getText().toString();
    }

    private static void sees(String part) {
        ok(screen().contains(part), "the page should show: " + part);
    }

    private static void seesNot(String part) {
        ok(!screen().contains(part), "the page should not show: " + part);
    }

    private static void told(String part) {
        ok(note().contains(part), "the note should say: " + part);
    }

    private static Button button(String label) {
        Button found = null;
        for (View v : views(true))
            if (v instanceof Button && !(v instanceof CheckBox)) {
                String text = ((Button) v).getText().toString();
                if (text.equals(label) || (found == null && text.startsWith(label))) {
                    ok(found == null || !found.getText().toString().equals(label), "one button named " + label);
                    found = (Button) v;
                }
            }
        ok(found != null, "a button named " + label);
        return found;
    }

    private static boolean hasButton(String label) {
        for (View v : views(true))
            if (v instanceof Button && !(v instanceof CheckBox) && ((Button) v).getText().toString().equals(label))
                return true;
        return false;
    }

    private static EditText field(String hint) {
        for (View v : views(true))
            if (v instanceof EditText && ((EditText) v).getHint().toString().startsWith(hint))
                return (EditText) v;
        throw new AssertionError("no field: " + hint);
    }

    /* The list under a label, as choice() builds it. */
    private static Spinner list(String label) {
        List<View> all = views(false);
        for (int i = 0; i + 1 < all.size(); i++)
            if (all.get(i) instanceof TextView && ((TextView) all.get(i)).getText().toString().equals(label)
                    && all.get(i + 1) instanceof Spinner)
                return (Spinner) all.get(i + 1);
        throw new AssertionError("no list: " + label);
    }

    private static <T extends View> T only(Class<T> kind) {
        T found = null;
        for (View v : views(false))
            if (kind.isInstance(v)) {
                ok(found == null, "one " + kind.getSimpleName());
                found = kind.cast(v);
            }
        ok(found != null, "a " + kind.getSimpleName());
        return found;
    }

    // ----- doing things -----
    /* Lets the page finish what it started: its work off the main thread and what that posts back. */
    private static void settle() throws InterruptedException {
        long end = System.currentTimeMillis() + 60000;
        for (;;) {
            Runnable posted = Activity.posted.poll(20, TimeUnit.MILLISECONDS);
            if (posted != null) {
                posted.run();
                continue;
            }
            if (!(Boolean) get("busy") && Activity.posted.isEmpty())
                return;
            if (System.currentTimeMillis() > end)
                throw new AssertionError("the page never finished\n" + screen() + note());
        }
    }

    private static void tap(String label) throws InterruptedException {
        ok(AlertDialog.shown.isEmpty(), "no question is open before pressing " + label);
        button(label).performClick();
        settle();
    }

    /* Answers the one question on screen, which must mention `about`. */
    private static void answer(String about, boolean yes) throws InterruptedException {
        same(1, AlertDialog.shown.size(), "one question on screen");
        AlertDialog d = AlertDialog.shown.get(0);
        ok(d.message.contains(about), "the question should mention " + about + ": " + d.message);
        ok(d.yes != null && !d.yes.isEmpty() && "Go back".equals(d.no), "the question has its two answers");
        d.answer(yes);
        settle();
    }

    private static void back() throws InterruptedException {
        app.onBackPressed();
        settle();
    }

    private static void launch() throws InterruptedException {
        if (app != null && !app.destroyed)
            app.onDestroy();
        AlertDialog.shown.clear();
        app = new HubActivity();
        app.onCreate(null);
        app.onResume();
        settle();
    }

    private static Vault vault() {
        return (Vault) get("vault");
    }

    private static void write(File file, byte[] data) throws Exception {
        file.getParentFile().mkdirs();
        Files.write(file.toPath(), data);
    }

    /* The start of an FFXiMain.dll that says when it was built: all the app reads of it. */
    private static byte[] program(int year, int month, int day) {
        byte[] head = new byte[512];
        head[0] = 'M';
        head[1] = 'Z';
        head[0x3C] = (byte) 0x80;
        head[0x80] = 'P';
        head[0x81] = 'E';
        long stamp = java.time.LocalDate.of(year, month, day).atTime(12, 0).toEpochSecond(java.time.ZoneOffset.UTC);
        for (int i = 0; i < 4; i++)
            head[0x88 + i] = (byte) (stamp >> (8 * i));
        return head;
    }

    private static Intent gameStart(int index) {
        ok(app.started.size() > index, "the game was started");
        Intent i = app.started.get(index);
        same(BuildActivity.class, i.target, "the game starts through its own entry");
        same(Config.GAME_BUILD, i.extras.get(GameActivity.EXTRA_BUILD), "the game build is named");
        return i;
    }

    // ----- the walk -----
    public static void main(String[] args) {
        try {
            walk(args);
            System.out.println("the Hub page: " + checks + " checks pass");
            System.exit(0);                 // the page's own worker thread would keep this running
        } catch (Throwable problem) {
            problem.printStackTrace();
            System.exit(1);
        }
    }

    private static void walk(String[] args) throws Exception {
        File work = new File(args[0]);
        String pinHex = args[2], visitCode = args[3], kit = args[4];
        Security.addProvider(new FakeKeystore());
        Activity.main = Thread.currentThread();
        Activity.assetsRoot = new File(args[1]);
        phone = new File(work, "phone/files");
        shared = new File(work, "phone/storage");
        ok(phone.mkdirs() && shared.mkdirs(), "a fresh phone");
        Environment.storage = shared;

        // a phone whose storage cannot be reached: a page that says so, and no crash
        Activity.filesRoot = null;
        launch();
        sees("Storage is not available");
        back();
        ok(app.finished, "Back leaves the app");
        Activity.filesRoot = phone;

        // --- first start ---
        launch();
        sees("Welcome");
        ok(only(ImageView.class).picture != null, "the Hub's banner is shown");
        sees("The game's files are not on this phone yet.");
        sees("TEST build " + Config.VERSION);
        same(Vault.NONE, vault().state(), "a new phone has no profile");
        tap("Link this phone to The Hub");
        answer("private profile", false);
        sees("Welcome");
        same(Vault.NONE, vault().state(), "Go back links nothing");
        tap("Link this phone to The Hub");
        answer("private profile", true);
        sees("[Play]");
        told("Linked. Next, use Back up characters");
        final String key = vault().token();
        ok(HubHttp.hex(key, 64), "the phone holds its key");
        for (Map<String, String> held : Activity.preferences.values())
            for (String value : held.values())
                ok(!value.contains(key), "the key is not kept in the clear");
        // the Hub says which kit it runs: an older app is told, and what the page just said stays
        long until = System.currentTimeMillis() + 20000;
        while (get("latest") == null && System.currentTimeMillis() < until)
            settle();
        same(kit, get("latest"), "the Hub's kit");
        sees("The Hub runs " + kit + ": get the newer app from xiforever.com.");
        told("Linked. Next, use Back up characters");

        // --- the app is closed and opened again ---
        launch();
        sees("[Play]");
        seesNot("Welcome");
        same(key, vault().token(), "the profile is read back");
        back();
        ok(app.finished, "Back on the first page leaves the app");
        launch();

        // --- characters ---
        tap("Play");
        sees("Characters");
        sees("Your first adventure starts here.");
        tap("Create character");
        sees("[Review]");
        field("Name").setText("ab");
        tap("Review");
        told("Use 3 to 15 letters for the name.");
        ok(AlertDialog.shown.isEmpty(), "a bad name asks nothing");
        field("Name").setText("Testera9");
        tap("Review");
        told("Use 3 to 15 letters for the name.");
        field("Name").setText("  Testera ");
        // Era, with its Era+ box; the looks stay on the page
        CheckBox option = only(CheckBox.class);
        ok(!option.isShown(), "Normal has no extra box");
        list("Mode").pick(5);
        ok(option.isShown() && "Era+".equals(option.getText().toString()), "Era offers Era+");
        sees("Era rules. Normal deaths, limited trade.");
        option.performClick();
        ok(option.isChecked(), "the box is ticked");
        ok(list("Race").isShown(), "Era picks its own looks");
        list("Race").pick(6);
        list("Face").pick(3);
        list("Hair").pick(1);
        list("Size").pick(2);
        list("Job").pick(4);
        list("Home nation").pick(2);
        tap("Review");
        answer("Testera, Era+: Mithra, Red Mage, Windurst.", true);
        sees("Characters");
        sees("[Testera   -   RDM   -   Era+]");
        // the same name again: the Hub's own word is shown, and the page stays
        tap("Create character");
        field("Name").setText("TESTERA");
        tap("Review");
        answer("Create on The Hub?", true);
        told("The Hub said: name taken.");
        sees("[Review]");
        // Randomized: the Hub rolls the looks, so they are not asked; Permadeath is its box
        option = only(CheckBox.class);
        list("Mode").pick(4);
        ok(!list("Race").isShown() && !list("Job").isShown(), "Randomized hides the looks");
        ok(option.isShown() && "Permadeath".equals(option.getText().toString()) && !option.isChecked(),
                "Randomized offers Permadeath, unticked");
        sees("The Hub rolls your look, home and job.");
        option.performClick();
        sees("Permadeath: deleted 7 days after a knock-out.");
        field("Name").setText("Rolled");
        tap("Review");
        answer("Rolled, Randomized - Perma. The Hub rolls the rest.", true);
        sees("[Rolled   -   WHM   -   Randomized - Perma]");
        sees("[Testera   -   RDM   -   Era+]");
        back();
        sees("[Back up characters]");

        // --- into the game: not before its files are here ---
        tap("Play");
        tap("Testera");
        answer("Enter the Hub as Testera?", true);
        told("The game's files are not on this phone yet.");
        ok(app.started.isEmpty(), "nothing starts without the game's files");
        back();

        // --- the game's files, from the project's release ---
        tap("Game files");
        sees("The game's files are not on this phone yet.");
        sees("Free space on this phone:");
        ConnectivityManager.metered = true;
        tap("Download the game files");
        answer("metered", false);
        ok(GameFiles.installedTag(phone) == null && !(Boolean) get("busy"), "Go back downloads nothing");
        ConnectivityManager.metered = false;
        tap("Download the game files");
        told("The game files are ready.");
        sees("Ready: game-test (game version " + Config.GAME_BUILD + ").");
        sees("[Check for missing files]");
        same("game-test", GameFiles.installedTag(phone), "the release is marked as installed");
        same(Config.GAME_BUILD, GameFiles.installedBuild(new File(phone, GameFiles.GAME_DIR)), "the game is here");
        same(0, app.window.flags & WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON, "the screen may sleep again");
        tap("Check for missing files");
        told("The game files are ready.");
        back();
        sees("Game files: ready (" + Config.GAME_BUILD + ")");

        // --- into the game ---
        tap("Play");
        tap("Testera");
        answer("Enter the Hub as Testera?", true);
        Intent start = gameStart(0);
        String[] gameArgs = (String[]) start.extras.get(GameActivity.EXTRA_ARGS);
        String[] env = (String[]) start.extras.get(GameActivity.EXTRA_ENV);
        same(8, gameArgs.length, "the game's arguments: " + Arrays.toString(gameArgs));
        same(Arrays.asList("--server", Config.HUB_HOST, "--user"), Arrays.asList(gameArgs).subList(0, 3), "the server");
        ok(gameArgs[3].matches("[a-z0-9]{16}"), "the one-time sign-in name");
        same(Arrays.asList("--loader-version", "3.0.0", "--trust", "off"), Arrays.asList(gameArgs).subList(4, 8),
                "the TLS lobby, and no trust-this-computer token for a sign-in that is used once");
        same(2, env.length, "the game's environment");
        ok(env[0].matches("FFXI_PASSWORD=[a-z0-9]{16}"), "the one-time password goes by the environment");
        same("XIFO_LOGIN_PIN=" + pinHex, env[1], "the game is told the Hub's key");
        ok(!screen().contains(env[0].substring(14)) && !note().contains(env[0].substring(14)),
                "the password is never shown");
        // back from the game: the page is as it was
        app.onResume();
        settle();
        sees("Characters");
        same("", note(), "a game that ran says nothing on return");
        // a game that was refused at sign-in closes at once: the page says why, from the game's own log, once
        File log = new File(phone, "data/host64.log");
        write(log, ("[lsb] signing in\nsign-in failed: old news\n").getBytes(StandardCharsets.UTF_8));
        ok(log.setLastModified(System.currentTimeMillis() - 60000), "an older run's log");
        tap("Testera");
        answer("Enter the Hub as Testera?", true);
        app.onResume();
        settle();
        same("", note(), "an older run's log is not this run's");
        tap("Testera");
        answer("Enter the Hub as Testera?", true);
        write(log, ("[android] native ARM64 entry\nsign-in failed: this is not The Hub's server key: look for a newer app\n"
                + "[android] host exit 1\n").getBytes(StandardCharsets.UTF_8));
        app.onResume();
        settle();
        told("The game could not sign in: this is not The Hub's server key: look for a newer app");
        app.onResume();
        settle();
        sees("Characters");
        ok(log.delete(), "tidy");
        app.started.subList(1, app.started.size()).clear();
        back();
        // era files beside the game are handed to it
        ok(new File(phone, "dats").mkdir(), "an era files folder");
        tap("Play");
        tap("Rolled");
        answer("Enter the Hub as Rolled?", true);
        gameArgs = (String[]) gameStart(1).extras.get(GameActivity.EXTRA_ARGS);
        same(Arrays.asList("--dats", new File(phone, "dats").getPath(), "--server"),
                Arrays.asList(gameArgs).subList(0, 3), "the era files are named first");
        ok(new File(phone, "dats").delete(), "tidy");
        back();
        // another world: the game's own sign-in screen, with nothing of the Hub's
        tap("Play on another world");
        answer("the game's own sign-in screen", true);
        start = gameStart(2);
        same(0, ((String[]) start.extras.get(GameActivity.EXTRA_ARGS)).length, "no server is named");
        same(0, ((String[]) start.extras.get(GameActivity.EXTRA_ENV)).length, "no key and no password");

        // --- a character from the PC ---
        tap("Bring a character from your PC");
        field("Visit code").setText("12");
        tap("Link");
        told("Enter 12 digits or letters A to F.");
        field("Visit code").setText("0000-0000-0000");
        tap("Link");
        told("The Hub said: invalid code.");
        String typed = visitCode.substring(0, 4).toLowerCase() + "-" + visitCode.substring(4, 8) + " "
                + visitCode.substring(8);
        field("Visit code").setText(typed);
        same(typed, field("Visit code").getText().toString(), "the code fits its field as people type it");
        tap("Link");
        sees("Hub visit");
        sees("Hurami from your PC is visiting The Hub.");
        String visitId = vault().visit();
        ok(HubHttp.hex(visitId, 24), "the visit is kept");
        tap("Enter the Hub");
        gameArgs = (String[]) gameStart(3).extras.get(GameActivity.EXTRA_ARGS);
        ok(gameArgs[3].matches("[a-z0-9]{12}"), "a visitor's sign-in name");
        back();
        sees("[Your PC character's visit]");
        launch();                                      // closed and opened: the visit is still known
        tap("Your PC character's visit");
        sees("Hurami from your PC is visiting The Hub.");
        tap("Refresh");
        sees("Hurami from your PC is visiting The Hub.");
        tap("Send home");
        answer("send Hurami back to your PC", false);
        sees("[Send home]");
        tap("Send home");
        answer("send Hurami back to your PC", true);
        sees("The visit is over. Pick your character up on your home PC.");
        ok(!hasButton("Enter the Hub") && !hasButton("Send home"), "an ended visit cannot be entered");
        tap("Clear this visit");
        sees("[Bring a character from your PC]");
        same(null, vault().visit(), "the visit is forgotten");

        // --- the backup code, and a new phone ---
        tap("Back up characters");
        tap("Show my backup code");
        String code = BackupCode.show(key);
        String shown = null;
        for (String line : screen().split("\n\n"))
            shown = line;
        ok(screen().replace("\n", "-").contains(code), "the code on screen is this phone's: " + code);
        same(key, BackupCode.read(code), "and it reads back as the key");
        back();
        app.onDestroy();
        Activity.preferences.clear();
        FakeKeystore.KEYS.clear();
        launch();
        sees("Welcome");
        tap("Restore characters with a backup code");
        field("Backup code").setText(code.substring(0, 20));
        tap("Restore");
        told("That is not a whole backup code.");
        String loose = code.toLowerCase().replace("-", " ");
        field("Backup code").setText(loose);
        same(loose, field("Backup code").getText().toString(), "a whole code fits its field");
        tap("Restore");
        sees("[Play]");
        told("Restored: 2 characters. Use this profile on one device at a time.");
        same(key, vault().token(), "the new phone holds the same key");
        tap("Play");
        sees("[Testera   -   RDM   -   Era+]");
        back();
        // a code that is well formed but nobody's: the Hub says no and nothing is kept
        app.onDestroy();
        Activity.preferences.clear();
        FakeKeystore.KEYS.clear();
        launch();
        tap("Restore characters with a backup code");
        StringBuilder nobody = new StringBuilder();
        for (int i = 0; i < 64; i++)
            nobody.append("0123456789abcdef".charAt((i * 7 + 3) % 16));
        field("Backup code").setText(BackupCode.show(nobody.toString()));
        tap("Restore");
        told("The Hub said: unknown device.");
        same(Vault.NONE, vault().state(), "nothing is kept of a code the Hub does not know");
        field("Backup code").setText(code);
        tap("Restore");
        same(key, vault().token(), "restored");

        // --- a profile this phone cannot read: copied from another phone, or its key store reset ---
        app.onDestroy();
        FakeKeystore.KEYS.clear();
        Log.warnings.clear();
        launch();
        sees("This phone's profile can't be read");
        same(Vault.UNREADABLE, vault().state(), "unreadable, and said so");
        same(1, Log.warnings.size(), "the reason is logged once");
        ok(!hasButton("Link this phone to The Hub") && !hasButton("Play"), "it is not replaced by a new profile");
        String sealedBefore = Activity.preferences.get("xifo-hub").get("device");
        tap("Restore characters with a backup code");
        field("Backup code").setText(code);
        tap("Restore");
        same(key, vault().token(), "restored over the unreadable one");
        same(sealedBefore, Activity.preferences.get("xifo-hub").get("device.old"), "the old one is kept aside");
        // a profile made for a Hub at another address is not offered to this one
        app.onDestroy();
        Activity.preferences.get("xifo-hub").put("host", "10.9.8.7");
        launch();
        sees("This phone's profile can't be read");
        Activity.preferences.get("xifo-hub").put("host", Config.OLD_HOSTS[0]);
        launch();
        sees("[Play]");                                // the same Hub after a move: listed as an earlier address
        Activity.preferences.get("xifo-hub").put("host", Config.HUB_HOST);
        // a phone too full to keep anything: said, and nothing half kept
        app.onDestroy();
        Activity.preferences.clear();
        FakeKeystore.KEYS.clear();
        launch();
        Activity.failingPreferences.add("xifo-hub");
        tap("Link this phone to The Hub");
        answer("private profile", true);
        told("This phone could not keep its profile.");
        sees("Welcome");
        Activity.failingPreferences.clear();
        tap("Restore characters with a backup code");
        field("Backup code").setText(code);
        tap("Restore");
        same(key, vault().token(), "restored");

        // --- a copy of the game from a PC, on the phone's own storage ---
        tap("Game files");
        tap("Use a copy from my PC instead");
        sees("make a folder named XIFO");
        File copy = new File(shared, "XIFO");
        Build.VERSION.SDK_INT = 34;
        Environment.manager = false;
        int before = app.started.size();
        tap("Use the copy in XIFO");
        told("Allow All files access for this app, then come back.");
        Intent ask = app.started.get(before);
        same(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION, ask.action, "this app's own access screen");
        same("package:com.xiforever.game", String.valueOf(ask.data), "for this app");
        app.onResume();                                // came back without allowing it
        settle();
        ok(!new File(phone, "game-dir.txt").exists(), "nothing is used without access");
        Activity.noSettingsScreen = true;              // a phone without that screen: the list of all apps
        tap("Use the copy in XIFO");
        same(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION, app.started.get(before + 1).action, "the list");
        Activity.noSettingsScreen = false;
        Environment.manager = true;
        app.onResume();                                // came back having allowed it
        settle();
        told("There is no FINAL FANTASY XI folder with the game in " + copy.getPath() + " yet.");
        write(new File(copy, "FINAL FANTASY XI/FFXiMain.dll"), program(2026, 11, 2));
        tap("Use the copy in XIFO");
        told("That copy is the 2026-11-02 version of the game. This app plays " + Config.GAME_BUILD);
        write(new File(copy, "FINAL FANTASY XI/FFXiMain.dll"), program(2026, 12, 3));
        tap("Use the copy in XIFO");
        told("Using your own copy of the game.");
        sees("Game files: ready (" + Config.GAME_BUILD + ")");
        same(copy.getPath(), new String(Files.readAllBytes(new File(phone, "game-dir.txt").toPath()),
                StandardCharsets.UTF_8).trim(), "the game is pointed at the copy");
        Environment.manager = false;                   // access taken away again in Settings
        app.onResume();
        settle();
        sees("Allow All files access so the app can read the game in XIFO.");
        tap("Play");
        tap("Testera");
        answer("Enter the Hub as Testera?", true);
        told("Allow All files access so the app can read the game in XIFO.");
        back();
        Environment.manager = true;
        tap("Game files");
        sees("Ready: your own copy in " + copy.getPath() + ".");
        ok(!hasButton("Download the game files") && !hasButton("Check for missing files"),
                "a copy of your own is not downloaded over");
        tap("Use the app's own download instead");
        sees("Ready: game-test");
        ok(!new File(phone, "game-dir.txt").exists(), "the app's own files are used again");
        // Android 10 asks for the storage permissions instead
        Build.VERSION.SDK_INT = 29;
        Activity.storagePermission = false;
        tap("Use a copy from my PC instead");
        tap("Use the copy in XIFO");
        same(1, app.permissionRequests.size(), "Android 10 is asked for storage access");
        Activity.storagePermission = true;
        tap("Use the copy in XIFO");
        told("Using your own copy of the game.");
        Build.VERSION.SDK_INT = 34;
        ok(new File(phone, "game-dir.txt").delete(), "tidy");

        // --- the game's log ---
        launch();
        tap("Game log");
        sees("No log yet. It is written when the game starts.");
        StringBuilder lines = new StringBuilder();
        for (int i = 0; i < 2000; i++)
            lines.append("line ").append(i).append(" of the game's log\n");
        write(log, lines.toString().getBytes(StandardCharsets.UTF_8));
        app.onResume();                                // back from the game: the log is read again
        settle();
        sees("line 1999 of the game's log");
        seesNot("line 0 of the game's log");
        ok(screen().length() < 14000, "only the end of the log is shown");
        seesNot("\nine ");                             // no half line at the top
        back();

        // --- about ---
        tap("About and licenses");
        sees("not affiliated with or endorsed by Square Enix");
        sees("github.com/ff-on-anything/xi-on-anything");
        sees("github.com/Hurami89/xi-forever-offline");
        tap("XI-Forever-Offline");
        sees("GNU GENERAL PUBLIC LICENSE");
        back();
        tap("XI-on-Anything");
        sees("A stand-in for a license.");
        back();
        back();
        sees("[Play]");

        // --- one thing at a time: a second press while the Hub is being asked does nothing ---
        button("Play").performClick();
        ok((Boolean) get("busy"), "the page is waiting for the Hub");
        button("Create character").performClick();
        button("Back up characters").performClick();
        app.onBackPressed();
        settle();
        sees("Characters");
        ok(!app.finished, "Back waits too");
        back();
        back();
        ok(app.finished, "and then leaves");
        app.onDestroy();
        ok(app.destroyed, "closed");
    }
}
