package com.xiforever.game;

import android.app.Activity;
import android.net.Uri;
import android.content.Intent;
import android.content.res.Configuration;
import android.graphics.Typeface;
import android.net.ConnectivityManager;
import android.os.Build;
import android.os.Environment;
import android.provider.Settings;
import android.util.DisplayMetrics;
import android.util.Log;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;

import com.rubymatrix.xionanything.BuildActivity;
import com.rubymatrix.xionanything.GameActivity;

import java.io.File;
import java.io.IOException;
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
 * Android in tests/shim. It catches a page that breaks or says the wrong thing, and it draws each page it
 * passes as a web page (Picture) for a first look. What a real phone does differently only a phone shows.
 *   Pages <work folder> <assets folder> <the Hub key's hex> <a visit code> <the kit the stand-in Hub runs>
 *         <folder for the page pictures>
 */
public final class Pages {
    private static HubActivity app;
    private static int checks;
    private static File phone, shared, pictures;
    private static final List<String> drawn = new ArrayList<>();

    private static void ok(boolean condition, String what) {
        checks++;
        if (!condition)
            throw new AssertionError(what + "\n--- on screen ---\n" + screen() + "\n--- question ---\n" + question()
                    + "\n--- note ---\n" + note());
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

    private static void set(String name, Object value) {
        try {
            Field f = HubActivity.class.getDeclaredField(name);
            f.setAccessible(true);
            f.set(app, value);
        } catch (ReflectiveOperationException e) {
            throw new AssertionError(e);
        }
    }

    /* The question over the page, or null. */
    private static View asking() {
        return (View) get("asking");
    }

    private static void walk(View v, boolean shownOnly, List<View> out) {
        if (v == null || (shownOnly && v.getVisibility() != View.VISIBLE))
            return;
        out.add(v);
        if (v instanceof ViewGroup)
            for (int i = 0; i < ((ViewGroup) v).getChildCount(); i++)
                walk(((ViewGroup) v).getChildAt(i), shownOnly, out);
    }

    /* Everything on the page, without the question over it. */
    private static List<View> views(boolean shownOnly) {
        List<View> out = new ArrayList<>();
        ViewGroup frame = (ViewGroup) app.content;
        out.add(frame);
        for (int i = 0; i < frame.getChildCount(); i++)
            if (frame.getChildAt(i) != asking())
                walk(frame.getChildAt(i), shownOnly, out);
        return out;
    }

    /* Something to press: a button, a choice, or a whole line such as a character. */
    private static boolean pressable(View v) {
        return v.hasOnClickListeners() && !(v instanceof EditText);
    }

    /* What a thing to press is called: its lettering, or for a line the first lettering in it. */
    private static String label(View v) {
        if (v instanceof TextView)
            return ((TextView) v).getText().toString();
        List<View> inside = new ArrayList<>();
        walk(v, true, inside);
        for (View i : inside)
            if (i instanceof TextView)
                return ((TextView) i).getText().toString();
        return "";
    }

    private static void describe(View v, StringBuilder all) {
        if (v.getVisibility() != View.VISIBLE || v == get("noteBar"))
            return;
        if (v instanceof TextView) {
            String text = ((TextView) v).getText().toString();
            all.append(pressable(v) ? "[" + text + "]" : text).append('\n');
        } else if (v instanceof ViewGroup && pressable(v)) {   // a line to press: [name | the rest]
            List<View> inside = new ArrayList<>();
            walk(v, true, inside);
            StringBuilder line = new StringBuilder();
            for (View i : inside)
                if (i instanceof TextView && !"\u203A".contentEquals(((TextView) i).getText()))
                    line.append(line.length() > 0 ? " | " : "").append(((TextView) i).getText());
            all.append('[').append(line).append("]\n");
        } else if (v instanceof ViewGroup) {
            for (int i = 0; i < ((ViewGroup) v).getChildCount(); i++)
                describe(((ViewGroup) v).getChildAt(i), all);
        }
    }

    /* The page as lines of text; what can be pressed is in [brackets]. Without the question and the note. */
    private static String screen() {
        StringBuilder all = new StringBuilder();
        if (app == null || app.content == null)
            return "";
        ViewGroup frame = (ViewGroup) app.content;
        for (int i = 0; i < frame.getChildCount(); i++)
            if (frame.getChildAt(i) != asking())
                describe(frame.getChildAt(i), all);
        return all.toString();
    }

    private static String note() {
        if (app == null || get("noteBar") == null || !((View) get("noteBar")).isShown())
            return "";
        return ((TextView) get("note")).getText().toString();
    }

    /* The question over the page as text, its answers in [brackets], or "" when there is none. */
    private static String question() {
        StringBuilder all = new StringBuilder();
        if (app != null && app.content != null && asking() != null)
            describe(asking(), all);
        return all.toString();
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

    private static View button(String label) {
        View found = null;
        boolean exact = false;
        for (View v : views(true))
            if (pressable(v)) {
                String text = label(v);
                if (text.equals(label)) {
                    ok(!exact, "one thing to press named " + label);
                    found = v;
                    exact = true;
                } else if (!exact && found == null && text.startsWith(label)) {
                    found = v;
                }
            }
        ok(found != null, "something to press named " + label);
        return found;
    }

    private static boolean hasButton(String label) {
        for (View v : views(true))
            if (pressable(v) && label(v).equals(label))
                return true;
        return false;
    }

    /* A whole line to press, as the page shows it: [its name | the rest of its lettering]. */
    private static String line(String name) {
        StringBuilder all = new StringBuilder();
        describe(button(name), all);
        return all.toString().trim();
    }

    private static EditText field(String hint) {
        for (View v : views(true))
            if (v instanceof EditText && ((EditText) v).getHint().toString().startsWith(hint))
                return (EditText) v;
        throw new AssertionError("no field: " + hint);
    }

    /* Whether a choice is the picked one of its group, or a switch is on: it is drawn gold. */
    private static boolean chosen(String label) {
        return button(label).isSelected();
    }

    /* The picture over a choice, by the name of its file in the app, or null. */
    private static String over(String label) {
        android.graphics.drawable.Drawable d = ((TextView) button(label)).compound[1];
        return d == null ? null : ((android.graphics.drawable.BitmapDrawable) d).bitmap.source.getName();
    }

    /* A picture on the page, by the name of its file in the app. */
    private static boolean shows(String picture) {
        for (View v : views(true))
            if (v instanceof ImageView && ((ImageView) v).picture != null && ((ImageView) v).picture.source != null
                    && ((ImageView) v).picture.source.getName().equals(picture) && v.isShown())
                return true;
        return false;
    }

    /* The line of a character on the roster. */
    private static ViewGroup person(String name) {
        View line = button(name);
        ok(line instanceof ViewGroup, name + " has a line of their own");
        return (ViewGroup) line;
    }

    /* The first lettering in a line: a character's name. */
    private static TextView lettering(ViewGroup line) {
        List<View> inside = new ArrayList<>();
        walk(line, true, inside);
        for (View v : inside)
            if (v instanceof TextView)
                return (TextView) v;
        throw new AssertionError("a line without lettering");
    }

    private static String shield(String name) {
        List<View> inside = new ArrayList<>();
        walk(person(name), true, inside);
        for (View v : inside)
            if (v instanceof ImageView && ((ImageView) v).picture != null)
                return ((ImageView) v).picture.source.getName();
        return null;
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
        ok(asking() == null, "no question is open before pressing " + label);
        ok(button(label).performClick(), label + " takes a press");
        settle();
    }

    /* Answers the one question over the page, which must mention `about`. */
    private static void answer(String about, boolean yes) throws InterruptedException {
        ok(asking() != null && asking().isShown(), "a question is over the page");
        List<View> inside = new ArrayList<>();
        walk(asking(), true, inside);
        String asked = null;
        List<TextView> answers = new ArrayList<>();
        for (View v : inside)
            if (v instanceof TextView && pressable(v))
                answers.add((TextView) v);
            else if (v instanceof TextView && asked == null)
                asked = ((TextView) v).getText().toString();
        ok(asked != null && asked.contains(about), "the question should mention " + about + ": " + asked);
        ok(answers.size() == 2 && "Go back".contentEquals(answers.get(0).getText())
                && answers.get(1).getText().length() > 0, "the question has its two answers");
        answers.get(yes ? 1 : 0).performClick();
        ok(asking() == null, "an answer closes the question");
        settle();
    }

    /* Presses the install button, and hands back a file as the phone's picker would. */
    private static void pick(String name, byte[] data) throws InterruptedException {
        answered();
        int before = app.picked.size();
        tap("Install your own add-on");
        same(before + 1, app.picked.size(), "the phone's file picker is asked for");
        Intent asked = app.picked.get(before), result = new Intent();
        result.data = Uri.parse("content://files/" + name);
        Activity.documents.put(result.data.toString(), new Object[] {name, data});
        app.onActivityResult(asked.request, Activity.RESULT_OK, result);
        settle();
    }

    private static void answered() throws InterruptedException {
        if (asking() != null)
            back();
    }

    private static byte[] zipOf(String... pairs) throws java.io.IOException {
        java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
        try (java.util.zip.ZipOutputStream zip = new java.util.zip.ZipOutputStream(out)) {
            for (int i = 0; i < pairs.length; i += 2) {
                zip.putNextEntry(new java.util.zip.ZipEntry(pairs[i]));
                zip.write(pairs[i + 1].getBytes(StandardCharsets.UTF_8));
            }
        }
        return out.toByteArray();
    }

    private static void back() throws InterruptedException {
        app.onBackPressed();
        settle();
    }

    private static void launch() throws InterruptedException {
        if (app != null && !app.destroyed)
            app.onDestroy();
        app = new HubActivity();
        app.onCreate(null);
        app.onResume();
        settle();
    }

    /* The phone is turned: the page is told, as the app's manifest asks, and is not started again. */
    private static void turn(boolean sideways) {
        DisplayMetrics screen = DisplayMetrics.current;
        int longer = Math.max(screen.widthPixels, screen.heightPixels), shorter = Math.min(screen.widthPixels,
                screen.heightPixels);
        screen.widthPixels = sideways ? longer : shorter;
        screen.heightPixels = sideways ? shorter : longer;
        Configuration.current.orientation = sideways ? Configuration.ORIENTATION_LANDSCAPE
                : Configuration.ORIENTATION_PORTRAIT;
        if (app != null && !app.destroyed)
            app.onConfigurationChanged(Configuration.current);
    }

    /*
     * Draws the page as it is now (Picture): at its full length, and with screen as the phone's screen shows it.
     * Always drawn, so a page that cannot be drawn fails here; kept as files when a folder was given.
     */
    private static void snap(String name, boolean screen) throws Exception {
        DisplayMetrics size = DisplayMetrics.current;
        String page = Picture.page(app.content, size.widthPixels, size.heightPixels, !screen, name, pictures);
        ok(page.contains("</div>") && page.length() > 2000, "the page can be drawn: " + name);
        if (pictures == null)
            return;
        ok(!drawn.contains(name), "one picture named " + name);
        drawn.add(name);
        Files.write(new File(pictures, name + ".html").toPath(), page.getBytes(StandardCharsets.UTF_8));
    }

    private static void snap(String name) throws Exception {
        snap(name, false);
    }

    private static void index() throws Exception {
        if (pictures == null)
            return;
        StringBuilder all = new StringBuilder("<!doctype html>\n<meta charset=\"utf-8\">\n<title>XIFO Hub pages</title>\n"
                + "<style>body{background:#0b1220;color:#dfe6f0;font-family:sans-serif;margin:16px}a{color:#f6d499}"
                + "div{display:inline-block;vertical-align:top;margin:0 14px 22px 0}"
                + "iframe{display:block;border:1px solid #344d65;margin-top:6px;background:#000}</style>\n"
                + "<p>The app's pages as the tests drew them on a PC: a close sketch, not the phone. Pages are shown at"
                + " their full length; the ones named -screen are what a screen shows of them.</p>\n");
        for (String name : drawn) {
            boolean sideways = name.contains("sideways");
            all.append("<div><a href=\"").append(name).append(".html\">").append(name).append("</a><iframe src=\"")
                    .append(name).append(".html\" width=\"").append(sideways ? 915 : 412).append("\" height=\"")
                    .append(sideways ? 412 : 915).append("\"></iframe></div>\n");
        }
        Files.write(new File(pictures, "index.html").toPath(), all.toString().getBytes(StandardCharsets.UTF_8));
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

    private static Intent gameStart(int index) throws IOException {
        ok(app.started.size() > index, "the game was started");
        Intent i = app.started.get(index);
        same(BuildActivity.class, i.target, "the game starts through its own entry");
        same(Config.GAME_BUILD, i.extras.get(GameActivity.EXTRA_BUILD), "the game build is named");
        ok(GameSession.claim(app, i) != null, "the game can claim its fresh launch");
        return i;
    }

    // ----- the walk -----
    public static void main(String[] args) {
        try {
            walk(args);
            System.out.println("the Hub page: " + checks + " checks pass" + (pictures == null ? ""
                    : ", " + drawn.size() + " pages drawn in " + pictures));
            System.exit(0);                 // the page's own worker thread would keep this running
        } catch (Throwable problem) {
            problem.printStackTrace();
            System.exit(1);
        }
    }

    private static void walk(String[] args) throws Exception {
        File work = new File(args[0]), assets = new File(args[1]);
        String pinHex = args[2], visitCode = args[3], kit = args[4];
        if (args.length > 5) {
            pictures = new File(args[5]);
            ok(pictures.isDirectory() || pictures.mkdirs(), "a folder for the page pictures");
        }
        Security.addProvider(new FakeKeystore());
        Activity.main = Thread.currentThread();
        Activity.assetsRoot = assets;
        phone = new File(work, "phone/files");
        shared = new File(work, "phone/storage");
        ok(phone.mkdirs() && shared.mkdirs(), "a fresh phone");
        Environment.storage = shared;

        // a phone whose storage cannot be reached: a page that says so, and no crash
        Activity.filesRoot = null;
        launch();
        sees("Storage is not available");
        snap("storage-not-available", true);
        back();
        ok(app.finished, "Back leaves the app");
        Activity.filesRoot = phone;

        // --- first start ---
        launch();
        sees("Welcome");
        ok(shows("hub_banner.jpg"), "the Hub's banner is shown");
        ok(shows("backdrop_tall.png") && !shows("backdrop.png"), "a phone held upright has the tall backdrop");
        same(Look.NIGHT, app.window.statusBarColor, "the system's bars are in the page's night blue");
        same(Look.NIGHT, app.window.navigationBarColor, "both of them");
        sees("The game's files are not on this phone yet.");
        sees("TEST build " + Config.VERSION);
        same(Vault.NONE, vault().state(), "a new phone has no profile");
        snap("welcome");
        snap("welcome-screen", true);
        // the look: the app's own lettering, not the phone's
        Look look = (Look) get("look");
        same("Cinzel-Bold", look.title.name, "titles are in Cinzel");
        same("Selawik", look.text.name, "text is in Selawik");
        same("Selawik-Semibold", look.semi.name, "buttons are in Selawik Semibold");
        same("Selawik-Bold", look.bold.name, "the main button is in Selawik Bold");
        same(look.bold, ((TextView) button("Link this phone to The Hub")).typeface, "the main button's lettering");
        same(look.semi, ((TextView) button("Restore characters with a backup code")).typeface, "a button's lettering");
        tap("Link this phone to The Hub");
        ok(question().contains("[Go back]") && question().contains("[Link]"), "the question's answers: " + question());
        seesNot("private profile");                    // the question is over the page, not in it
        snap("welcome-question", true);
        // under a question nothing on the page takes a press, and Back only closes the question
        button("Restore characters with a backup code").performClick();
        button("Game files").performClick();
        ok(asking() != null, "the question stays");
        sees("Welcome");
        back();
        ok(asking() == null && !app.finished, "Back closes the question and nothing else");
        sees("Welcome");
        same(Vault.NONE, vault().state(), "closing the question links nothing");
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
        snap("home-first");
        snap("home-first-screen", true);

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
        snap("characters-none", true);
        tap("Create character");
        sees("[Review]");
        ok(field("Name").cursor != null && field("Name").typeface == ((Look) get("look")).text,
                "a field is in the page's look: its lettering and its typing mark");
        field("Name").setText("ab");
        tap("Review");
        told("Use 3 to 15 letters for the name.");
        ok(asking() == null, "a bad name asks nothing");
        field("Name").setText("Testera9");
        tap("Review");
        told("Use 3 to 15 letters for the name.");
        field("Name").setText("  Testera ");
        // the choices: one of each group is gold, and a tap moves it
        ok(chosen("Normal") && !chosen("Era") && chosen("Hume (male)") && chosen("1") && chosen("A")
                && chosen("Medium") && chosen("Warrior") && chosen("San d'Oria"), "what a new character starts with");
        same(null, over("Normal"), "Normal has no shield");
        same(Arrays.asList("iron.png", "steel.png", "silver.png", "random.png", "era.png"), Arrays.asList(over("Iron"),
                over("Steel"), over("Silver"), over("Randomized"), over("Era")), "the other modes show their shields");
        // Era, with its Era+ switch; the looks stay on the page
        ok(!hasButton("Era+: off") && !hasButton("Permadeath: off"), "Normal has no extra switch");
        snap("create");
        tap("Era");
        ok(chosen("Era") && !chosen("Normal"), "the picked mode is the gold one");
        ok(hasButton("Era+: off") && !chosen("Era+: off"), "Era offers Era+, off");
        sees("Era rules. Normal deaths, limited trade.");
        tap("Era+: off");
        ok(hasButton("Era+: on") && chosen("Era+: on"), "the switch is on, and says so");
        same("era_plus.png", over("Era"), "Era+ has a shield of its own");
        ok(hasButton("Hume (male)"), "Era picks its own looks");
        tap("Mithra");
        tap("4");
        tap("B");
        tap("Large");
        tap("Red Mage");
        tap("Windurst");
        ok(chosen("Mithra") && !chosen("Hume (male)") && chosen("4") && !chosen("1") && chosen("B") && chosen("Large")
                && chosen("Red Mage") && chosen("Windurst"), "each group keeps the one that was tapped");
        snap("create-era-plus");
        int hidden = InputMethodManager.hidden;
        tap("Review");
        same(hidden + 1, InputMethodManager.hidden, "the keyboard is put away for the question");
        snap("create-question", true);
        answer("Testera, Era+: Mithra, Red Mage, Windurst.", true);
        sees("Characters");
        sees("[Testera | RDM  \u00B7  Era+]");
        same("era_plus.png", shield("Testera"), "an Era+ character shows its shield");
        // the same name again: the Hub's own word is shown, and the page stays
        tap("Create character");
        field("Name").setText("TESTERA");
        tap("Review");
        answer("Create on The Hub?", true);
        told("The Hub said: name taken.");
        sees("[Review]");
        // Randomized: the Hub rolls the looks, so they are not asked; Permadeath is its switch
        tap("Randomized");
        ok(!hasButton("Hume (male)") && !hasButton("Warrior") && !hasButton("Windurst"), "Randomized hides the looks");
        ok(hasButton("Permadeath: off") && !chosen("Permadeath: off"), "Randomized offers Permadeath, off");
        sees("The Hub rolls your look, home and job.");
        same("era.png", over("Era"), "Era's shield is the plain one again");
        tap("Permadeath: off");
        ok(chosen("Permadeath: on"), "Permadeath is on");
        same("random_perma.png", over("Randomized"), "permadeath has a shield of its own");
        sees("Permadeath: deleted 7 days after a knock-out.");
        // another mode: its switch starts off again
        tap("Era");
        ok(hasButton("Era+: off") && !chosen("Era+: off") && hasButton("Hume (male)"), "a mode's switch starts off");
        same(Arrays.asList("random.png", "era.png"), Arrays.asList(over("Randomized"), over("Era")), "and the shields follow");
        tap("Randomized");
        ok(hasButton("Permadeath: off"), "and so does the next one's");
        tap("Permadeath: off");
        field("Name").setText("Rolled");
        snap("create-randomized");
        tap("Review");
        answer("Rolled, Randomized - Perma. The Hub rolls the rest.", true);
        sees("[Rolled | WHM  \u00B7  Randomized - Perma]");
        sees("[Testera | RDM  \u00B7  Era+]");
        same("random_perma.png", shield("Rolled"), "a Randomized permadeath character shows its shield");
        // a character that has fallen (a hardcore death): listed in red, and cannot be entered
        tap("Create character");
        field("Name").setText("Fellow");
        tap("Iron");
        sees("Hardcore. No auction house or trade.");
        tap("Review");
        answer("Fellow, Iron: Hume (male), Warrior, San d'Oria.", true);
        sees("[Fellow | WAR  \u00B7  Fallen]");
        same("iron.png", shield("Fellow"), "a fallen character keeps its shield");
        same(Look.RED, lettering(person("Fellow")).textColor, "a fallen character's name is red");
        same(Look.INK, lettering(person("Testera")).textColor, "and the others' are not");
        tap("Fellow");
        told("Fellow has fallen. Entry is disabled.");
        ok(asking() == null && app.started.isEmpty(), "a fallen character is not asked about and not entered");
        snap("characters", true);
        back();
        sees("[Back up characters]");

        // --- into the game: not before its files are here ---
        tap("Play");
        tap("Testera");
        snap("enter-question", true);
        answer("Enter the Hub as Testera?", true);
        told("The game's files are not on this phone yet.");
        ok(app.started.isEmpty(), "nothing starts without the game's files");
        back();
        // the same for the world on this phone (My world on this phone > PLAY ON THIS PHONE)
        String ownPin = "SHA256:" + java.util.Base64.getEncoder().withoutPadding()
                .encodeToString(java.security.MessageDigest.getInstance("SHA-256").digest("this phone".getBytes(StandardCharsets.UTF_8)));
        same(null, LocalWorld.play(app, "127.0.0.1", "player", "Abcdef0123456789", ownPin), "a sign-in to this phone's world");
        same(HubActivity.class, app.started.get(0).target, "the Hub page is asked to come forward");
        app.onResume();
        settle();
        told("The game's files are not on this phone yet. Get the game's files under Game files, then press PLAY ON THIS "
                + "PHONE again.");
        same(1, app.started.size(), "and the game is not started");
        ok(LocalWorld.take() == null, "the sign-in is gone");
        app.started.clear();

        // --- the game's files, from the project's release ---
        tap("Game files");
        sees("The game's files are not on this phone yet.");
        sees("Free space on this phone:");
        snap("game-files", true);
        ConnectivityManager.metered = true;
        tap("Download the game files");
        answer("metered", false);
        ok(GameFiles.installedTag(phone) == null && !(Boolean) get("busy"), "Go back downloads nothing");
        ConnectivityManager.metered = false;
        // while it comes down: only Stop can be pressed, the bar fills, the page says to keep the app open
        ok(button("Download the game files").performClick(), "Download takes a press");
        ok((Boolean) get("busy"), "the download runs");
        ok(hasButton("Stop") && !hasButton("Download the game files") && !hasButton("Use a copy from my PC instead"),
                "only Stop is offered meanwhile");
        told("Keep the app open");
        ok(((View) get("spinner")).isShown(), "the page shows that it is working");
        LinearLayout track = meterTrack();
        ok(track != null && track.isShown(), "the bar is shown");
        boolean pictured = false;
        long end = System.currentTimeMillis() + 60000;
        while ((Boolean) get("busy") && System.currentTimeMillis() < end) {
            Runnable posted = Activity.posted.poll(20, TimeUnit.MILLISECONDS);
            if (posted == null)
                continue;
            posted.run();
            float done = ((LinearLayout.LayoutParams) track.getChildAt(0).params).weight;
            ok(done >= 0 && done <= 1000 && done + ((LinearLayout.LayoutParams) track.getChildAt(1).params).weight == 1000,
                    "the bar's two parts make the whole");
            if (!pictured && (Boolean) get("busy") && done > 0 && done < 1000) {
                snap("game-files-downloading", true);
                pictured = true;
            }
        }
        settle();
        told("The game files are ready.");
        ok(!((View) get("spinner")).isShown(), "and that it is done");
        sees("Ready: game-test (game version " + Config.GAME_BUILD + ").");
        sees("[Check for missing files]");
        same("game-test", GameFiles.installedTag(phone), "the release is marked as installed");
        same(Config.GAME_BUILD, GameFiles.installedBuild(new File(phone, GameFiles.GAME_DIR)), "the game is here");
        same(0, app.window.flags & WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON, "the screen may sleep again");
        snap("game-files-ready", true);
        tap("Check for missing files");
        told("The game files are ready.");
        back();
        sees("Game files: ready (" + Config.GAME_BUILD + ")");
        snap("home");
        snap("home-screen", true);

        tap("Gameplay & background play");
        sees("The Hub  ·  Off");
        sees("Other worlds  ·  Off");
        sees("My world on this phone  ·  Off");
        sees("Auto-pause on minimise or lock  ·  Off");
        tap("The Hub  ·  Off");
        sees("The Hub  ·  On");
        tap("Auto-pause on minimise or lock  ·  Off");
        sees("Auto-pause on minimise or lock  ·  On");
        tap("My world on this phone  ·  Off");
        sees("My world on this phone  ·  On");
        sees("takes precedence on minimise and lock");
        tap("My world on this phone  ·  On");
        sees("My world on this phone  ·  Off");
        tap("Auto-pause on minimise or lock  ·  On");
        sees("Auto-pause on minimise or lock  ·  Off");
        back();
        for (GameSession.World world : GameSession.World.values()) {
            ok((LocalWorld.pauseLogin(world, "127.0.0.1", "Local123") != null)
                    == (world == GameSession.World.PHONE), "only phone-world launches can probe pause");
        }
        ok(LocalWorld.pauseLogin(GameSession.World.PHONE, "192.168.1.2", "Local123") == null,
                "a LAN launch cannot probe pause");
        ok(LocalWorld.pauseLogin(GameSession.World.PHONE, "127.0.0.1", "invalid login") == null,
                "pause requires a valid phone account");
        GameSession phoneLaunch = GameSession.reserve(app, GameSession.World.PHONE);
        ok(phoneLaunch != null && !phoneLaunch.background, "phone launch defaults to background off");
        ok(LocalWorld.autoPause(phoneLaunch, "Local123", true), "solo phone launch enables auto-pause when opted in");
        ok(!LocalWorld.autoPause(phoneLaunch, "Local123", false), "auto-pause stays off when not opted in");
        ok(!LocalWorld.autoPause(phoneLaunch, null, true), "auto-pause never enables without solo pauseLogin");
        phoneLaunch.abandonLaunch(app);
        GameSession.World.PHONE.setBackground(app, true);
        GameSession phoneBgLaunch = GameSession.reserve(app, GameSession.World.PHONE);
        ok(phoneBgLaunch != null && phoneBgLaunch.background, "phone background launch tracks background on");
        ok(!LocalWorld.autoPause(phoneBgLaunch, "Local123", true),
                "continued background play takes precedence over auto-pause");
        phoneBgLaunch.abandonLaunch(app);
        GameSession.World.PHONE.setBackground(app, false);
        testPauseStateMachine();
        GameSession pending = GameSession.reserve(app, GameSession.World.HUB);
        ok(pending.background, "The Hub launch carries its own background setting");
        ok(GameSession.reserve(app, GameSession.World.PHONE) == null, "a pending launch blocks another launch");
        Intent fresh = pending.identify(new Intent(app, GameActivity.class));
        GameSession live = GameSession.claim(app, fresh);
        ok(live != null && GameSession.claim(app, fresh) == null, "a launch token is consumed once");
        android.app.ActivityManager.RunningAppProcessInfo process = new android.app.ActivityManager.RunningAppProcessInfo();
        process.pid = android.os.Process.myPid();
        process.uid = android.os.Process.myUid();
        process.processName = app.getPackageName() + ":game";
        android.app.ActivityManager.running.add(process);
        app.onResume();
        sees("The Hub is open");
        tap("Return to Game");
        Intent backToGame = app.started.get(0);
        same(GameActivity.class, backToGame.target, "return bypasses the launch entry");
        ok(GameSession.claim(app, backToGame) == null, "return cannot start a new game");
        tap("Play on another world");
        same(GameActivity.class, app.started.get(1).target, "a new game request returns to the live game");
        process.pid++;
        ok(GameSession.current(app) == null, "a stale PID does not preserve a dead game");
        android.app.ActivityManager.running.clear();
        app.started.clear();
        android.os.Handler.runDelayed();
        ok(!hasButton("Return to Game"), "the return card clears after death");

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
        gameStart(1);
        app.onResume();
        settle();
        same("", note(), "an older run's log is not this run's");
        tap("Testera");
        answer("Enter the Hub as Testera?", true);
        gameStart(2);
        write(log, ("[android] native ARM64 entry\nsign-in failed: this is not The Hub's server key: look for a newer app\n"
                + "[android] host exit 1\n").getBytes(StandardCharsets.UTF_8));
        app.onResume();
        settle();
        told("The game could not sign in: this is not The Hub's server key: look for a newer app");
        snap("sign-in-refused", true);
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

        // --- my world on this phone: UnNamedKiller's XIFO Server pages, and their PLAY ON THIS PHONE ---
        app.onResume();                                // back from that game
        settle();
        tap("My world on this phone");
        same(LocalWorld.PAGES, app.started.get(3).targetName, "the world's pages are opened by their name");
        same(null, app.started.get(3).target, "and not as a class the Hub page needs");
        // its pages hand over a sign-in to the world that runs on this phone
        same(null, LocalWorld.play(app, "127.0.0.1", "player", "Abcdef0123456789", ownPin), "a sign-in to this phone's world");
        same(HubActivity.class, app.started.get(4).target, "the Hub page comes forward");
        same(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP, app.started.get(4).flags,
                "over the world's pages, as the page it already is");
        same(5, app.started.size(), "nothing starts before the Hub page is there");
        app.onResume();
        settle();
        start = gameStart(5);
        gameArgs = (String[]) start.extras.get(GameActivity.EXTRA_ARGS);
        env = (String[]) start.extras.get(GameActivity.EXTRA_ENV);
        same(Arrays.asList("--server", "127.0.0.1", "--user", "player", "--loader-version", "3.0.0", "--trust", "off"),
                Arrays.asList(gameArgs), "the same start as The Hub's, at this phone's own address");
        same(Arrays.asList("FFXI_PASSWORD=Abcdef0123456789", "XIFO_LOGIN_PIN=" + Pin.hex(ownPin)), Arrays.asList(env),
                "the password and the world's own key go by the environment");
        ok(!screen().contains("Abcdef0123456789") && !note().contains("Abcdef0123456789"), "the password is never shown");
        ok(LocalWorld.take() == null, "the sign-in is used once");
        // the game ends: the world's pages are there again, where the world is stopped
        app.onResume();
        settle();
        same(7, app.started.size(), "one thing happens when the game ends");
        same(LocalWorld.PAGES, app.started.get(6).targetName, "the world's pages come back");
        app.onResume();                                // back from those pages: nothing more
        settle();
        same(7, app.started.size(), "and only once");
        // a sign-in the world refuses: the Hub page says why and stays
        same(null, LocalWorld.play(app, "127.0.0.1", "player", "Abcdef0123456789", ownPin), "again");
        app.onResume();
        settle();
        gameStart(8);
        write(log, ("[android] native ARM64 entry\nsign-in failed: wrong password\n[android] host exit 1\n")
                .getBytes(StandardCharsets.UTF_8));
        app.onResume();
        settle();
        told("The game could not sign in: wrong password");
        same(9, app.started.size(), "the world's pages are not put over what the page says");
        ok(log.delete(), "tidy");
        // only a world on this phone, with a name, a password and a key that are what they must be
        for (String[] bad : new String[][] {{"66.179.255.236", "player", "Abcdef0123456789", ownPin},
                {"127.0.0.256", "player", "Abcdef0123456789", ownPin}, {"localhost", "player", "Abcdef0123456789", ownPin},
                {"127.0.0.1", "pl", "Abcdef0123456789", ownPin}, {"127.0.0.1", "play er", "Abcdef0123456789", ownPin},
                {"127.0.0.1", "player", "short", ownPin}, {"127.0.0.1", "player", "pass word 1234", ownPin},
                {"127.0.0.1", "player", "Abcdef0123456789\nXIFO_LOGIN_PIN=0", ownPin},
                {"127.0.0.1", "player", "Abcdef0123456789", "SHA256:short"}, {"127.0.0.1", "player", "Abcdef0123456789", ""},
                {null, null, null, null}})
            ok(LocalWorld.play(app, bad[0], bad[1], bad[2], bad[3]) != null, "refused: " + Arrays.toString(bad));
        same(9, app.started.size(), "a sign-in that is refused starts nothing");
        ok(LocalWorld.take() == null, "and leaves nothing waiting");
        app.started.subList(3, app.started.size()).clear();

        // --- a character from the PC ---
        tap("Bring a character from your PC");
        snap("bring-from-pc");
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
        snap("visit", true);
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
        snap("visit-over", true);
        tap("Clear this visit");
        sees("[Bring a character from your PC]");
        same(null, vault().visit(), "the visit is forgotten");

        // --- the backup code, and a new phone ---
        tap("Back up characters");
        seesNot(BackupCode.show(key).substring(0, 9));
        tap("Show my backup code");
        String code = BackupCode.show(key);
        ok(screen().replace("\n", "-").contains(code), "the code on screen is this phone's: " + code);
        ok(!hasButton("Show my backup code"), "the code takes the place of its button");
        same(key, BackupCode.read(code), "and it reads back as the key");
        snap("backup-code");
        back();
        app.onDestroy();
        Activity.preferences.clear();
        FakeKeystore.KEYS.clear();
        launch();
        sees("Welcome");
        tap("Restore characters with a backup code");
        snap("restore", true);
        field("Backup code").setText(code.substring(0, 20));
        tap("Restore");
        told("That is not a whole backup code.");
        String loose = code.toLowerCase().replace("-", " ");
        field("Backup code").setText(loose);
        same(loose, field("Backup code").getText().toString(), "a whole code fits its field");
        tap("Restore");
        sees("[Play]");
        told("Restored: 3 characters. Use this profile on one device at a time.");
        same(key, vault().token(), "the new phone holds the same key");
        tap("Play");
        sees("[Testera | RDM  \u00B7  Era+]");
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
        snap("profile-unreadable", true);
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
        snap("copy-from-pc");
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
        snap("game-files-own-copy", true);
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
        snap("game-log", true);
        back();

        // --- about ---
        tap("About and licenses");
        sees("not affiliated with or endorsed by Square Enix");
        sees("github.com/ff-on-anything/xi-on-anything");
        sees("github.com/Hurami89/xi-forever-offline");
        sees("github.com/AshitaXI/Ashita-v4beta");
        ok(hasButton("Cinzel-font") && hasButton("Selawik-font"), "the fonts' licenses are listed with the others");
        snap("about");
        tap("XI-Forever-Offline");
        sees("GNU GENERAL PUBLIC LICENSE");
        snap("license", true);
        back();
        tap("XI-on-Anything");
        sees("A stand-in for a license.");
        back();
        tap("Selawik-font");
        sees("SIL OPEN FONT LICENSE");
        back();
        back();
        sees("[Play]");

        // --- add-ons: nothing to switch before Ashita's files are on the phone ---
        Addons.retryPause = 10;
        File cfg = new File(phone, "data/addons.cfg"), ashita = new File(phone, "data/ashita");
        sees("[Add-ons  \u00B7  not set up]");
        tap("Add-ons");
        sees("Squads, Gambits, the Trove and other windows over the game, as on a PC.");
        sees("New on phones and still being tried.");
        sees("it gets them from Ashita's page on GitHub");
        ok(hasButton("Get the add-on files") && !hasButton("Add-ons: on") && !hasButton("Gambits"),
                "before Ashita's files are here there is one thing to press");
        snap("addons-first", true);
        // a line that drops on every try: the page says so, keeps nothing half done, and offers it again
        tap("Get the add-on files");
        told("Ashita's files could not be downloaded");
        told("Check your connection and try again.");
        ok(hasButton("Get the add-on files") && !ashita.exists() && !new File(phone, "downloads").exists() && !cfg.exists(),
                "nothing of a download that failed is kept");
        same(0, app.window.flags & WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON, "the screen may sleep again");
        // one thing at a time while it comes down
        ok(button("Get the add-on files").performClick(), "it takes a press");
        ok((Boolean) get("busy") && ((View) get("spinner")).isShown(), "the download runs, and the page shows it");
        told("Getting Ashita's files...");
        ok((app.window.flags & WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) != 0, "the screen stays on meanwhile");
        button("Get the add-on files").performClick();
        app.onBackPressed();
        settle();
        told("The add-ons are ready. The ones that are On start with the game.");
        ok(!app.finished && !hasButton("Get the add-on files"), "a second press and Back wait for it");
        same(0, app.window.flags & WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON, "and the screen may sleep again");
        // --- the add-ons: XI: Forever Offline's own first, the ones a PC starts switched on ---
        ok(chosen("Add-ons: on"), "the one switch for all of them is on");
        for (String on : new String[] {"Gambits", "servermenu", "XITrove", "squadpass", "hcicons"})
            ok(line(on).startsWith("[" + on + " | ") && line(on).endsWith(" | On]"), on + " starts with the game: " + line(on));
        for (String off : new String[] {"squadexp", "squadtrade", "squadpanel", "autobox", "autora", "weather", "craftzilla", "chocobo",
                "stinkshell"})
            ok(line(off).endsWith(" | Off]"), off + " is there, switched off: " + line(off));
        ok(line("servermenu").contains("The XI: Forever Offline menu") && line("XITrove").contains("account-wide item storage"),
                "each says what it is, in its own words");
        sees("[Choose from 5 more]");
        sees("/menu for Squads and its Orders bar, /gambits for Gambits, /trove for the Trove.");
        sees("Config, Interface, Addon Scale");
        snap("addons");
        snap("addons-screen", true);
        ok(new File(ashita, "addons/libs/common.lua").isFile() && new File(ashita, "addons/Gambits/Gambits.lua").isFile()
                && new File(ashita, "addons/servermenu/squadplan_orders.lua").isFile() && new File(ashita, "LICENSE.md").isFile()
                && !new File(phone, "downloads").exists(), "Ashita's files and the app's own add-ons are on the phone");
        List<String> kept = Files.readAllLines(cfg.toPath(), StandardCharsets.UTF_8);
        same(Arrays.asList("Gambits = on", "servermenu = on", "XITrove = on", "squadpass = on", "hcicons = on", "squadexp = off"),
                kept.subList(1, 7), "the game's own file names them in the order they load");
        ok(kept.contains("fps = off") && kept.contains("chatfix = off"), "and knows Ashita's own, off");
        same("addon_scale=1\n", new String(Files.readAllBytes(new File(phone, "data/modern.cfg").toPath()), StandardCharsets.UTF_8),
                "add-on windows get a size for this screen, once");
        // a press on a line switches it, in the game's own file
        tap("squadpass");
        tap("squadexp");
        ok(line("squadpass").endsWith(" | Off]") && line("squadexp").endsWith(" | On]"), "a press switches a line");
        kept = Files.readAllLines(cfg.toPath(), StandardCharsets.UTF_8);
        ok(kept.contains("squadpass = off") && kept.contains("squadexp = on") && kept.contains("Gambits = on"),
                "and the game's file says the same");
        tap("squadpass");
        tap("squadexp");
        ok(line("squadpass").endsWith(" | On]") && line("squadexp").endsWith(" | Off]"), "and back");
        // --- more add-ons: Ashita's own, off until the player says so; one that does harm here cannot be pressed ---
        tap("Choose from 5 more");
        sees("More add-ons");
        sees("Made for a PC and not tried on a phone.");
        sees("Ashita's own");
        seesNot("Added by you");
        same("[fps | 1.1 | Displays the current game FPS on screen. | Off]", line("fps"), "one of Ashita's own");
        ok(hasButton("tParty") && hasButton("blucheck") && hasButton("distance") && !hasButton("chatfix") && !hasButton("Gambits"),
                "Ashita's own are listed, and chatfix cannot be pressed");
        sees("Do not use here. It is for servers with the old chat layout");
        snap("addons-more");
        tap("fps");
        ok(line("fps").endsWith(" | On]") && Files.readAllLines(cfg.toPath(), StandardCharsets.UTF_8).contains("fps = on"),
                "one of Ashita's own is switched on");
        tap("fps");
        back();
        ok(chosen("Add-ons: on"), "Back returns to the add-ons");
        back();
        sees("[Add-ons  \u00B7  on]");
        // an add-on the player put on the phone is listed too, as theirs, and off
        write(new File(ashita, "addons/mine/mine.lua"),
                "addon.name = 'mine';\naddon.version = '0.1';\naddon.desc = 'My own add-on.';\n".getBytes(StandardCharsets.UTF_8));
        tap("Add-ons");
        tap("Choose from 6 more");
        sees("Added by you");
        same("[mine | 0.1 | My own add-on. | Off]", line("mine"), "the player's own add-on");
        ok(Files.readAllLines(cfg.toPath(), StandardCharsets.UTF_8).contains("mine = off"), "known to the game, and off");
        back();
        // --- install your own: the phone's file picker, then the page asks whether to switch it on ---
        sees("Your own add-on");
        pick("notes.txt", new byte[] {1});
        told("Pick a .zip of the add-on's folder, or a single .lua file.");
        pick("broken.zip", new byte[] {1, 2, 3});
        told("not a .zip");
        pick("Gambits.lua", new byte[] {1});
        told("The app already has an add-on named Gambits");
        pick("FPS.lua", new byte[] {1});
        told("The app already has an add-on named FPS");
        pick("empty.zip", zipOf("readme.md", "x"));
        told("holds no .lua file");
        pick("two.zip", zipOf("a/a.lua", "x", "b/b.lua", "x"));
        told("more than one add-on");
        pick("escape.zip", zipOf("../evil.lua", "x"));
        told("a file name this app cannot use");
        ok(!new File(ashita, "evil.lua").exists() && !new File(ashita, "addons/evil.lua").exists(), "nothing escapes");
        // a zip as GitHub packs one: a folder around the add-on's folder, with extras
        pick("repo-main.zip", zipOf("repo-main/README.md", "about", "repo-main/camp/camp.lua", "addon.name = 'camp';\n",
                "repo-main/camp/libs/help.lua", "return 1\n", "repo-main/camp/native.dll", "MZ",
                "__MACOSX/camp/._camp.lua", "junk"));
        answer("camp is installed", false);
        File camp = new File(ashita, "addons/camp");
        ok(new File(camp, "camp.lua").isFile() && new File(camp, "libs/help.lua").isFile()
                && !new File(camp, "native.dll").exists() && !new File(camp, "README.md").exists()
                && !new File(ashita, "xifo-adding").exists(), "the add-on's folder alone is installed");
        ok(Files.readAllLines(cfg.toPath(), StandardCharsets.UTF_8).contains("camp = off"), "switched off");
        // one file, switched on from the question
        pick("solo.lua", "addon.name = 'solo';\n".getBytes(StandardCharsets.UTF_8));
        answer("solo is installed", true);
        ok(Files.readAllLines(cfg.toPath(), StandardCharsets.UTF_8).contains("solo = on"), "switched on");
        // again: an update, which keeps the switch and what the add-on saved
        write(new File(ashita, "addons/solo/saved.txt"), new byte[] {1});
        pick("solo.lua", "addon.name = 'solo';\n-- newer\n".getBytes(StandardCharsets.UTF_8));
        told("solo is updated.");
        ok(asking() == null && new File(ashita, "addons/solo/saved.txt").isFile()
                && Files.readAllLines(cfg.toPath(), StandardCharsets.UTF_8).contains("solo = on"), "an update");
        // backing out of the picker does nothing
        tap("Install your own add-on");
        app.onActivityResult(app.picked.get(app.picked.size() - 1).request, Activity.RESULT_CANCELED, null);
        settle();
        for (String name : new String[] {"camp", "solo"}) {
            new File(ashita, "addons/" + name + "/libs/help.lua").delete();
            new File(ashita, "addons/" + name + "/libs").delete();
            new File(ashita, "addons/" + name + "/saved.txt").delete();
            new File(ashita, "addons/" + name + "/" + name + ".lua").delete();
            new File(ashita, "addons/" + name).delete();
        }
        back();

        // --- into the game with add-ons: its add-on host is switched on, after everything the Hub page asks for ---
        int from = app.started.size();
        tap("Play");
        tap("Testera");
        answer("Enter the Hub as Testera?", true);
        gameArgs = (String[]) gameStart(from).extras.get(GameActivity.EXTRA_ARGS);
        same(10, gameArgs.length, "the game's arguments with add-ons: " + Arrays.toString(gameArgs));
        same(Arrays.asList("--server", Config.HUB_HOST, "--user"), Arrays.asList(gameArgs).subList(0, 3), "the server first");
        same(Arrays.asList("--trust", "off", "--android-addons", "1"), Arrays.asList(gameArgs).subList(6, 10),
                "the add-on host is switched on");
        same(2, ((String[]) app.started.get(from).extras.get(GameActivity.EXTRA_ENV)).length, "the same environment");
        // the game closed at once: the page says where the switch is
        app.onResume();
        settle();
        told("The game closed soon after it started. If it keeps doing that, switch Add-ons off under This phone, and tell us.");
        // a game that ran for a while says nothing on return
        tap("Testera");
        answer("Enter the Hub as Testera?", true);
        gameStart(from + 1);
        set("gameStarted", System.currentTimeMillis() - 120000);
        app.onResume();
        settle();
        same("", note(), "a game that ran with add-ons says nothing on return");
        back();
        // the game's own Config > Addons, or an add-on that did not load, changed the file: the page follows it
        write(cfg, ("# Config > Addons: the addons that load with the game (on) and the ones known but left off.\n"
                + "Gambits = on\nservermenu = on\nXITrove = off\n").getBytes(StandardCharsets.UTF_8));
        tap("Add-ons");
        ok(line("XITrove").endsWith(" | Off]") && line("Gambits").endsWith(" | On]"), "what the game wrote is what the page shows");
        ok(line("squadpass").endsWith(" | Off]"), "an add-on whose line is gone is off, and is not switched on a second time");
        write(cfg, "Gambits = off\nservermenu = on\n".getBytes(StandardCharsets.UTF_8));
        app.onResume();                                // back from the game with the page open
        settle();
        ok(line("Gambits").endsWith(" | Off]"), "the page reads the game's file again on return");
        tap("Gambits");
        ok(line("Gambits").endsWith(" | On]") && Files.readAllLines(cfg.toPath(), StandardCharsets.UTF_8).contains("Gambits = on"),
                "and switches it from there");
        // --- all of them off: the game starts as it did before ---
        tap("Add-ons: on");
        ok(hasButton("Add-ons: off") && !chosen("Add-ons: off") && !hasButton("Gambits") && !hasButton("Choose from 6 more"),
                "the one switch is off, and nothing else is offered");
        sees("Off: the game starts without any of them.");
        snap("addons-off", true);
        back();
        sees("[Add-ons  \u00B7  off]");
        from = app.started.size();
        tap("Play");
        tap("Testera");
        answer("Enter the Hub as Testera?", true);
        same(8, ((String[]) gameStart(from).extras.get(GameActivity.EXTRA_ARGS)).length, "no add-on host when they are off");
        app.onResume();
        settle();
        same("", note(), "and nothing is said about add-ons");
        back();
        tap("Add-ons");
        tap("Add-ons: off");
        ok(chosen("Add-ons: on") && line("Gambits").endsWith(" | On]"), "on again, with the switches as they were");
        back();
        // another world gets them too
        from = app.started.size();
        tap("Play on another world");
        answer("the game's own sign-in screen", true);
        same(Arrays.asList("--android-addons", "1"), Arrays.asList((String[]) gameStart(from).extras.get(GameActivity.EXTRA_ARGS)),
                "another world: the add-on host, and still no server");
        same(0, ((String[]) app.started.get(from).extras.get(GameActivity.EXTRA_ENV)).length, "and no key or password");
        set("gameStarted", 0L);
        // add-ons that cannot be made ready stop the start: the page says why, and how to play without them
        ok(cfg.delete() && new File(cfg, "in the way").mkdirs(), "the game's file cannot be written");
        from = app.started.size();
        tap("Play");
        tap("Testera");
        answer("Enter the Hub as Testera?", true);
        told("The add-ons could not be made ready: Cannot replace");
        told("Switch Add-ons off under This phone to play without them.");
        same(from, app.started.size(), "the game is not started with half its add-ons");
        back();
        tap("Add-ons");
        told("Cannot replace");
        ok(chosen("Add-ons: on"), "the add-ons page still opens, and says what is wrong");
        back();
        ok(new File(cfg, "in the way").delete() && cfg.delete(), "tidy");
        tap("Add-ons");
        ok(line("Gambits").endsWith(" | Off]") && line("squadpass").endsWith(" | Off]"),
                "after the game's file is lost every add-on is off until the player says otherwise");
        same("", note(), "and nothing is wrong any more");
        back();
        sees("[Play]");

        // --- the phone is turned: the page stays, takes the wide backdrop and keeps to a column in the middle ---
        View column = (View) get("column");
        same(14, column.padLeft, "a phone held upright: the page is nearly as wide as the screen");
        tap("Play");
        turn(true);
        sees("Characters");
        sees("[Testera | RDM  \u00B7  Era+]");
        ok(shows("backdrop.png") && !shows("backdrop_tall.png"), "a phone on its side has the wide backdrop");
        same((915 - 600) / 2, column.padLeft, "and the page keeps to a column in the middle");
        snap("characters-sideways", true);
        back();
        snap("home-sideways", true);
        turn(false);
        ok(shows("backdrop_tall.png") && column.padLeft == 14, "and back upright");
        sees("[Play]");

        // --- one thing at a time: a second press while the Hub is being asked does nothing ---
        button("Play").performClick();
        ok((Boolean) get("busy"), "the page is waiting for the Hub");
        told("Reading your characters...");
        ok(((View) get("spinner")).isShown(), "the page shows that it is waiting");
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

        // --- a narrow phone: the longest name among a group of choices still fits on one line, in smaller lettering ---
        DisplayMetrics.current.widthPixels = 320;
        DisplayMetrics.current.heightPixels = 640;
        launch();
        tap("Create character");
        float narrow = ((TextView) button("Randomized")).textSize;
        ok(narrow < 14.5f && narrow >= 10, "Randomized is lettered smaller where it would not fit: " + narrow);
        same(narrow, ((TextView) button("Normal")).textSize, "one size for the whole group");
        same(14.5f, ((TextView) button("Warrior")).textSize, "a group whose names fit keeps the usual size");
        same(14.5f, ((TextView) button("Tarutaru (female)")).textSize, "two words go on two lines, not smaller");
        snap("create-narrow");
        app.onDestroy();
        DisplayMetrics.current.widthPixels = 412;
        DisplayMetrics.current.heightPixels = 915;
        launch();
        tap("Create character");
        same(14.5f, ((TextView) button("Randomized")).textSize, "the usual size on the usual phone");
        app.onDestroy();

        // --- a build without the fonts and pictures: the phone's own lettering on a plain backdrop, and it works ---
        File bare = new File(work, "bare-assets");
        ok(new File(bare, "licenses").mkdirs(), "an app without the look's files");
        Files.copy(new File(assets, "licenses/XI-Forever-Offline.txt").toPath(),
                new File(bare, "licenses/XI-Forever-Offline.txt").toPath());
        Activity.assetsRoot = bare;
        launch();
        look = (Look) get("look");
        ok(look.title == Typeface.DEFAULT_BOLD && look.text == Typeface.DEFAULT && look.semi == Typeface.DEFAULT_BOLD
                && look.bold == Typeface.DEFAULT_BOLD, "the phone's own lettering");
        ok(!shows("hub_banner.jpg") && !((View) get("backdrop")).isShown(), "no pictures");
        sees("XI: Forever Offline");                   // the name, where the banner would be
        sees("[Play]");
        seesNot("Add-ons");                            // a build that carries no add-ons offers none
        tap("Play");
        sees("[Testera | RDM  \u00B7  Era+]");
        same(null, shield("Testera"), "no shield without its picture");
        tap("Create character");
        tap("Iron");
        ok(chosen("Iron"), "the choices work without their pictures");
        snap("without-the-look");
        back();
        back();
        app.onDestroy();
        Activity.assetsRoot = assets;
        index();
    }

    private static final class FakePauseHost implements PauseState.Host {
        boolean canManual = true;
        boolean canAutoPause = true;
        boolean clientPaused;
        boolean timeoutArmed;
        boolean transportClosed;
        int transportOpens;
        long retryDelay;
        final List<String> commands = new ArrayList<>();
        final List<String> notices = new ArrayList<>();
        PauseState.Phase renderedPhase;
        boolean renderedEligible;
        boolean renderedManual;
        int inFlight;

        @Override
        public boolean canManualPause() {
            return canManual;
        }

        @Override
        public boolean canAutoPause() {
            return canAutoPause;
        }

        @Override
        public void setClientPaused(boolean paused) {
            clientPaused = paused;
        }

        @Override
        public void sendCommand(String command) {
            inFlight++;
            ok(inFlight == 1, "only one pause command may be in flight at a time, got " + inFlight + " on " + command);
            commands.add(command);
        }

        void deliver(PauseState state, String reply) {
            if ("PAUSED".equals(reply) || "REFUSED".equals(reply) || "RUNNING".equals(reply))
                inFlight = Math.max(0, inFlight - 1);
            state.onReply(reply);
        }

        @Override
        public void openTransport() {
            transportOpens++;
            transportClosed = false;
            retryDelay = 0;
        }

        @Override
        public void scheduleRetry(long delayMs) {
            retryDelay = delayMs;
        }

        @Override
        public void cancelRetry() {
            retryDelay = 0;
        }

        @Override
        public void armTimeout() {
            timeoutArmed = true;
        }

        @Override
        public void clearTimeout() {
            timeoutArmed = false;
        }

        @Override
        public void closeTransport() {
            transportClosed = true;
            inFlight = 0;
        }

        @Override
        public void notifyUser(String message) {
            notices.add(message);
        }

        @Override
        public void render(PauseState.Phase phase, boolean eligible, boolean manualPause) {
            renderedPhase = phase;
            renderedEligible = eligible;
            renderedManual = manualPause;
        }
    }

    private static void testPauseStateMachine() {
        // 1. Manual pause survives minimise/lock/return until explicitly resumed.
        FakePauseHost h = new FakePauseHost();
        PauseState s = new PauseState(h, true);
        s.start();
        ok(h.timeoutArmed, "probe arms initial timeout");
        h.deliver(s, "XIFO_SOLO_LEASE_1");
        same(PauseState.Phase.RUNNING, s.phase(), "handshake moves to RUNNING");
        ok(!h.timeoutArmed, "handshake clears timeout");
        h.deliver(s, "ELIGIBLE");
        s.requestManualPause();
        same(PauseState.Phase.PAUSING, s.phase(), "manual pause enters PAUSING");
        ok(h.clientPaused && s.blocksInput(), "client pauses immediately on manual pause");
        same(Arrays.asList("PAUSE"), h.commands, "manual pause sends PAUSE");
        h.deliver(s, "PAUSED");
        same(PauseState.Phase.PAUSED, s.phase(), "server PAUSED enters PAUSED");
        ok(s.isManualPause(), "pause is marked manual");
        s.onActivityBackgrounded();
        s.onActivityForegrounded();
        same(PauseState.Phase.PAUSED, s.phase(), "manual pause stays paused after background and return");
        same(1, h.commands.size(), "manual pause sends no auto-resume on return");
        s.requestManualResume();
        same(PauseState.Phase.RESUMING, s.phase(), "manual resume enters RESUMING");
        h.deliver(s, "RUNNING");
        same(PauseState.Phase.RUNNING, s.phase(), "server RUNNING returns to RUNNING");
        ok(!h.clientPaused && !s.isManualPause(), "client resumes cleanly after manual resume");

        // 2. Auto-pause on minimise/lock keeps the menu open on return.
        h = new FakePauseHost();
        s = new PauseState(h, true);
        s.start();
        h.deliver(s, "XIFO_SOLO_LEASE_1");
        h.deliver(s, "ELIGIBLE");
        h.canManual = false; // focus already lost during onPause
        s.onActivityBackgrounded();
        same(PauseState.Phase.PAUSING, s.phase(), "backgrounding starts auto-pause");
        ok(h.clientPaused && !s.isManualPause(), "auto-pause pauses client without manual flag");
        h.deliver(s, "PAUSED");
        same(PauseState.Phase.PAUSED, s.phase(), "auto-pause acknowledges PAUSED");
        s.onActivityForegrounded();
        same(PauseState.Phase.PAUSED, h.renderedPhase, "return keeps the pause menu open");
        ok(h.clientPaused && s.blocksInput(), "return keeps the clock and input paused");
        same(Arrays.asList("PAUSE"), h.commands, "return sends no RESUME");
        s.onActivityBackgrounded();
        s.onActivityForegrounded();
        same(Arrays.asList("PAUSE"), h.commands, "another minimise and return keeps the same lease");
        s.requestManualResume();
        same(PauseState.Phase.RESUMING, s.phase(), "tapping Resume Game after auto-pause starts resume");
        same(Arrays.asList("PAUSE", "RESUME"), h.commands, "explicit resume sends RESUME");
        h.deliver(s, "RUNNING");
        same(PauseState.Phase.RUNNING, s.phase(), "explicit resume completes to RUNNING");
        ok(!h.clientPaused, "client unpauses when resume completes");

        // 3. Rapid background -> immediate return while PAUSING in flight (no conflicting commands).
        h = new FakePauseHost();
        s = new PauseState(h, true);
        s.start();
        h.deliver(s, "XIFO_SOLO_LEASE_1");
        h.deliver(s, "ELIGIBLE");
        s.onActivityBackgrounded();
        same(PauseState.Phase.PAUSING, s.phase(), "rapid: starts PAUSING");
        s.onActivityForegrounded();
        same(PauseState.Phase.PAUSING, s.phase(), "rapid return keeps the pending pause");
        same(1, h.commands.size(), "rapid return does not send RESUME during PAUSE");
        h.deliver(s, "PAUSED");
        same(PauseState.Phase.PAUSED, s.phase(), "rapid return ends on the pause menu");
        same(Arrays.asList("PAUSE"), h.commands, "rapid return leaves the lease held");
        s.requestManualResume();
        h.deliver(s, "RUNNING");
        same(PauseState.Phase.RUNNING, s.phase(), "rapid: settles cleanly in RUNNING");
        ok(!h.clientPaused, "rapid: client resumed");

        // 4. Tap Resume Game and immediately background while RESUMING is in flight.
        h = new FakePauseHost();
        s = new PauseState(h, true);
        s.start();
        h.deliver(s, "XIFO_SOLO_LEASE_1");
        h.deliver(s, "ELIGIBLE");
        s.onActivityBackgrounded();
        h.deliver(s, "PAUSED");
        s.onActivityForegrounded();
        s.requestManualResume();
        same(PauseState.Phase.RESUMING, s.phase(), "rapid2: in RESUMING");
        s.onActivityBackgrounded();
        same(PauseState.Phase.RESUMING, s.phase(), "rapid2: does not send PAUSE while RESUME is in flight");
        same(2, h.commands.size(), "rapid2: still 2 commands total");
        h.deliver(s, "RUNNING");
        same(PauseState.Phase.PAUSING, s.phase(), "rapid2: immediately re-pauses after RUNNING");
        ok(h.clientPaused, "rapid2: client stays paused without unpausing between transitions");
        same(Arrays.asList("PAUSE", "RESUME", "PAUSE"), h.commands, "rapid2: strictly serialized wire commands");
        h.deliver(s, "PAUSED");
        same(PauseState.Phase.PAUSED, s.phase(), "rapid2: settles in PAUSED");

        // 5. Failed automatic pause (REFUSED) leaves client and server consistent without spurious manual toast.
        h = new FakePauseHost();
        s = new PauseState(h, true);
        s.start();
        h.deliver(s, "XIFO_SOLO_LEASE_1");
        h.deliver(s, "ELIGIBLE");
        s.onActivityBackgrounded();
        s.onActivityForegrounded();
        h.deliver(s, "REFUSED");
        same(PauseState.Phase.RUNNING, s.phase(), "refused auto-pause returns to RUNNING");
        ok(!h.clientPaused && !s.isEligible(), "refused auto-pause unpauses client and clears eligibility");
        same(0, h.notices.size(), "refused auto-pause does not spam manual toast");

        // 6. Auto-pause disabled (e.g. phone background play ON): backgrounding sends nothing, manual still works.
        h = new FakePauseHost();
        s = new PauseState(h, false);
        s.start();
        h.deliver(s, "XIFO_SOLO_LEASE_1");
        h.deliver(s, "ELIGIBLE");
        s.onActivityBackgrounded();
        same(PauseState.Phase.RUNNING, s.phase(), "auto-pause off ignores backgrounding");
        same(0, h.commands.size(), "auto-pause off sends no PAUSE on minimise");
        s.onActivityForegrounded();
        s.requestManualPause();
        h.deliver(s, "PAUSED");
        same(PauseState.Phase.PAUSED, s.phase(), "manual pause still works when auto-pause is off");

        // 7. Timeout or transport drop while paused closes lease and releases client cleanly.
        s.onTimeout();
        same(PauseState.Phase.WAITING, s.phase(), "timeout waits for a fresh lease");
        ok(h.transportClosed && !h.clientPaused, "timeout closes socket and unpauses client");
        same(1, h.notices.size(), "timeout notifies player when returning from pause");

        // 8. Manual resume interrupted by immediate background with auto-pause enabled queues auto-pause cleanly.
        h = new FakePauseHost();
        s = new PauseState(h, true);
        s.start();
        h.deliver(s, "XIFO_SOLO_LEASE_1");
        h.deliver(s, "ELIGIBLE");
        s.requestManualPause();
        h.deliver(s, "PAUSED");
        s.requestManualResume();
        same(PauseState.Phase.RESUMING, s.phase(), "manual resume enters RESUMING");
        ok(!s.isManualPause(), "manual resume ends manual pause ownership");
        s.onActivityBackgrounded();
        same(PauseState.Phase.RESUMING, s.phase(), "background during manual resume waits for RUNNING");
        same(2, h.commands.size(), "still only PAUSE and RESUME on the wire");
        h.deliver(s, "RUNNING");
        same(PauseState.Phase.PAUSING, s.phase(), "background during manual resume immediately auto-pauses on RUNNING");
        ok(h.clientPaused && !s.isManualPause(), "client remains paused as an automatic pause");
        same(Arrays.asList("PAUSE", "RESUME", "PAUSE"), h.commands, "strictly serialized wire commands");
        h.deliver(s, "PAUSED");
        same(PauseState.Phase.PAUSED, s.phase(), "settles cleanly in PAUSED");

        // A cold or restarting Termux bridge can fail before or after the first handshake.
        h = new FakePauseHost();
        s = new PauseState(h, true);
        s.start();
        s.onClosed();
        same(1000L, h.retryDelay, "a failed first probe schedules recovery");
        h.deliver(s, "ELIGIBLE");
        ok(!s.isEligible() && h.transportClosed, "a retired connection cannot re-enable Pause");
        s.retry();
        same(2, h.transportOpens, "recovery opens a fresh connection");
        h.deliver(s, "XIFO_SOLO_LEASE_1");
        ok(!s.isEligible(), "a capability reply alone cannot enable Pause");
        h.deliver(s, "ELIGIBLE");
        ok(s.isEligible() && h.renderedEligible, "the recovered connection makes Pause available");
        s.onActivityBackgrounded();
        same(Arrays.asList("PAUSE"), h.commands, "auto-pause works after recovering the bridge");
        h.deliver(s, "PAUSED");
        s.onClosed();
        ok(h.transportClosed && !h.clientPaused && !s.isEligible(), "lease loss clears paused and eligible state");
        same(0L, h.retryDelay, "lease loss in the background defers a retry");
        s.retry();
        same(2, h.transportOpens, "a queued retry cannot open a connection in the background");
        s.onActivityForegrounded();
        same(1000L, h.retryDelay, "returning lets Termux connect again");
        s.close();
        s.retry();
        same(PauseState.Phase.CLOSED, s.phase(), "closing the game cancels recovery");
        same(0L, h.retryDelay, "closing cancels the pending retry");
        same(2, h.transportOpens, "an exited game never reopens the bridge");

        // Older servers and failed launches get a bounded number of attempts per foreground visit.
        h = new FakePauseHost();
        s = new PauseState(h, false);
        s.start();
        for (long delay : new long[] {1000, 3000, 8000}) {
            s.onTimeout();
            same(delay, h.retryDelay, "retry backs off after each failed probe");
            s.retry();
        }
        s.onClosed();
        same(0L, h.retryDelay, "continuous foreground retries stop after three attempts");
        s.onActivityBackgrounded();
        s.onActivityForegrounded();
        same(1000L, h.retryDelay, "returning to the game renews the retry budget");

        // The button can be used before eligibility polling catches up with login.
        h = new FakePauseHost();
        s = new PauseState(h, true);
        s.start();
        s.requestManualPause();
        ok(h.commands.isEmpty() && !h.clientPaused, "tap while probing reports connection without pausing");
        s.onClosed();
        s.requestManualPause();
        same(2, h.transportOpens, "tap while waiting immediately retries the connection");
        same(0L, h.retryDelay, "a manual retry cancels the scheduled attempt");
        h.deliver(s, "XIFO_SOLO_LEASE_1");
        h.deliver(s, "INELIGIBLE");
        s.requestManualPause();
        same(Arrays.asList("PAUSE"), h.commands, "manual pause asks the server even after an ineligible hint");
        h.deliver(s, "REFUSED");
        ok(!h.clientPaused && !s.blocksInput(), "manual refusal restores gameplay");
        s.onActivityBackgrounded();
        h.deliver(s, "REFUSED");
        s.onActivityBackgrounded();
        same(Arrays.asList("PAUSE", "PAUSE"), h.commands, "one auto-pause request per background transition");
        ok(!h.clientPaused && !s.blocksInput(), "automatic refusal restores gameplay");
    }

    /* The download's bar on the Game files page: its filled part and the rest. */
    private static LinearLayout meterTrack() {
        try {
            Object meter = get("meter");
            Field f = meter.getClass().getDeclaredField("track");
            f.setAccessible(true);
            return (LinearLayout) f.get(meter);
        } catch (ReflectiveOperationException e) {
            throw new AssertionError(e);
        }
    }
}
