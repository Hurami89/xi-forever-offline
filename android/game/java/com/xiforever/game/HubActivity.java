package com.xiforever.game;

import android.app.Activity;
import android.app.NotificationManager;
import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.Paint;
import android.graphics.Typeface;
import android.database.Cursor;
import android.graphics.drawable.BitmapDrawable;
import android.net.ConnectivityManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.OpenableColumns;
import android.provider.Settings;
import android.text.InputFilter;
import android.text.InputType;
import android.util.DisplayMetrics;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.view.inputmethod.InputMethodManager;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import com.rubymatrix.xionanything.BuildActivity;
import com.rubymatrix.xionanything.GameActivity;

import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.io.RandomAccessFile;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.util.ArrayDeque;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/*
 * The app's front door: the Hub pages the New 3DS client has (link this
 * device, characters, a visit from a PC by code, backup code), the game's
 * files, its add-ons, and the way into the game itself, which is XI on Anything's
 * GameActivity in a process of its own. This page signs nobody in: it asks
 * the Hub for a one-time game sign-in and hands it to the game as its
 * launcher does on a PC (--server, --user and FFXI_PASSWORD).
 *
 * What the pages look like is Look's: the XIFO app's Dark Fantasy look.
 */
public final class HubActivity extends Activity {
    private static final int MATCH = ViewGroup.LayoutParams.MATCH_PARENT, WRAP = ViewGroup.LayoutParams.WRAP_CONTENT;
    /* where a copy from a PC goes, on the phone's own storage */
    private static final String SHARED = "XIFO";
    /* one download at a time in this app, whichever page started it */
    private static final Object DOWNLOAD = new Object();

    private interface Job {
        /* off the main thread; returns what to do with the result on it */
        Runnable run() throws Exception;
    }

    /* One of a few choices, side by side: the chosen one is gold. */
    private final class Choice {
        private final TextView[] chips;
        private int picked;
        private Runnable changed;

        Choice(int count) {
            chips = new TextView[count];
        }

        /* The picture over an option. null leaves what is there. */
        void picture(int index, Bitmap picture) {
            if (picture == null)
                return;
            BitmapDrawable d = new BitmapDrawable(getResources(), picture);
            d.setBounds(0, 0, dp(40), dp(40));
            chips[index].setCompoundDrawables(null, d, null, null);
        }

        private void show(int index) {
            picked = index;
            for (int i = 0; i < chips.length; i++)
                chips[i].setSelected(i == index);
        }

        void pick(int index) {
            show(index);
            if (changed != null)
                changed.run();
        }
    }

    /* How far a download is: a gold bar in a dark track. */
    private final class Meter {
        private final LinearLayout track;
        private final View done, left;

        Meter() {
            track = new LinearLayout(HubActivity.this);
            track.setOrientation(LinearLayout.HORIZONTAL);
            track.setBackground(look.fill(0x99000000, Look.EDGE, 6));
            track.setPadding(dp(2), dp(2), dp(2), dp(2));
            track.setVisibility(View.GONE);
            done = new View(HubActivity.this);
            done.setBackground(look.fill(Look.AMBER, 0, 4));
            left = new View(HubActivity.this);
            track.addView(done, new LinearLayout.LayoutParams(0, MATCH, 0));
            track.addView(left, new LinearLayout.LayoutParams(0, MATCH, 1000));
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(MATCH, dp(14));
            lp.topMargin = dp(10);
            page.addView(track, lp);
        }

        void set(int thousandths) {
            int p = Math.max(0, Math.min(1000, thousandths));
            ((LinearLayout.LayoutParams) done.getLayoutParams()).weight = p;
            ((LinearLayout.LayoutParams) left.getLayoutParams()).weight = 1000 - p;
            track.requestLayout();
        }
    }

    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final ArrayDeque<Runnable> back = new ArrayDeque<>();
    private final SecureRandom random = new SecureRandom();
    private Look look;
    private FrameLayout frame;      // everything: the backdrop, the page, a question over it
    private ImageView backdrop;
    private ScrollView scroll;
    private LinearLayout column;    // the page's width: a column in the middle of a wide screen
    private LinearLayout root;      // the page
    private LinearLayout page;      // where the page is being drawn: the page itself, or the section last started
    private LinearLayout noteBar;
    private ProgressBar spinner;
    private TextView note;
    private View asking;            // a question over the page, or null
    private Vault vault;
    private HubApi hub;
    private Addons addons;
    private File base;
    private boolean busy, asked, waitingForAccess, resumed;
    private TextView notificationRow;
    /* when this page last started the game, to tell on return why it closed at once; 0 otherwise */
    private long gameStarted;
    /* whether that start had the game's add-on host on */
    private boolean gameHadAddons;
    /* the game was started in the world on this phone (LocalWorld): its pages come back when the game ends */
    private boolean gameInOwnWorld;
    private volatile boolean stop;
    private String latest;
    private List<HubApi.Character> roster = new ArrayList<>();
    private HubApi.Visit visit;
    private Runnable current;

    // ----- what the pages are built from -----
    private int dp(float v) {
        return look.dp(v);
    }

    /* Whether the page takes a press: not while the Hub is being asked, and not under a question. */
    private boolean idle() {
        return !busy && asking == null;
    }

    private LinearLayout.LayoutParams wide(float top) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(MATCH, WRAP);
        lp.topMargin = dp(top);
        return lp;
    }

    private TextView words(String s, float sp, int colour, Typeface face) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(colour);
        t.setTypeface(face);
        return t;
    }

    /* Things side by side. Each keeps its own height: their lettering is not lined up, which would add space. */
    private LinearLayout line() {
        LinearLayout l = new LinearLayout(this);
        l.setOrientation(LinearLayout.HORIZONTAL);
        l.setBaselineAligned(false);
        l.setGravity(Gravity.CENTER_VERTICAL);
        return l;
    }

    /* Lettering that sits on the backdrop itself: a soft dark edge keeps it readable over the picture. */
    private TextView onBackdrop(TextView t) {
        t.setShadowLayer(dp(3), 0, dp(1), 0xE6000000);
        return t;
    }

    private TextView text(String s, float sp, int colour) {
        TextView t = words(s, sp, colour, look.text);
        t.setLineSpacing(0, 1.12f);
        t.setPadding(0, dp(3), 0, dp(3));
        page.addView(t, wide(0));
        return t;
    }

    /* A small heading over a choice. */
    private void label(String s) {
        TextView t = words(s, 11.5f, Look.DIM, look.bold);
        t.setAllCaps(true);
        t.setLetterSpacing(0.08f);
        t.setPadding(dp(3), dp(8), 0, dp(3));
        page.addView(t, wide(0));
    }

    /* Text in a box of its own: a code, a log, a rule. */
    private TextView boxed(String s, float sp, int colour, boolean note) {
        TextView t = words(s, sp, colour, look.text);
        t.setLineSpacing(0, 1.12f);
        t.setBackground(note ? look.note() : look.pane(Look.EDGE));
        t.setPadding(dp(11), dp(9), dp(11), dp(9));
        page.addView(t, wide(8));
        return t;
    }

    /* The top of every page but the first: Back, and what the page is. */
    private void header(String title) {
        LinearLayout bar = line();
        TextView arrow = onBackdrop(words("\u2190", 24, Look.GOLD, Typeface.DEFAULT));
        arrow.setGravity(Gravity.CENTER);
        arrow.setMinimumWidth(dp(46));
        arrow.setMinimumHeight(dp(46));
        arrow.setBackground(look.pressed(null));
        arrow.setContentDescription("Back");
        arrow.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (asking == null)
                    onBackPressed();
            }
        });
        bar.addView(arrow, new LinearLayout.LayoutParams(WRAP, WRAP));
        TextView t = onBackdrop(words(title, 20, Look.GOLD, look.title));
        t.setLetterSpacing(0.03f);
        t.setPadding(dp(6), 0, 0, 0);
        bar.addView(t, new LinearLayout.LayoutParams(0, WRAP, 1));
        root.addView(bar, wide(0));
        page = root;
    }

    /* Starts a section in the page: what is drawn next goes into it. An empty title leaves its title line out. */
    private LinearLayout card(String title) {
        return card(title, root);
    }

    private LinearLayout card(String title, LinearLayout into) {
        LinearLayout win = new LinearLayout(this);
        win.setOrientation(LinearLayout.VERTICAL);
        win.setBackground(look.section());
        win.setPadding(dp(1), dp(1), dp(1), dp(1));
        if (!title.isEmpty()) {
            LinearLayout top = line();
            top.setBackground(look.sectionTitle());
            top.setPadding(dp(16), 0, dp(12), 0);
            top.setMinimumHeight(dp(42));
            View jewel = new View(this);
            jewel.setBackground(look.jewel());
            jewel.setRotation(45);
            LinearLayout.LayoutParams jp = new LinearLayout.LayoutParams(dp(7), dp(7));
            jp.rightMargin = dp(11);
            top.addView(jewel, jp);
            TextView t = words(title, 15, Look.GOLD, look.title);
            t.setLetterSpacing(0.04f);
            t.setPadding(0, dp(9), 0, dp(9));
            top.addView(t, new LinearLayout.LayoutParams(0, WRAP, 1));
            win.addView(top, new LinearLayout.LayoutParams(MATCH, WRAP));
            View rule = new View(this);
            rule.setBackgroundColor(Look.LINE);
            win.addView(rule, new LinearLayout.LayoutParams(MATCH, dp(1)));
        }
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(12), dp(8), dp(12), dp(12));
        win.addView(body, new LinearLayout.LayoutParams(MATCH, WRAP));
        into.addView(win, wide(12));
        page = body;
        return win;
    }

    /* A button. answer: it answers the question over the page, so that question does not hold it. */
    private TextView make(String label, boolean main, final boolean answer, final Runnable action) {
        TextView b = words(label, main ? 17 : 16, main ? Look.DARK_INK : Look.GOLD, main ? look.bold : look.semi);
        b.setGravity(Gravity.CENTER);
        b.setMinimumHeight(dp(main ? 52 : 48));
        b.setBackground(look.button(main));
        b.setPadding(dp(14), dp(10), dp(14), dp(10));
        b.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (answer ? !busy : idle())
                    action.run();
            }
        });
        return b;
    }

    /* The one thing a page is for: gold. */
    private TextView primary(String label, Runnable action) {
        TextView b = make(label, true, false, action);
        page.addView(b, wide(8));
        return b;
    }

    private TextView button(String label, Runnable action) {
        TextView b = make(label, false, false, action);
        page.addView(b, wide(8));
        return b;
    }

    /* A quiet line to somewhere else, under a hairline unless it is the first thing in its section. */
    private TextView row(String label, final Runnable action) {
        if (page.getChildCount() > 0) {
            View rule = new View(this);
            rule.setBackgroundColor(Look.LINE);
            LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(MATCH, dp(1));
            rp.topMargin = dp(6);
            page.addView(rule, rp);
        }
        LinearLayout r = line();
        r.setMinimumHeight(dp(46));
        r.setBackground(look.pressed(null));
        r.setPadding(dp(4), 0, dp(2), 0);
        TextView title = words(label, 15.5f, Look.INK, look.text);
        r.addView(title, new LinearLayout.LayoutParams(0, WRAP, 1));
        r.addView(words("\u203A", 22, Look.DIM, Typeface.DEFAULT), new LinearLayout.LayoutParams(WRAP, WRAP));
        r.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (idle())
                    action.run();
            }
        });
        page.addView(r, wide(0));
        return title;
    }

    private EditText field(String hint, int most, int type) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setSingleLine(true);
        e.setInputType(type);
        e.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        e.setTypeface(look.text);
        e.setTextColor(Look.INK);
        e.setHintTextColor(Look.HINT);
        e.setFilters(new InputFilter[] {new InputFilter.LengthFilter(most)});
        e.setBackground(look.field());
        e.setPadding(dp(12), dp(11), dp(12), dp(11));
        e.setTextCursorDrawable(look.caret());
        e.setHighlightColor(0x66F6D499);
        page.addView(e, wide(6));
        return e;
    }

    /* How far the page's sections are from the screen's sides: a column in the middle of a wide screen. */
    private int side() {
        return Math.max(dp(14), (getResources().getDisplayMetrics().widthPixels - dp(600)) / 2);
    }

    /*
     * The size of lettering, in sp, at which the longest single word of these choices still fits its place
     * with `across` of them to a line. A word that does not fit is cut in two by the phone ("Randomize / d"),
     * which a narrow screen or large lettering in the phone's settings would do at the usual size.
     */
    private float fitted(String[] options, float sp, Typeface face, int across) {
        DisplayMetrics screen = getResources().getDisplayMetrics();
        // a section's inside (its edge and padding, 13dp a side), shared by the choices (3dp around, 4dp inside)
        float room = (screen.widthPixels - 2 * side() - dp(26)) / (float) across - dp(14);
        Paint paint = new Paint();
        paint.setTypeface(face);
        paint.setTextSize(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, sp, screen));
        float widest = 0;
        for (String option : options)
            for (String word : option.split(" "))
                widest = Math.max(widest, paint.measureText(word));
        // a little under an exact fit: lettering is laid out in whole pixels
        return widest <= room || widest <= 0 ? sp : Math.max(10, sp * room / widest * 0.96f);
    }

    /* A few choices side by side, `across` to a line, the picked one gold. icons: a picture over each, or null. */
    private Choice choice(String heading, String[] options, int picked, int across, Bitmap[] icons) {
        if (!heading.isEmpty())
            label(heading);
        final Choice c = new Choice(options.length);
        float size = fitted(options, 14.5f, look.semi, across);
        LinearLayout l = null;
        for (int i = 0; i < options.length; i++) {
            if (i % across == 0) {
                l = new LinearLayout(this);
                l.setOrientation(LinearLayout.HORIZONTAL);
                l.setBaselineAligned(false);
                page.addView(l, wide(0));
            }
            final int index = i;
            TextView chip = words(options[i], size, Look.INK, look.semi);
            chip.setTextColor(look.chipInk());
            chip.setGravity(Gravity.CENTER);
            chip.setMinimumHeight(dp(44));
            chip.setBackground(look.chip());
            chip.setPadding(dp(4), dp(6), dp(4), dp(6));
            if (icons != null) {
                chip.setCompoundDrawablePadding(dp(2));
                chip.setMinimumHeight(dp(82));
            }
            chip.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    if (idle())
                        c.pick(index);
                }
            });
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, MATCH, 1);
            lp.setMargins(dp(3), dp(3), dp(3), dp(3));
            l.addView(chip, lp);
            c.chips[i] = chip;
            if (icons != null)
                c.picture(i, icons[i]);
        }
        // a short last line keeps the width of the others
        for (int i = options.length; i % across != 0; i++) {
            LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, 1, 1);
            lp.setMargins(dp(3), 0, dp(3), 0);
            l.addView(new View(this), lp);
        }
        c.show(picked);
        return c;
    }

    /* Something to switch on or off: gold when it is on. */
    private TextView toggle(final Runnable changed) {
        final TextView t = words("", 15, Look.INK, look.semi);
        t.setTextColor(look.chipInk());
        t.setGravity(Gravity.CENTER);
        t.setMinimumHeight(dp(44));
        t.setBackground(look.chip());
        t.setPadding(dp(8), dp(6), dp(8), dp(6));
        t.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (!idle())
                    return;
                t.setSelected(!t.isSelected());
                changed.run();
            }
        });
        LinearLayout.LayoutParams lp = wide(5);
        lp.leftMargin = dp(3);
        lp.rightMargin = dp(3);
        page.addView(t, lp);
        return t;
    }

    /* What the page has to say, over the bottom of the screen, with a wheel while the Hub is being asked. */
    private void say(String s) {
        boolean some = s != null && !s.isEmpty();
        note.setText(some ? s : "");
        spinner.setVisibility(busy ? View.VISIBLE : View.GONE);
        noteBar.setVisibility(some || busy ? View.VISIBLE : View.GONE);
    }

    /* A question over the page: `yes` does it, Go back (or Back) leaves it. */
    private void confirm(String question, String yes, final Runnable action) {
        if (asking != null)
            return;
        InputMethodManager keys = (InputMethodManager) getSystemService(Context.INPUT_METHOD_SERVICE);
        if (keys != null)
            keys.hideSoftInputFromWindow(frame.getWindowToken(), 0); // the question sits where the keyboard was
        FrameLayout veil = new FrameLayout(this);
        veil.setBackgroundColor(Look.VEIL);
        veil.setClickable(true); // nothing under it can be pressed
        veil.setPadding(dp(18), dp(40), dp(18), dp(40)); // clear of the screen's edges and the system's bars
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setBackground(look.fill(Look.WIN, Look.STEEL, 13));
        box.setPadding(dp(18), dp(16), dp(18), dp(16));
        TextView q = words(question, 16, Look.INK, look.text);
        q.setLineSpacing(0, 1.15f);
        // on a screen too small for the whole question its words scroll and the answers stay in sight
        ScrollView lines = new ScrollView(this);
        lines.addView(q, new ScrollView.LayoutParams(MATCH, WRAP));
        box.addView(lines, new LinearLayout.LayoutParams(MATCH, WRAP, 1));
        LinearLayout answers = new LinearLayout(this);
        answers.setOrientation(LinearLayout.HORIZONTAL);
        answers.setBaselineAligned(false);
        TextView no = make("Go back", false, true, new Runnable() {
            @Override
            public void run() {
                answered();
            }
        });
        TextView go = make(yes, true, true, new Runnable() {
            @Override
            public void run() {
                answered();
                action.run();
            }
        });
        LinearLayout.LayoutParams left = new LinearLayout.LayoutParams(0, MATCH, 1);
        left.rightMargin = dp(10);
        answers.addView(no, left);
        answers.addView(go, new LinearLayout.LayoutParams(0, MATCH, 1));
        LinearLayout.LayoutParams ap = new LinearLayout.LayoutParams(MATCH, WRAP);
        ap.topMargin = dp(16);
        box.addView(answers, ap);
        int width = Math.min(dp(400), getResources().getDisplayMetrics().widthPixels - dp(36));
        veil.addView(box, new FrameLayout.LayoutParams(width, WRAP, Gravity.CENTER));
        frame.addView(veil, new FrameLayout.LayoutParams(MATCH, MATCH));
        asking = veil;
        no.requestFocus(); // for a controller or a keyboard; a finger needs no focus and this does nothing then
    }

    private void answered() {
        if (asking != null)
            frame.removeView(asking);
        asking = null;
    }

    /* Shows a page. `again` draws it; Back returns to the page shown before. */
    private void open(Runnable again) {
        if (current != null)
            back.push(current);
        show(again);
    }

    private void show(Runnable again) {
        current = again;
        answered();
        root.removeAllViews();
        page = root;
        say("");
        again.run();
        page = root;
        scroll.scrollTo(0, 0);
    }

    private void home() {
        back.clear();
        current = null;
        show(vault.state() == Vault.UNREADABLE ? lockedPage : vault.token() == null ? welcomePage : homePage);
    }

    /* Runs a job off the main thread, with the page's buttons held meanwhile. */
    private void work(String doing, final Job job) {
        work(doing, null, job);
    }

    private void work(String doing, GameSession launch, final Job job) {
        if (busy) {
            if (launch != null)
                launch.abandonLaunch(this);
            return;
        }
        busy = true;
        say(doing);
        worker.execute(new Runnable() {
            @Override
            public void run() {
                Runnable after;
                try {
                    after = job.run();
                } catch (final HubException e) {
                    if (launch != null)
                        launch.abandonLaunch(HubActivity.this);
                    after = new Runnable() {
                        @Override
                        public void run() {
                            say(e.say());
                        }
                    };
                } catch (final Exception e) {
                    if (launch != null)
                        launch.abandonLaunch(HubActivity.this);
                    after = new Runnable() {
                        @Override
                        public void run() {
                            say(e.getMessage() == null ? "That did not work. Try again." : e.getMessage());
                        }
                    };
                }
                final Runnable then = after;
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        busy = false;
                        say("");
                        if (!isFinishing() && !isDestroyed() && then != null)
                            then.run();
                        else if (launch != null)
                            launch.abandonLaunch(HubActivity.this);
                        acceptOwnWorld();
                    }
                });
            }
        });
    }

    // ----- the game's files -----
    /* The folder holding FINAL FANTASY XI when the player put a copy on the phone's storage, else null. */
    private File chosenFolder() {
        File marker = new File(base, "game-dir.txt");
        if (!marker.isFile())
            return null;
        try (RandomAccessFile f = new RandomAccessFile(marker, "r")) {
            String line = f.readLine();
            return line == null || line.trim().isEmpty() ? null : new File(line.trim());
        } catch (IOException e) {
            return null;
        }
    }

    private boolean canReadAnywhere() {
        if (Build.VERSION.SDK_INT >= 30)
            return Environment.isExternalStorageManager();
        return checkSelfPermission(android.Manifest.permission.READ_EXTERNAL_STORAGE)
                == PackageManager.PERMISSION_GRANTED;
    }

    /* null when the game can start, else what is missing, in a line. */
    private String gameProblem() {
        File chosen = chosenFolder();
        if (chosen != null && !canReadAnywhere())
            return "Allow All files access so the app can read the game in " + chosen.getName() + ".";
        File game = new File(chosen != null ? chosen : base, GameFiles.GAME_DIR);
        String build = GameFiles.installedBuild(game);
        if (build == null)
            return "The game's files are not on this phone yet.";
        if (!Config.GAME_BUILD.equals(build))
            return "The game on this phone is the " + build + " version. This app plays " + Config.GAME_BUILD
                    + ": look for a newer app, or get the files again.";
        if (chosen == null && GameFiles.installedTag(base) == null)
            return "The game's files are not all here yet. Open Game files and press Download.";
        return null;
    }

    /* The game's arguments: the era files beside it, what the page asks for, then what its add-ons need. */
    private String[] gameArgs(String[] addonArgs, String... extra) {
        List<String> args = new ArrayList<>();
        File dats = new File(base, "dats");
        if (dats.isDirectory()) {
            args.add("--dats");
            args.add(dats.getPath());
        }
        for (String a : extra)
            args.add(a);
        for (String a : addonArgs)
            args.add(a);
        return args.toArray(new String[0]);
    }

    /* How large add-on windows are drawn the first time, for this screen. */
    private float addonScale() {
        DisplayMetrics screen = getResources().getDisplayMetrics();
        return Addons.scaleFor(screen.widthPixels, screen.heightPixels, screen.density);
    }

    /*
     * What the game is started with for its add-ons: nothing while they are off or Ashita's files are not here,
     * else its add-on host switched on. Off the main thread: it first puts the app's own add-ons in place.
     */
    private String[] addonArgs(float scale) throws IOException {
        if (!addons.playing())
            return new String[0];
        try {
            addons.sync(scale);
        } catch (IOException e) {
            String why = e.getMessage() == null ? "this phone could not write them" : e.getMessage();
            throw new IOException("The add-ons could not be made ready: " + why.replaceAll("\\.$", "")
                    + ". Switch Add-ons off under This phone to play without them.", e);
        }
        return new String[] {"--android-addons", "1"};
    }

    private void startGame(GameSession launch, String[] args, String[] env) {
        String problem = gameProblem();
        if (problem != null || !launch.canLaunch(this)) {
            launch.abandonLaunch(this);
            say(problem != null ? problem : "The game is no longer opening. Press Play again.");
            return;
        }
        try {
            startActivity(launch.identify(new Intent(this, BuildActivity.class).putExtra(GameActivity.EXTRA_ARGS, args)
                    .putExtra(GameActivity.EXTRA_ENV, env).putExtra(GameActivity.EXTRA_BUILD, Config.GAME_BUILD)));
            gameHadAddons = java.util.Arrays.asList(args).contains("--android-addons");
            gameInOwnWorld = launch.world == GameSession.World.PHONE;
            gameStarted = System.currentTimeMillis();
        } catch (RuntimeException e) {
            launch.abandonLaunch(this);
            say("The game could not open. Try again.");
        }
    }

    /*
     * Why the game's last run could not sign in, from its own log ("sign-in failed: ..."), or null. The game
     * signs in before it loads anything and closes when it is refused, so without this the Hub page would
     * come back with no word. Only a log written since `since` counts.
     */
    private String signInProblem(long since) {
        File log = new File(new File(base, "data"), "host64.log");
        if (!log.isFile() || log.lastModified() + 2000 < since)
            return null;
        try (RandomAccessFile f = new RandomAccessFile(log, "r")) {
            long from = Math.max(0, f.length() - 12000);
            f.seek(from);
            byte[] raw = new byte[(int) (f.length() - from)];
            f.readFully(raw);
            String tail = new String(raw, StandardCharsets.UTF_8);
            String mark = "sign-in failed: ";
            int at = tail.lastIndexOf(mark);
            if (at < 0)
                return null;
            int end = tail.indexOf('\n', at);
            String why = tail.substring(at + mark.length(), end < 0 ? tail.length() : end).trim();
            if (why.length() > 160)
                why = why.substring(0, 160);
            return why.isEmpty() ? null : "The game could not sign in: " + why;
        } catch (IOException e) {
            return null;
        }
    }

    private void enterHub(GameSession launch, HubApi.Ticket t, String[] addonArgs) {
        // every link the game makes must show the Hub's key (XIFO_LOGIN_PIN), and its lobby must be the TLS one
        // (loader 3). --trust off: no "trust this computer" token is asked for, the sign-in is used once.
        startGame(launch, gameArgs(addonArgs, "--server", Config.HUB_HOST, "--user", t.login, "--loader-version", "3.0.0",
                "--trust", "off"),
                new String[] {"FFXI_PASSWORD=" + t.password, "XIFO_LOGIN_PIN=" + Pin.hex(Config.HUB_PIN)});
    }

    /*
     * The world on this phone (My world on this phone: UnNamedKiller's XIFO Server pages, LocalWorld): the same
     * start as The Hub's, with that world's address, account and key.
     */
    private void enterOwnWorld(final LocalWorld.SignIn s) {
        String problem = gameProblem();
        if (problem != null) {
            s.launch.abandonLaunch(this);
            say(problem + " Get the game's files under Game files, then press PLAY ON THIS PHONE again.");
            return;
        }
        final float scale = addonScale();
        work("Starting the game...", s.launch, new Job() {
            @Override
            public Runnable run() throws Exception {
                final String[] addonArgs = addonArgs(scale);
                return new Runnable() {
                    @Override
                    public void run() {
                        startGame(s.launch, gameArgs(addonArgs, "--server", s.host, "--user", s.login, "--loader-version",
                                "3.0.0", "--trust", "off"),
                                new String[] {"FFXI_PASSWORD=" + s.password, "XIFO_LOGIN_PIN=" + Pin.hex(s.pin)});
                    }
                };
            }
        });
    }

    /* XIFO Server's pages, by name: a build without them says so instead of stopping. */
    private void openOwnWorld() {
        try {
            startActivity(new Intent().setClassName(this, LocalWorld.PAGES));
        } catch (RuntimeException e) {
            say("This build has no pages for a world on this phone.");
        }
    }

    // ----- pages -----
    private void banner() {
        Bitmap picture = look.picture("xifo/hub_banner.jpg");
        if (picture == null) { // a build without the picture
            TextView t = onBackdrop(words("XI: Forever Offline", 22, Look.GOLD, look.title));
            t.setGravity(Gravity.CENTER);
            t.setPadding(0, dp(18), 0, dp(8));
            root.addView(t, wide(0));
            return;
        }
        FrameLayout rim = new FrameLayout(this);
        rim.setBackground(look.fill(Look.STEEL, 0, 13));
        rim.setPadding(dp(1), dp(1), dp(1), dp(1));
        ImageView v = new ImageView(this);
        v.setImageBitmap(picture);
        v.setAdjustViewBounds(true);
        v.setScaleType(ImageView.ScaleType.FIT_CENTER);
        v.setBackground(look.fill(Look.NIGHT, 0, 12));
        v.setClipToOutline(true);
        rim.addView(v, new FrameLayout.LayoutParams(MATCH, WRAP));
        root.addView(rim, wide(4));
    }

    /* This phone: whether the game's files are here, and the ways out of the Hub's pages. */
    private void footer() {
        card("This phone");
        String problem = gameProblem();
        LinearLayout status = line();
        View dot = new View(this);
        dot.setBackground(look.dot(problem == null ? Look.GREEN : Look.AMBER));
        LinearLayout.LayoutParams dotAt = new LinearLayout.LayoutParams(dp(10), dp(10));
        dotAt.leftMargin = dp(3);
        dotAt.rightMargin = dp(10);
        status.addView(dot, dotAt);
        TextView said = words(problem == null ? "Game files: ready (" + Config.GAME_BUILD + ")" : problem, 14.5f,
                problem == null ? Look.INK : Look.NOTE_INK, look.text);
        said.setLineSpacing(0, 1.12f);
        status.addView(said, new LinearLayout.LayoutParams(0, WRAP, 1));
        page.addView(status, wide(5));
        button("Game files", new Runnable() {
            @Override
            public void run() {
                open(filesPage);
            }
        });
        if (addons.packed())
            row("Add-ons  \u00B7  " + addons.state(), new Runnable() {
                @Override
                public void run() {
                    openAddons(true);
                }
            });
        row("Background play", new Runnable() {
            @Override
            public void run() {
                open(gameplayPage);
            }
        });
        row("My world on this phone", new Runnable() {
            @Override
            public void run() {
                openOwnWorld();
            }
        });
        row("Play on another world", new Runnable() {
            @Override
            public void run() {
                if (GameSession.blockNewGame(HubActivity.this))
                    return;
                confirm("This opens the game's own sign-in screen, for a world on your PC or another server. "
                        + "You need that world's address, account and password.", "Open", new Runnable() {
                            @Override
                            public void run() {
                                if (gameProblem() != null) {
                                    say(gameProblem());
                                    return;
                                }
                                final GameSession launch = GameSession.prepareLaunch(HubActivity.this, GameSession.World.OTHER);
                                if (launch == null)
                                    return;
                                final float scale = addonScale();
                                work("Starting the game...", launch, new Job() {
                                    @Override
                                    public Runnable run() throws Exception {
                                        final String[] addonArgs = addonArgs(scale);
                                        return new Runnable() {
                                            @Override
                                            public void run() {
                                                startGame(launch, gameArgs(addonArgs), new String[0]);
                                            }
                                        };
                                    }
                                });
                            }
                        });
            }
        });
        row("Game log", new Runnable() {
            @Override
            public void run() {
                open(logPage);
            }
        });
        row("About and licenses", new Runnable() {
            @Override
            public void run() {
                open(aboutPage);
            }
        });
        page = root;
        boolean newer = HubApi.newer(latest, Config.VERSION);
        String version = "TEST build " + Config.VERSION;
        if (newer)
            version += "   -   The Hub runs " + latest + ": get the newer app from xiforever.com.";
        TextView v = onBackdrop(text(version, 12, newer ? Look.GOLD : Look.DIM));
        v.setGravity(Gravity.CENTER);
        v.setPadding(0, dp(14), 0, dp(2));
    }

    private final Runnable gameplayPage = new Runnable() {
        @Override
        public void run() {
            header("Background play");
            card("Continue playing in the background");
            text("Changes apply when you next open the game. Android may still close a game left in the background.",
                    15, Look.INK);
            for (GameSession.World world : GameSession.World.values()) {
                boolean enabled = world.background(HubActivity.this);
                row(world.label + (enabled ? "  \u00B7  On" : "  \u00B7  Off"), new Runnable() {
                    @Override
                    public void run() {
                        if (!world.setBackground(HubActivity.this, !enabled)) {
                            say("The gameplay setting could not be saved.");
                            return;
                        }
                        show(gameplayPage);
                        if (!enabled)
                            promptForGameplayNotifications();
                    }
                });
            }
            notificationRow = row(notificationLabel(), new Runnable() {
                @Override
                public void run() {
                    try {
                        startActivity(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                                .putExtra(Settings.EXTRA_APP_PACKAGE, getPackageName()));
                    } catch (RuntimeException e) {
                        say("Open Android Settings and look for XIFO Hub under Notifications.");
                    }
                }
            });
        }
    };

    private String notificationLabel() {
        NotificationManager notifications = getSystemService(NotificationManager.class);
        if (notifications == null)
            return "Notification settings";
        return notifications.areNotificationsEnabled() ? "Notifications  \u00B7  Allowed" : "Notifications  \u00B7  Blocked";
    }

    private void promptForGameplayNotifications() {
        String permission = "android.permission.POST_NOTIFICATIONS";
        if (Build.VERSION.SDK_INT < 33 || checkSelfPermission(permission) == PackageManager.PERMISSION_GRANTED)
            return;
        android.content.SharedPreferences prefs = getSharedPreferences("gameplay", MODE_PRIVATE);
        if (!prefs.getBoolean("notification_prompted", false)
                && prefs.edit().putBoolean("notification_prompted", true).commit()) {
            try {
                requestPermissions(new String[] {permission}, 4104);
            } catch (RuntimeException e) {
                say("Open Android Settings and look for XIFO Hub under Notifications.");
            }
        }
    }

    private void sessionCard() {
        GameSession live = GameSession.current(this);
        if (live == null)
            return;
        card(live.isStarting() ? "Opening the game" : live.world.label + " is open");
        if (live.isStarting())
            return;
        primary("Return to Game", new Runnable() {
            @Override
            public void run() {
                if (live.isCurrentGame(HubActivity.this))
                    startActivity(live.returnIntent(HubActivity.this));
                else
                    gameAlreadyClosed();
            }
        });
        row("Exit Game", new Runnable() {
            @Override
            public void run() {
                if (!live.isCurrentGame(HubActivity.this)) {
                    gameAlreadyClosed();
                    return;
                }
                confirm("Close the current game?", "Exit Game", new Runnable() {
                    @Override
                    public void run() {
                        if (!ClientForegroundService.requestExit(HubActivity.this, live))
                            gameAlreadyClosed();
                    }
                });
            }
        });
    }

    private void gameAlreadyClosed() {
        refreshSessionCard();
        say("That game has already closed.");
    }

    private final Runnable welcomePage = new Runnable() {
        @Override
        public void run() {
            banner();
            sessionCard();
            card("Welcome");
            text("Play XI: Forever Offline on The Hub from this phone. Make characters here, or bring one over "
                    + "from your PC.", 16, Look.INK);
            primary("Link this phone to The Hub", new Runnable() {
                @Override
                public void run() {
                    confirm("This makes a private profile for this phone on The Hub. New here? Start with this.",
                            "Link", new Runnable() {
                                @Override
                                public void run() {
                                    register();
                                }
                            });
                }
            });
            button("Restore characters with a backup code", new Runnable() {
                @Override
                public void run() {
                    open(restorePage);
                }
            });
            footer();
        }
    };

    private final Runnable lockedPage = new Runnable() {
        @Override
        public void run() {
            banner();
            sessionCard();
            card("This phone's profile can't be read");
            text("It was made on another phone, or it is damaged. Nothing is lost on The Hub: bring your "
                    + "characters back with the backup code you saved.", 16, Look.INK);
            primary("Restore characters with a backup code", new Runnable() {
                @Override
                public void run() {
                    open(restorePage);
                }
            });
            footer();
        }
    };

    private final Runnable homePage = new Runnable() {
        @Override
        public void run() {
            banner();
            sessionCard();
            card("The Hub");
            primary("Play", new Runnable() {
                @Override
                public void run() {
                    if (!GameSession.blockNewGame(HubActivity.this))
                        loadRoster(true);
                }
            });
            button("Create character", new Runnable() {
                @Override
                public void run() {
                    open(createPage);
                }
            });
            button(vault.visit() != null ? "Your PC character's visit" : "Bring a character from your PC",
                    new Runnable() {
                        @Override
                        public void run() {
                            if (vault.visit() == null)
                                open(linkPage);
                            else
                                refreshVisit(false, true);
                        }
                    });
            button("Back up characters", new Runnable() {
                @Override
                public void run() {
                    open(backupPage);
                }
            });
            footer();
            if (!asked) {
                asked = true;
                worker.execute(new Runnable() {
                    @Override
                    public void run() {
                        final String found = hub.latest();
                        runOnUiThread(new Runnable() {
                            @Override
                            public void run() {
                                latest = found;
                                if (isFinishing() || isDestroyed())
                                    return;
                                if (HubApi.newer(latest, Config.VERSION) && current == homePage && !busy
                                        && asking == null) {
                                    String said = note.getText().toString();   // what the page just told them
                                    show(homePage);
                                    say(said);
                                }
                            }
                        });
                    }
                });
            }
        }
    };

    private void register() {
        if (vault.state() != Vault.NONE) {
            say("This phone is already linked.");
            return;
        }
        if (!vault.canKeep()) {
            say("This phone could not keep its profile. Free some space and try again.");
            return;
        }
        work("Linking this phone...", new Job() {
            @Override
            public Runnable run() throws Exception {
                final String key = hub.register();
                return new Runnable() {
                    @Override
                    public void run() {
                        if (!vault.save(key)) {
                            say("This phone could not keep its profile. Free some space and try again.");
                            return;
                        }
                        home();
                        say("Linked. Next, use Back up characters: without the code, a lost phone loses them.");
                    }
                };
            }
        });
    }

    private void loadRoster(final boolean push) {
        final String key = vault.token();
        work("Reading your characters...", new Job() {
            @Override
            public Runnable run() throws Exception {
                final List<HubApi.Character> found = hub.list(key);
                return new Runnable() {
                    @Override
                    public void run() {
                        roster = found;
                        if (push)
                            open(rosterPage);
                        else
                            show(rosterPage);
                    }
                };
            }
        });
    }

    /* One character: the mode's shield, the name, the job and mode. A fallen one is red and cannot be entered. */
    private void person(final HubApi.Character c) {
        LinearLayout r = line();
        r.setBackground(look.pressed(look.pane(c.dead ? 0xFF8A4038 : Look.EDGE)));
        r.setPadding(dp(11), dp(9), dp(8), dp(9));
        r.setMinimumHeight(dp(66));
        Bitmap shield = look.shield(c.mode, c.option);
        if (shield != null) {
            ImageView v = new ImageView(this);
            v.setImageBitmap(shield);
            v.setScaleType(ImageView.ScaleType.FIT_CENTER);
            if (c.dead)
                v.setAlpha(0.45f);
            r.addView(v, new LinearLayout.LayoutParams(dp(46), dp(46)));
        } else {
            FrameLayout seat = new FrameLayout(this);
            View jewel = new View(this);
            jewel.setBackground(look.jewel());
            jewel.setRotation(45);
            seat.addView(jewel, new FrameLayout.LayoutParams(dp(12), dp(12), Gravity.CENTER));
            r.addView(seat, new LinearLayout.LayoutParams(dp(46), dp(46)));
        }
        LinearLayout names = new LinearLayout(this);
        names.setOrientation(LinearLayout.VERTICAL);
        names.addView(words(c.name, 17.5f, c.dead ? Look.RED : Look.INK, look.bold), new LinearLayout.LayoutParams(MATCH, WRAP));
        names.addView(words(c.jobName() + "  \u00B7  " + (c.dead ? "Fallen" : c.modeName()), 13.5f, Look.DIM, look.text),
                new LinearLayout.LayoutParams(MATCH, WRAP));
        LinearLayout.LayoutParams np = new LinearLayout.LayoutParams(0, WRAP, 1);
        np.leftMargin = dp(12);
        r.addView(names, np);
        r.addView(words("\u203A", 24, Look.DIM, Typeface.DEFAULT), new LinearLayout.LayoutParams(WRAP, WRAP));
        r.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (!idle() || GameSession.blockNewGame(HubActivity.this))
                    return;
                if (c.dead) {
                    say(c.name + " has fallen. Entry is disabled.");
                    return;
                }
                confirm("Enter the Hub as " + c.name + "? Choose " + c.name + " on the game's character list.",
                        "Enter the Hub", new Runnable() {
                            @Override
                            public void run() {
                                play(c);
                            }
                        });
            }
        });
        root.addView(r, wide(8));
    }

    private final Runnable rosterPage = new Runnable() {
        @Override
        public void run() {
            header("Characters");
            if (roster.isEmpty()) {
                card("");
                text("Your first adventure starts here. Create a character: no PC or account is needed.", 16,
                        Look.INK);
                page = root;
            }
            for (HubApi.Character c : roster)
                person(c);
            if (roster.size() < 16) {
                TextView more = button("Create character", new Runnable() {
                    @Override
                    public void run() {
                        open(createPage);
                    }
                });
                ((LinearLayout.LayoutParams) more.getLayoutParams()).topMargin = dp(14);
            }
        }
    };

    private void play(final HubApi.Character c) {
        if (GameSession.blockNewGame(this))
            return;
        if (gameProblem() != null) {
            say(gameProblem());
            return;
        }
        final String key = vault.token();
        final float scale = addonScale();
        final GameSession launch = GameSession.prepareLaunch(HubActivity.this, GameSession.World.HUB);
        if (launch == null)
            return;
        work("Asking The Hub for a way in...", launch, new Job() {
            @Override
            public Runnable run() throws Exception {
                final String[] addonArgs = addonArgs(scale);     // first: a sign-in is not asked for and then left unused
                if (!launch.canLaunch(HubActivity.this))
                    throw new IOException("The game is no longer opening. Press Play again.");
                final HubApi.Ticket t = hub.play(key, c.id);
                return new Runnable() {
                    @Override
                    public void run() {
                        enterHub(launch, t, addonArgs);
                    }
                };
            }
        });
    }

    // the request a draft was sent with: sent again unchanged, the Hub makes the character once
    private String draftRequest, draftSent;

    private final Runnable createPage = new Runnable() {
        @Override
        public void run() {
            header("Create character");
            card("Name");
            final EditText name = field("Name: 3 to 15 letters", 15,
                    InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
                            | InputType.TYPE_TEXT_FLAG_CAP_WORDS);
            card("Mode");
            String[] modes = new String[HubApi.MODES.length];
            Bitmap[] shields = new Bitmap[HubApi.MODES.length];
            for (int i = 0; i < modes.length; i++) {
                modes[i] = HubApi.modeName(HubApi.MODES[i]);
                shields[i] = look.shield(HubApi.MODES[i], false);
            }
            final Choice mode = choice("", modes, 0, 3, shields);
            final TextView[] option = new TextView[1];
            final TextView[] rules = new TextView[1];
            final LinearLayout looks = new LinearLayout(HubActivity.this);
            looks.setOrientation(LinearLayout.VERTICAL);
            final Runnable follow = new Runnable() {
                @Override
                public void run() {
                    int m = HubApi.MODES[mode.picked];
                    option[0].setVisibility(m == 4 || m == 6 ? View.VISIBLE : View.GONE);
                    option[0].setText((m == 4 ? "Permadeath" : "Era+") + (option[0].isSelected() ? ": on" : ": off"));
                    looks.setVisibility(m == 4 ? View.GONE : View.VISIBLE);
                    rules[0].setText(HubApi.modeRules(m, option[0].isSelected()));
                    for (int i = 0; i < HubApi.MODES.length; i++)   // Era+ and permadeath have shields of their own
                        mode.picture(i, look.shield(HubApi.MODES[i], i == mode.picked && option[0].isSelected()));
                }
            };
            option[0] = toggle(follow);
            rules[0] = boxed("", 14, Look.NOTE_INK, true);
            mode.changed = new Runnable() {
                @Override
                public void run() {
                    option[0].setSelected(false);
                    follow.run();
                }
            };
            root.addView(looks, wide(0));
            card("Looks", looks);
            final Choice race = choice("Race", HubApi.RACES, 0, 2, null);
            final Choice face = choice("Face", new String[] {"1", "2", "3", "4", "5", "6", "7", "8"}, 0, 4, null);
            final Choice hair = choice("Hair", new String[] {"A", "B"}, 0, 2, null);
            final Choice size = choice("Size", HubApi.SIZES, 1, 3, null);
            card("Job and home", looks);
            final Choice job = choice("Job", HubApi.JOBS, 0, 3, null);
            final Choice nation = choice("Home nation", HubApi.NATIONS, 0, 3, null);
            page = root;
            follow.run();
            TextView review = primary("Review", new Runnable() {
                @Override
                public void run() {
                    final HubApi.Character c = new HubApi.Character();
                    c.name = name.getText().toString().trim();
                    c.mode = HubApi.MODES[mode.picked];
                    c.option = (c.mode == 4 || c.mode == 6) && option[0].isSelected();
                    c.race = race.picked + 1;
                    c.face = 2 * face.picked + hair.picked;
                    c.size = size.picked;
                    c.job = job.picked + 1;
                    c.nation = nation.picked;
                    if (!HubApi.validName(c.name)) {
                        say("Use 3 to 15 letters for the name.");
                        return;
                    }
                    String what = c.mode == 4 ? c.name + ", " + c.modeName() + ". The Hub rolls the rest."
                            : c.name + ", " + c.modeName() + ": " + HubApi.RACES[c.race - 1] + ", "
                                    + HubApi.JOBS[c.job - 1] + ", " + HubApi.NATIONS[c.nation] + ".";
                    confirm("Create on The Hub?\n\n" + what + "\n" + HubApi.modeRules(c.mode, c.option)
                            + "\n\nA mode cannot be changed afterwards.", "Create", new Runnable() {
                                @Override
                                public void run() {
                                    create(c);
                                }
                            });
                }
            });
            ((LinearLayout.LayoutParams) review.getLayoutParams()).topMargin = dp(14);
        }
    };

    private void create(final HubApi.Character c) {
        byte[] nonce = new byte[16];
        random.nextBytes(nonce);
        StringBuilder fresh = new StringBuilder();
        for (byte b : nonce)
            fresh.append(String.format(Locale.ROOT, "%02x", b & 0xff));
        String same = HubApi.createBody(c, "00000000000000000000000000000000");
        if (same == null) {
            say("Check the name and the choices.");
            return;
        }
        if (!same.equals(draftSent)) {
            draftSent = same;
            draftRequest = fresh.toString();
        }
        final String key = vault.token(), request = draftRequest;
        work("Creating " + c.name + "...", new Job() {
            @Override
            public Runnable run() throws Exception {
                final HubApi.Character made = hub.create(key, c, request);
                return new Runnable() {
                    @Override
                    public void run() {
                        draftSent = draftRequest = null;
                        back.clear();
                        current = homePage;
                        loadRoster(true);
                        say(made.name + " is ready.");
                    }
                };
            }
        });
    }

    private final Runnable linkPage = new Runnable() {
        @Override
        public void run() {
            header("Bring a character from your PC");
            card("On your PC");
            text("Stop the game. In the launcher open Characters with Co-op on, pick the character and press "
                    + "Play on 3DS/Android...", 16, Look.INK);
            text("Your save at home stays locked during the visit. Keep the launcher open.", 14, Look.DIM);
            card("On this phone");
            text("Type the 12-character code within five minutes.", 16, Look.INK);
            final EditText code = field("Visit code", 16,
                    InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS
                            | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
            code.setTypeface(Typeface.MONOSPACE);
            code.setTextSize(TypedValue.COMPLEX_UNIT_SP, 20);
            code.setGravity(Gravity.CENTER);
            primary("Link", new Runnable() {
                @Override
                public void run() {
                    final String typed = HubApi.cleanCode(code.getText().toString());
                    if (!HubApi.validCode(typed)) {
                        say("Enter 12 digits or letters A to F.");
                        return;
                    }
                    final String key = vault.token();
                    work("Linking the visit...", new Job() {
                        @Override
                        public Runnable run() throws Exception {
                            final HubApi.Visit v = hub.claim(key, typed);
                            return new Runnable() {
                                @Override
                                public void run() {
                                    if (!vault.visit(v.id)) {
                                        say("This phone could not keep the visit. Free some space.");
                                        return;
                                    }
                                    visit = v;
                                    back.clear();
                                    current = homePage;
                                    open(visitPage);
                                }
                            };
                        }
                    });
                }
            });
        }
    };

    private void refreshVisit(final boolean sendHome, final boolean push) {
        final String key = vault.token(), id = vault.visit();
        if (id == null) {
            home();
            return;
        }
        work(sendHome ? "Sending your character home..." : "Checking the visit...", new Job() {
            @Override
            public Runnable run() throws Exception {
                final HubApi.Visit v = sendHome ? hub.sendHome(key, id) : hub.status(key, id);
                return new Runnable() {
                    @Override
                    public void run() {
                        visit = v;
                        if (push)
                            open(visitPage);
                        else
                            show(visitPage);
                    }
                };
            }
        });
    }

    private final Runnable visitPage = new Runnable() {
        @Override
        public void run() {
            header("Hub visit");
            final boolean active = visit != null && "active".equals(visit.state);
            card(visit != null && visit.name != null && !visit.name.isEmpty() ? visit.name : "Your visit");
            if (visit == null)
                text("Press Refresh to check your visit.", 16, Look.INK);
            else if (active)
                text(visit.name + " from your PC is visiting The Hub" + (visit.online ? " and is in the game now."
                        : "."), 16, Look.INK);
            else if ("left".equals(visit.state))
                text("The visit is over. Pick your character up on your home PC.", 16, Look.INK);
            else
                text("This visit has ended.", 16, Look.INK);
            if (active)
                primary("Enter the Hub", new Runnable() {
                    @Override
                    public void run() {
                        if (GameSession.blockNewGame(HubActivity.this))
                            return;
                        if (gameProblem() != null) {
                            say(gameProblem());
                            return;
                        }
                        final String key = vault.token();
                        final HubApi.Visit known = visit;
                        final float scale = addonScale();
                        final GameSession launch = GameSession.prepareLaunch(HubActivity.this, GameSession.World.HUB);
                        if (launch == null)
                            return;
                        work("Asking The Hub for a way in...", launch, new Job() {
                            @Override
                            public Runnable run() throws Exception {
                                final String[] addonArgs = addonArgs(scale);
                                if (!launch.canLaunch(HubActivity.this))
                                    throw new IOException("The game is no longer opening. Press Play again.");
                                final HubApi.Ticket t = hub.playVisit(key, known);
                                return new Runnable() {
                                    @Override
                                    public void run() {
                                        enterHub(launch, t, addonArgs);
                                    }
                                };
                            }
                        });
                    }
                });
            button("Refresh", new Runnable() {
                @Override
                public void run() {
                    refreshVisit(false, false);
                }
            });
            if (active) {
                button("Send home", new Runnable() {
                    @Override
                    public void run() {
                        if (visit.online) {
                            say("Log out in the game, then press Refresh.");
                            return;
                        }
                        confirm("End this visit and send " + visit.name + " back to your PC with its progress?",
                                "Send home", new Runnable() {
                                    @Override
                                    public void run() {
                                        refreshVisit(true, false);
                                    }
                                });
                    }
                });
            } else if (visit != null) {
                button("Clear this visit", new Runnable() {
                    @Override
                    public void run() {
                        if (!vault.visit(null)) {
                            say("This phone could not clear the visit.");
                            return;
                        }
                        visit = null;
                        home();
                    }
                });
            }
        }
    };

    private final Runnable backupPage = new Runnable() {
        @Override
        public void run() {
            header("Back up characters");
            card("Your backup code");
            text("Your characters open only with this phone's private key. If the phone is lost, reset or the "
                    + "app is removed, this code is the only way to get them back.", 16, Look.INK);
            boxed("Anyone with the code can play your characters. Never post it. Write it down, or keep a "
                    + "screenshot somewhere private.", 14, Look.NOTE_INK, true);
            final TextView[] parts = new TextView[2];   // the button, and the code that takes its place
            parts[0] = primary("Show my backup code", new Runnable() {
                @Override
                public void run() {
                    String shown = BackupCode.show(vault.token());
                    if (shown == null) {
                        say("No profile to back up.");
                        return;
                    }
                    // four groups to a line
                    StringBuilder lines = new StringBuilder();
                    String[] groups = shown.split("-");
                    for (int i = 0; i < groups.length; i++)
                        lines.append(groups[i]).append(i % 4 == 3 || i + 1 == groups.length ? "\n" : "-");
                    parts[1].setText(lines.toString().trim());
                    parts[1].setVisibility(View.VISIBLE);
                    parts[0].setVisibility(View.GONE);
                }
            });
            parts[1] = boxed("", 19, Look.INK, false);
            parts[1].setTypeface(Typeface.MONOSPACE);
            parts[1].setGravity(Gravity.CENTER);
            parts[1].setTextIsSelectable(true);
            parts[1].setVisibility(View.GONE);
        }
    };

    private final Runnable restorePage = new Runnable() {
        @Override
        public void run() {
            header("Restore characters");
            card("Your backup code");
            text("Type the backup code you saved, from this app or from a New 3DS. Dashes, spaces and small "
                    + "letters are fine.", 16, Look.INK);
            final EditText code = field("Backup code", 120, InputType.TYPE_CLASS_TEXT);
            // several lines, so the whole code can be read over before it is sent; no word suggestions
            code.setSingleLine(false);
            code.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS
                    | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD
                    | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
            code.setMinLines(3);
            code.setGravity(Gravity.TOP | Gravity.START);
            code.setTypeface(Typeface.MONOSPACE);
            primary("Restore", new Runnable() {
                @Override
                public void run() {
                    final String key = BackupCode.read(code.getText().toString());
                    if (key == null) {
                        say("That is not a whole backup code. Check each group of four.");
                        return;
                    }
                    work("Asking The Hub...", new Job() {
                        @Override
                        public Runnable run() throws Exception {
                            final List<HubApi.Character> found = hub.list(key);
                            return new Runnable() {
                                @Override
                                public void run() {
                                    if (!vault.save(key)) {
                                        say("This phone could not keep its profile. Free some space and try again.");
                                        return;
                                    }
                                    roster = found;
                                    home();
                                    say("Restored: " + found.size() + (found.size() == 1 ? " character." : " characters.")
                                            + " Use this profile on one device at a time.");
                                }
                            };
                        }
                    });
                }
            });
        }
    };

    private Meter meter;
    private TextView meterLine;
    private LinearLayout filesBox;
    private final List<View> filesButtons = new ArrayList<>();

    private final Runnable filesPage = new Runnable() {
        @Override
        public void run() {
            header("Game files");
            card("On this phone");
            filesBox = page;
            String problem = gameProblem();
            File chosen = chosenFolder();
            String tag = GameFiles.installedTag(base);
            if (problem == null)
                text(chosen != null ? "Ready: your own copy in " + chosen.getPath() + "."
                        : "Ready: " + tag + " (game version " + Config.GAME_BUILD + ").", 16, Look.INK);
            else
                text(problem, 16, Look.NOTE_INK);
            text("The game is about 8 GB to download and 15 GB on the phone. Use Wi-Fi and keep the app open: "
                    + "a download that stops carries on where it was.", 14, Look.DIM);
            long free = base.getUsableSpace();
            if (free > 0)
                text(String.format(Locale.ROOT, "Free space on this phone: %.1f GB", free / 1e9), 14, Look.DIM);
            meter = new Meter();
            meterLine = text("", 14, Look.INK);
            meterLine.setVisibility(View.GONE);
            filesButtons.clear();
            if (chosen == null) {
                Runnable fetch = new Runnable() {
                    @Override
                    public void run() {
                        ConnectivityManager net = (ConnectivityManager) getSystemService(Context.CONNECTIVITY_SERVICE);
                        if (net != null && net.isActiveNetworkMetered())
                            confirm("This connection may be metered (mobile data). The download is about 8 GB.",
                                    "Download anyway", new Runnable() {
                                        @Override
                                        public void run() {
                                            download();
                                        }
                                    });
                        else
                            download();
                    }
                };
                filesButtons.add(tag == null ? primary("Download the game files", fetch)
                        : button("Check for missing files", fetch));
            }
            filesButtons.add(button(chosen == null ? "Use a copy from my PC instead" : "Check my copy again",
                    new Runnable() {
                        @Override
                        public void run() {
                            open(copyPage);
                        }
                    }));
            if (chosen != null)
                filesButtons.add(button("Use the app's own download instead", new Runnable() {
                    @Override
                    public void run() {
                        if (!new File(base, "game-dir.txt").delete())
                            say("Could not switch.");
                        else
                            show(filesPage);
                    }
                }));
        }
    };

    private void download() {
        if (busy)
            return;
        busy = true;
        stop = false;
        say("Keep the app open while the game's files come down.");
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        final Meter progress = meter;
        final TextView line = meterLine;
        progress.track.setVisibility(View.VISIBLE);
        line.setVisibility(View.VISIBLE);
        for (View b : filesButtons)   // only Stop can be pressed meanwhile
            b.setVisibility(View.GONE);
        page = filesBox;
        final TextView halt = button("Stop", new Runnable() {
            @Override
            public void run() {
            }
        });
        page = root;
        halt.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                stop = true;
                line.setText("Stopping...");
            }
        });
        final GameFiles.Watcher watcher = new GameFiles.Watcher() {
            private long shown;
            private String doing = "";

            @Override
            public void say(final String s) {
                doing = s;
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        line.setText(s);
                    }
                });
            }

            @Override
            public void progress(final long done, final long total) {
                long now = System.currentTimeMillis();
                if (now - shown < 250 && done < total)
                    return;
                shown = now;
                final String what = doing;
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        progress.set(total > 0 ? (int) (done * 1000 / total) : 0);
                        line.setText(String.format(Locale.ROOT, "%s  %.2f of %.2f GB", what, done / 1e9, total / 1e9));
                    }
                });
            }

            @Override
            public boolean stop() {
                return stop;
            }
        };
        worker.execute(new Runnable() {
            @Override
            public void run() {
                String result;
                try {
                    synchronized (DOWNLOAD) {
                        new GameFiles(Config.GAMEFILES_ORIGIN, Config.GAMEFILES_REPO, base, watcher).install();
                    }
                    result = null;
                } catch (GameFiles.Stopped e) {
                    result = "Stopped. Press Download to carry on where it was.";
                } catch (IOException e) {
                    result = e.getMessage() == null ? "The download did not finish. Try again." : e.getMessage();
                } catch (RuntimeException e) {
                    result = "The download did not finish (" + e + "). Try again.";
                }
                final String said = result;
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        busy = false;
                        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                        if (isFinishing() || isDestroyed())
                            return;
                        if (current == filesPage)
                            show(filesPage);
                        say(said == null ? "The game files are ready." : said);
                        acceptOwnWorld();
                    }
                });
            }
        });
    }

    // ----- add-ons -----
    private List<Addons.Info> addonList = new ArrayList<>();
    private Addons.Switches addonSwitches;
    private static final int PICK_ADDON = 41;

    /* Opens the add-ons page, with what is on the phone read first, off the main thread. */
    private void openAddons(final boolean push) {
        final float scale = addonScale();
        work("Reading the add-ons...", new Job() {
            @Override
            public Runnable run() {
                String problem = null;
                try {
                    if (addons.ready())
                        addons.sync(scale);
                } catch (IOException e) {
                    problem = e.getMessage();
                }
                final List<Addons.Info> found = addons.list();
                final Addons.Switches switches = addons.switches();
                final String said = problem;
                return new Runnable() {
                    @Override
                    public void run() {
                        addonList = found;
                        addonSwitches = switches;
                        if (push)
                            open(addonsPage);
                        else
                            show(addonsPage);
                        if (said != null)
                            say(said);
                    }
                };
            }
        });
    }

    /* One add-on: its name, what it does, and whether it starts with the game. A press on the line switches it. */
    private void flag(final Addons.Info info) {
        LinearLayout r = line();
        r.setBackground(look.pressed(look.pane(info.warning != null ? 0xFF8A4038 : Look.EDGE)));
        r.setPadding(dp(11), dp(8), dp(9), dp(8));
        r.setMinimumHeight(dp(58));
        LinearLayout said = new LinearLayout(this);
        said.setOrientation(LinearLayout.VERTICAL);
        LinearLayout top = line();
        top.addView(words(info.name, 16, Look.INK, look.bold), new LinearLayout.LayoutParams(WRAP, WRAP));
        if (!info.version.isEmpty()) {
            TextView version = words(info.version, 12.5f, Look.DIM, look.text);
            version.setPadding(dp(8), dp(2), 0, 0);
            top.addView(version, new LinearLayout.LayoutParams(WRAP, WRAP));
        }
        said.addView(top, new LinearLayout.LayoutParams(MATCH, WRAP));
        String about = info.warning != null ? info.warning : info.about;
        if (!about.isEmpty()) {
            TextView what = words(about, 13.5f, info.warning != null ? Look.RED : Look.DIM, look.text);
            what.setLineSpacing(0, 1.1f);
            said.addView(what, new LinearLayout.LayoutParams(MATCH, WRAP));
        }
        r.addView(said, new LinearLayout.LayoutParams(0, WRAP, 1));
        if (info.warning == null) {
            final TextView chip = words("", 13.5f, Look.INK, look.semi);
            chip.setTextColor(look.chipInk());
            chip.setGravity(Gravity.CENTER);
            chip.setMinimumWidth(dp(50));
            chip.setBackground(look.chip());
            chip.setPadding(dp(8), dp(6), dp(8), dp(6));
            boolean on = addonSwitches.on(info.name);
            chip.setSelected(on);
            chip.setText(on ? "On" : "Off");
            LinearLayout.LayoutParams at = new LinearLayout.LayoutParams(WRAP, WRAP);
            at.leftMargin = dp(10);
            r.addView(chip, at);
            r.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    if (!idle())
                        return;
                    boolean next = !chip.isSelected();
                    try {
                        addonSwitches.set(info.name, next);
                        addons.keep(addonSwitches);
                    } catch (IOException e) {
                        addonSwitches = addons.switches();
                        say("This phone could not keep that. Free some space and try again.");
                        return;
                    }
                    chip.setSelected(next);
                    chip.setText(next ? "On" : "Off");
                }
            });
        }
        page.addView(r, wide(6));
    }

    private final Runnable addonsPage = new Runnable() {
        @Override
        public void run() {
            header("Add-ons");
            card("In the game");
            text("Squads, Gambits, the Trove and other windows over the game, as on a PC.", 16, Look.INK);
            boxed("New on phones and still being tried. A quick tap presses a button in a window. A window cannot "
                    + "be dragged or scrolled with a finger yet, and typing into one needs a keyboard plugged in.", 14,
                    Look.NOTE_INK, true);
            if (!addons.ready()) {
                text("Every add-on needs Ashita's own libraries. They are Ashita's, so the app does not carry them: "
                        + "it gets them from Ashita's page on GitHub, about 10 MB, and uses them only when every "
                        + "file is the expected one.", 14, Look.DIM);
                primary("Get the add-on files", new Runnable() {
                    @Override
                    public void run() {
                        fetchAddons();
                    }
                });
                return;
            }
            final boolean on = !addons.off();
            final TextView[] all = new TextView[1];
            all[0] = toggle(new Runnable() {
                @Override
                public void run() {
                    if (!addons.off(!all[0].isSelected()))
                        say("This phone could not keep that. Free some space and try again.");
                    show(addonsPage);
                }
            });
            all[0].setSelected(on);
            all[0].setText(on ? "Add-ons: on" : "Add-ons: off");
            if (!on) {
                text("Off: the game starts without any of them.", 14, Look.DIM);
                return;
            }
            card("XI: Forever Offline");
            text("The ones that are On start with the game. Press one to switch it.", 14, Look.DIM);
            int others = 0;
            for (Addons.Info info : addonList)
                if (info.origin == Addons.OWN)
                    flag(info);
                else
                    others++;
            if (others > 0) {
                card("More add-ons");
                text("Ashita's own, and any you put on the phone yourself. They start switched off.", 14, Look.DIM);
                row("Choose from " + others + " more", new Runnable() {
                    @Override
                    public void run() {
                        open(morePage);
                    }
                });
            }
            card("Your own add-on");
            text("Install an Ashita v4 add-on from this phone: a .zip of its folder, or a single .lua file. It "
                    + "starts switched off. Install only add-ons you trust.", 14, Look.DIM);
            button("Install your own add-on", new Runnable() {
                @Override
                public void run() {
                    pickAddon();
                }
            });
            card("How to use them");
            text("In the game, tap the Squads button, or type in the chat line: /menu for Squads and its Orders "
                    + "bar, /gambits for Gambits, /trove for the Trove.", 15, Look.INK);
            text("Windows too small or too large? In the game: Config, Interface, Addon Scale. The game's own "
                    + "Config, Addons page has the same switches as this one.", 14, Look.DIM);
        }
    };

    private final Runnable morePage = new Runnable() {
        @Override
        public void run() {
            header("More add-ons");
            card("");
            text("Made for a PC and not tried on a phone. Some will do nothing here, and one may stop the game "
                    + "from starting: switch on one at a time, and switch it off again here if that happens.", 14,
                    Look.DIM);
            page = root;
            String[] titles = {"", "Ashita's own", "Added by you"};
            for (int origin = Addons.ASHITA; origin <= Addons.YOURS; origin++) {
                boolean any = false;
                for (Addons.Info info : addonList)
                    if (info.origin == origin) {
                        if (!any)
                            card(titles[origin]);
                        any = true;
                        flag(info);
                    }
            }
        }
    };

    /* Android's own file picker: the app needs no permission for the one file the player picks. */
    private void pickAddon() {
        Intent pick = new Intent(Intent.ACTION_OPEN_DOCUMENT);
        pick.addCategory(Intent.CATEGORY_OPENABLE);
        pick.setType("*/*");                // phones disagree on what a .lua or even a .zip is
        try {
            startActivityForResult(pick, PICK_ADDON);
        } catch (ActivityNotFoundException e) {
            say("This phone has no file picker.");
        }
    }

    @Override
    protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == PICK_ADDON && result == RESULT_OK && data != null && data.getData() != null)
            installAddon(data.getData());
    }

    /* The picked file's name, which says what kind it is and may name the add-on. */
    private String fileName(Uri uri) {
        try (Cursor c = getContentResolver().query(uri, new String[] {OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (c != null && c.moveToFirst() && c.getString(0) != null)
                return c.getString(0);
        } catch (RuntimeException e) { // the app the file came from would not say
            return "";
        }
        String last = uri.getLastPathSegment();
        return last == null ? "" : last;
    }

    private void installAddon(final Uri uri) {
        final float scale = addonScale();
        work("Installing the add-on...", new Job() {
            @Override
            public Runnable run() throws Exception {
                final String name;
                try (InputStream in = getContentResolver().openInputStream(uri)) {
                    if (in == null)
                        throw new IOException("That file could not be opened.");
                    name = addons.add(fileName(uri), in);
                }
                addons.sync(scale);
                final List<Addons.Info> found = addons.list();
                final Addons.Switches switches = addons.switches();
                return new Runnable() {
                    @Override
                    public void run() {
                        addonList = found;
                        addonSwitches = switches;
                        if (current == addonsPage)
                            show(addonsPage);
                        if (switches.on(name) || name.equalsIgnoreCase("chatfix")) {
                            say(name + " is updated.");
                            return;
                        }
                        say(name + " is installed, and switched off.");
                        confirm(name + " is installed. Switch it on now? If the game closes right after it starts, "
                                + "switch it off again.", "Switch on", new Runnable() {
                            @Override
                            public void run() {
                                try {
                                    addonSwitches.set(name, true);
                                    addons.keep(addonSwitches);
                                } catch (IOException e) {
                                    addonSwitches = addons.switches();
                                    say("This phone could not keep that. Free some space and try again.");
                                    return;
                                }
                                if (current == addonsPage)
                                    show(addonsPage);
                                say(name + " is on.");
                            }
                        });
                    }
                };
            }
        });
    }

    /* Gets Ashita's files, then puts the app's own add-ons beside them. The page says how far it is. */
    private void fetchAddons() {
        if (busy)
            return;
        busy = true;
        stop = false;
        say("Getting Ashita's files...");
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        final float scale = addonScale();
        final GameFiles.Watcher watcher = new GameFiles.Watcher() {
            private long shown;
            private String doing = "";

            private void tell(final String line) {
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        if (busy)
                            HubActivity.this.say(line);
                    }
                });
            }

            @Override
            public void say(String s) {
                doing = s;
                tell(s);
            }

            @Override
            public void progress(long done, long total) {
                long now = System.currentTimeMillis();
                if (now - shown < 250 && done < total)
                    return;
                shown = now;
                tell(String.format(Locale.ROOT, "%s  %.1f of %.1f MB", doing, done / 1e6, total / 1e6));
            }

            @Override
            public boolean stop() {
                return stop;
            }
        };
        worker.execute(new Runnable() {
            @Override
            public void run() {
                String result = null;
                List<Addons.Info> found = null;
                Addons.Switches switches = null;
                try {
                    synchronized (DOWNLOAD) {
                        addons.fetch(watcher);
                    }
                    addons.sync(scale);
                } catch (GameFiles.Stopped e) {
                    result = "Stopped.";
                } catch (IOException e) {
                    result = e.getMessage() == null ? "That did not work. Try again." : e.getMessage();
                } catch (RuntimeException e) {
                    result = "That did not work (" + e + "). Try again.";
                }
                if (result == null || addons.ready()) {
                    found = addons.list();
                    switches = addons.switches();
                }
                final String said = result;
                final List<Addons.Info> list = found;
                final Addons.Switches kept = switches;
                runOnUiThread(new Runnable() {
                    @Override
                    public void run() {
                        busy = false;
                        getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
                        if (isFinishing() || isDestroyed())
                            return;
                        if (list != null) {
                            addonList = list;
                            addonSwitches = kept;
                        }
                        if (current == addonsPage)
                            show(addonsPage);
                        say(said == null ? "The add-ons are ready. The ones that are On start with the game." : said);
                        acceptOwnWorld();
                    }
                });
            }
        });
    }

    private final Runnable copyPage = new Runnable() {
        @Override
        public void run() {
            final File shared = new File(Environment.getExternalStorageDirectory(), SHARED);
            header("Use a copy from my PC");
            card("Three steps");
            text("1. Connect the phone to your PC with a USB cable and choose File transfer on the phone.", 16,
                    Look.INK);
            text("2. On the phone's storage make a folder named " + SHARED + ". Copy into it the FINAL FANTASY XI "
                    + "folder your launcher plays, and the PlayOnlineViewer folder beside it if there is one.", 16,
                    Look.INK);
            text("3. Press the button below and allow All files access, so the app can read that folder.", 16,
                    Look.INK);
            boxed("A copy from your PC already has the era files your launcher put in. It stays on the phone "
                    + "when the app is removed. Never share it.", 14, Look.NOTE_INK, true);
            primary("Use the copy in " + SHARED, new Runnable() {
                @Override
                public void run() {
                    useCopy(shared);
                }
            });
        }
    };

    private void useCopy(File shared) {
        if (!canReadAnywhere()) {
            waitingForAccess = true;
            say("Allow All files access for this app, then come back.");
            if (Build.VERSION.SDK_INT >= 30) {
                try {
                    startActivity(new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                            Uri.parse("package:" + getPackageName())));
                } catch (RuntimeException e) { // a device without that screen: the list of all apps
                    startActivity(new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
                }
            } else {
                requestPermissions(new String[] {android.Manifest.permission.READ_EXTERNAL_STORAGE,
                        android.Manifest.permission.WRITE_EXTERNAL_STORAGE}, 1);
            }
            return;
        }
        String build = GameFiles.installedBuild(new File(shared, GameFiles.GAME_DIR));
        if (build == null) {
            say("There is no FINAL FANTASY XI folder with the game in " + shared.getPath() + " yet.");
            return;
        }
        if (!Config.GAME_BUILD.equals(build)) {
            say("That copy is the " + build + " version of the game. This app plays " + Config.GAME_BUILD
                    + ": update the game on your PC and copy it again.");
            return;
        }
        try (OutputStream out = new FileOutputStream(new File(base, "game-dir.txt"))) {
            out.write((shared.getPath() + "\n").getBytes(StandardCharsets.UTF_8));
        } catch (IOException e) {
            say("This phone could not remember that folder.");
            return;
        }
        home();
        say("Using your own copy of the game.");
    }

    private final Runnable logPage = new Runnable() {
        @Override
        public void run() {
            header("Game log");
            File log = new File(new File(base, "data"), "host64.log");
            card("");
            text("The end of the game's own log from its last run. Check it for names before you share it.", 14,
                    Look.DIM);
            text(log.getPath(), 11, Look.DIM);
            page = root;
            String tail = "No log yet. It is written when the game starts.";
            try (RandomAccessFile f = new RandomAccessFile(log, "r")) {
                long from = Math.max(0, f.length() - 12000);
                f.seek(from);
                byte[] raw = new byte[(int) (f.length() - from)];
                f.readFully(raw);
                tail = new String(raw, StandardCharsets.UTF_8);
                if (from > 0)
                    tail = tail.substring(Math.max(0, tail.indexOf('\n') + 1));
            } catch (IOException e) {
                // no log yet
            }
            TextView body = boxed(tail, 11, Look.INK, false);
            body.setTypeface(Typeface.MONOSPACE);
            body.setTextIsSelectable(true);
        }
    };

    private String licence;

    private final Runnable aboutPage = new Runnable() {
        @Override
        public void run() {
            header("About");
            card("XIFO Hub " + Config.VERSION);
            text("A test build. XI: Forever Offline is an unofficial, non-commercial fan project, not affiliated "
                    + "with or endorsed by Square Enix. FINAL FANTASY XI is Square Enix's.", 15, Look.INK);
            text("The game runs on XI on Anything by its contributors (github.com/ff-on-anything/"
                    + "xi-on-anything), with XI: Forever Offline's Hub pages in front. Thank you to them, and to "
                    + "Inamul_Hasan, whose New 3DS client the Hub's handheld door was made for.", 15, Look.INK);
            text("Add-ons run on XI on Anything's own add-on host, with Ashita's libraries (github.com/AshitaXI/"
                    + "Ashita-v4beta, by atom0s and the Ashita team, GPL v3), which the app gets from Ashita's own "
                    + "page and does not carry. Their licenses are beside them on the phone, in data/ashita.", 15,
                    Look.INK);
            text("The source of this app's own pages is in the XI: Forever Offline kit, in its android folder "
                    + "(github.com/Hurami89/xi-forever-offline).", 15, Look.INK);
            card("Licenses");
            String[] names;
            try {
                names = getAssets().list("licenses");
            } catch (IOException e) {
                names = null;
            }
            if (names == null || names.length == 0)
                text("This build carries no license files.", 14, Look.RED);
            else
                for (final String name : names)
                    row(name.replace(".txt", ""), new Runnable() {
                        @Override
                        public void run() {
                            licence = name;
                            open(licencePage);
                        }
                    });
        }
    };

    private final Runnable licencePage = new Runnable() {
        @Override
        public void run() {
            header(licence.replace(".txt", ""));
            String body = "This license could not be read.";
            try (InputStream in = getAssets().open("licenses/" + licence)) {
                java.io.ByteArrayOutputStream all = new java.io.ByteArrayOutputStream();
                byte[] buf = new byte[8192];
                for (int n; (n = in.read(buf)) > 0 && all.size() < (1 << 20);)
                    all.write(buf, 0, n);
                body = new String(all.toByteArray(), StandardCharsets.UTF_8);
            } catch (IOException e) {
                // the line above is shown
            }
            boxed(body, 11, Look.INK, false).setTypeface(Typeface.MONOSPACE);
        }
    };

    // ----- the activity -----
    /* The page's width (a column in the middle of a wide screen) and the backdrop for the way the phone is held. */
    private void fit() {
        DisplayMetrics screen = getResources().getDisplayMetrics();
        int side = side();
        column.setPadding(side, dp(10), side, dp(18));
        noteBar.setPadding(dp(13), dp(10), dp(13), dp(10));
        ((LinearLayout.LayoutParams) noteBar.getLayoutParams()).setMargins(side, dp(4), side, dp(10));
        noteBar.requestLayout();
        Bitmap picture = look.picture(screen.heightPixels >= screen.widthPixels ? "xifo/backdrop_tall.png"
                : "xifo/backdrop.png");
        if (picture == null)
            picture = look.picture("xifo/backdrop.png");
        backdrop.setImageBitmap(picture);
        backdrop.setVisibility(picture == null ? View.GONE : View.VISIBLE);
    }

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        base = getExternalFilesDir(null);
        look = new Look(this);
        // the system's own bars in the page's night blue; from Android 15 on they are see-through and this does nothing
        getWindow().setStatusBarColor(Look.NIGHT);
        getWindow().setNavigationBarColor(Look.NIGHT);
        frame = new FrameLayout(this);
        frame.setBackground(look.sky());
        backdrop = new ImageView(this);
        backdrop.setScaleType(ImageView.ScaleType.CENTER_CROP);
        frame.addView(backdrop, new FrameLayout.LayoutParams(MATCH, MATCH));
        View scrim = new View(this);
        scrim.setBackgroundColor(Look.SCRIM);
        frame.addView(scrim, new FrameLayout.LayoutParams(MATCH, MATCH));
        // the page scrolls; what it has to say stays in sight under it, clear of the system's bars and the keyboard
        LinearLayout shell = new LinearLayout(this);
        shell.setOrientation(LinearLayout.VERTICAL);
        shell.setFitsSystemWindows(true);
        scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        column.addView(root, new LinearLayout.LayoutParams(MATCH, WRAP));
        scroll.addView(column, new ScrollView.LayoutParams(MATCH, WRAP));
        shell.addView(scroll, new LinearLayout.LayoutParams(MATCH, 0, 1));
        noteBar = line();
        noteBar.setBackground(look.fill(Look.BAR, Look.STEEL, 10));
        spinner = new ProgressBar(this, null, android.R.attr.progressBarStyleSmall);
        spinner.setIndeterminateTintList(ColorStateList.valueOf(Look.GOLD));
        LinearLayout.LayoutParams wheel = new LinearLayout.LayoutParams(dp(20), dp(20));
        wheel.rightMargin = dp(10);
        noteBar.addView(spinner, wheel);
        note = words("", 15, Look.NOTE_INK, look.text);
        note.setLineSpacing(0, 1.12f);
        noteBar.addView(note, new LinearLayout.LayoutParams(0, WRAP, 1));
        shell.addView(noteBar, new LinearLayout.LayoutParams(MATCH, WRAP));
        frame.addView(shell, new FrameLayout.LayoutParams(MATCH, MATCH));
        setContentView(frame);
        page = root;
        fit();
        say("");
        if (base == null) {
            card("Storage is not available");
            text("This phone's storage cannot be reached right now. Close the app and try again.", 16, Look.INK);
            page = root;
            return;
        }
        vault = new Vault(this);
        hub = new HubApi(new HubHttp(Config.HUB_HOST, Config.HUB_PORT, Config.HUB_PIN));
        addons = new Addons(base, new Addons.Source() {
            @Override
            public InputStream open(String name) throws IOException {
                return getAssets().open("xifo/addons/" + name);
            }
        }, Config.ASHITA_ORIGIN, Config.ASHITA_REPO, Config.ASHITA_REF, Config.ASHITA_DIGEST, Config.ASHITA_BYTES);
        home();
    }

    @Override
    public void onConfigurationChanged(Configuration config) {
        super.onConfigurationChanged(config);
        if (frame != null)
            fit();
    }

    @Override
    protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        setIntent(intent);
    }

    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        boolean recovered = getIntent().getBooleanExtra(GameSession.CLOSED, false);
        getIntent().removeExtra(GameSession.CLOSED);
        if (current == gameplayPage && notificationRow != null)
            notificationRow.setText(notificationLabel());
        reconcileGameplay(recovered);
    }

    @Override
    protected void onPause() {
        resumed = false;
        sessionWatchdog.removeCallbacks(checkGameProcess);
        super.onPause();
    }

    private final Handler sessionWatchdog = new Handler(Looper.getMainLooper());
    private GameSession watchingGame;
    private final Runnable checkGameProcess = new Runnable() {
        @Override
        public void run() {
            GameSession live = GameSession.current(HubActivity.this);
            if (busy || asking != null) {
                sessionWatchdog.postDelayed(this, 1500);
            } else if (live == null) {
                reconcileGameplay(false);
            } else {
                if (!live.sameLaunch(watchingGame) || watchingGame.isStarting() != live.isStarting()) {
                    watchingGame = live;
                    refreshSessionCard();
                }
                sessionWatchdog.postDelayed(this, 1500);
            }
        }
    };

    private void refreshSessionCard() {
        if (asking == null && (current == homePage || current == welcomePage || current == lockedPage))
            show(current);
    }

    private boolean acceptOwnWorld() {
        if (!resumed || busy || base == null || current == null || isFinishing() || isDestroyed())
            return false;
        LocalWorld.SignIn own = LocalWorld.take();
        if (own == null)
            return false;
        if (!own.launch.canLaunch(this)) {
            say(LocalWorld.EXPIRED);
            return true;
        }
        answered();
        gameStarted = 0;
        gameInOwnWorld = false;
        enterOwnWorld(own);
        return true;
    }

    private void reconcileGameplay(boolean recovered) {
        if (base == null || busy || current == null)
            return;
        if (waitingForAccess) {
            waitingForAccess = false;
            if (canReadAnywhere())
                useCopy(new File(Environment.getExternalStorageDirectory(), SHARED));
            acceptOwnWorld();
            return;
        }
        if (acceptOwnWorld())
            return;
        GameSession live = GameSession.current(this);
        if (live != null) {
            if (!live.sameLaunch(watchingGame) || watchingGame.isStarting() != live.isStarting()) {
                watchingGame = live;
                refreshSessionCard();
            }
            sessionWatchdog.removeCallbacks(checkGameProcess);
            sessionWatchdog.postDelayed(checkGameProcess, 1500);
            return;
        }
        boolean wasOwnWorld = gameStarted != 0 && gameInOwnWorld
                || watchingGame != null && !watchingGame.isStarting() && watchingGame.world == GameSession.World.PHONE;
        watchingGame = null;
        gameInOwnWorld = false;
        String why = gameStarted == 0 ? null : signInProblem(gameStarted);
        // an add-on that stops the game does it as the game starts: say where the switch is
        if (why == null && gameStarted != 0 && gameHadAddons && System.currentTimeMillis() - gameStarted < 25000)
            why = "The game closed soon after it started. If it keeps doing that, switch Add-ons off under This "
                    + "phone, and tell us.";
        gameStarted = 0;
        // the game may have changed things: a visit's state, the log, the files' line, which add-ons are on
        if (asking == null && (current == addonsPage || current == morePage) && addonSwitches != null)
            addonSwitches = addons.switches();
        if (asking == null && (current == homePage || current == welcomePage || current == lockedPage
                || current == logPage || current == addonsPage || current == morePage))
            show(current);
        if (why != null)
            say(why);
        else if (wasOwnWorld)
            openOwnWorld();     // the client ended; return to the phone world's status page
        else if (recovered)
            say("The game closed. If it still says you are signed in, wait a minute and try again.");
    }

    @Override
    public void onBackPressed() {
        if (asking != null) {
            answered();
            return;
        }
        if (busy)
            return;
        if (back.isEmpty()) {
            super.onBackPressed();
            return;
        }
        show(back.pop());
    }

    @Override
    protected void onDestroy() {
        sessionWatchdog.removeCallbacks(checkGameProcess);
        stop = true;
        worker.shutdown();
        super.onDestroy();
    }
}
