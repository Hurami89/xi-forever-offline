package com.xifo.servercontrol;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.PendingIntent;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.BatteryManager;
import android.os.PowerManager;
import android.app.ActivityManager;
import android.content.pm.PackageManager;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.text.Editable;
import android.text.InputFilter;
import android.net.Uri;
import android.text.InputType;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.TextUtils;
import android.text.TextWatcher;
import android.text.style.ForegroundColorSpan;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.Window;
import android.view.inputmethod.InputMethodManager;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.BaseAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.CompoundButton;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.HorizontalScrollView;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.ScrollView;
import android.widget.Spinner;
import android.widget.Switch;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import android.content.ContentResolver;
import android.database.Cursor;
import android.provider.DocumentsContract;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;

/**
 * XIFO Server: start, stop and set up the XI: Forever Offline server that runs in Termux on this phone.
 * Every action is a command sent to Termux (its RUN_COMMAND service), which runs
 * $PREFIX/bin/xifo-ctl from xifo-phone-setup.sh and hands the output back here.
 */
public class MainActivity extends Activity {

    // ---------------------------------------------------------------- look
    // set from the chosen look (Look.java) before any view is made
    static Look L = Look.DARK_FANTASY;
    static int CARD, CARD2, TEXT, MUTED, ACCENT, GREEN, RED, AMBER;
    static Typeface FONT, FONT_SEMI, FONT_BOLD, FONT_CINZEL;

    static void useLook(Look look) {
        L = look;
        CARD = look.panel;
        CARD2 = look.row;
        TEXT = look.text;
        MUTED = look.muted;
        ACCENT = look.accent;
        GREEN = look.good;
        RED = look.bad;
        AMBER = look.warn;
    }

    void loadFonts() {
        if (FONT != null) {
            return;
        }
        try {
            FONT = Typeface.createFromAsset(getAssets(), "fonts/Selawik-Regular.ttf");
            FONT_SEMI = Typeface.createFromAsset(getAssets(), "fonts/Selawik-Semibold.ttf");
            FONT_BOLD = Typeface.createFromAsset(getAssets(), "fonts/Selawik-Bold.ttf");
            FONT_CINZEL = Typeface.createFromAsset(getAssets(), "fonts/Cinzel-Bold.ttf");
        } catch (Exception e) {
            FONT = Typeface.DEFAULT;
            FONT_SEMI = Typeface.DEFAULT_BOLD;
            FONT_BOLD = Typeface.DEFAULT_BOLD;
            FONT_CINZEL = Typeface.SERIF;
        }
    }

    static Typeface titleFont() {
        return L.cinzelTitles ? FONT_CINZEL : FONT_BOLD;
    }

    // ---------------------------------------------------------------- Termux
    static final String TERMUX = "com.termux";
    static final String PERMISSION = "com.termux.permission.RUN_COMMAND";
    static final String CTL = "/data/data/com.termux/files/usr/bin/xifo-ctl";
    static final String HOME = "/data/data/com.termux/files/home";
    static final int FLAG_MUTABLE = 0x02000000; // PendingIntent.FLAG_MUTABLE (Android 12)

    static final String[] PROCS = { "xi_connect", "xi_search", "xi_profile", "xi_world", "xi_map" };
    static final String[] PROC_NAMES = { "connect", "search", "profile", "world", "map" };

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

    final HashMap<Integer, Done> waiting = new HashMap<Integer, Done>();
    int nextRequest = 1000;
    final Handler ui = new Handler(Looper.getMainLooper());
    boolean resumed;
    boolean ready;

    // ---------------------------------------------------------------- screens
    FrameLayout content;
    TextView busyText;
    LinearLayout tabBar;
    static final int TAB_COUNT = 7;
    final LinearLayout[] tabs = new LinearLayout[TAB_COUNT];
    final Icon[] tabIcons = new Icon[TAB_COUNT];
    final TextView[] tabLabels = new TextView[TAB_COUNT];
    LinearLayout navBar;
    int tab = 0;
    View[] pages = new View[TAB_COUNT];
    View setupPage;
    LinearLayout restartBanner;

    // server page
    TextView stateText, procText, actionText, addrText, addrMode, connectLine, updatedText;
    EditText ipEdit, nameEdit;
    Switch accountsSwitch;
    boolean quietSwitch;
    Spinner addrSpinner;
    LinearLayout fixedRow, relayBox;
    EditText relayEdit;
    TextView addrHelp, relayPhone;
    String tailscaleNow = "";
    String addrModeNow = "";
    boolean choosingFixed; // picked "A fixed address", not typed one yet
    String serverName = "";
    boolean accountCreation = true;
    String wifiAddress = "";
    String fingerprint = "";
    LinearLayout accountsList;

    // updates
    TextView updText, updMsg, updProgress;
    Button updNowBtn;
    Switch notifySwitch, autoUpdateSwitch;
    boolean quietUpdateSwitch;
    boolean updating;
    long lastUpdateCheck;
    final Runnable updatePoll = new Runnable() {
        public void run() {
            pollUpdate();
        }
    };
    static final String FRIEND_BOOT = "xiforever-phone.ini";
    static final String[] ADDR_MODES = { "auto", "tailscale", "public", "ipv6", "relay", "fixed" };
    static final String[] ADDR_LABELS = { "Same Wi-Fi (automatic)", "Tailscale (friends anywhere)",
            "Internet (router port forwarding)", "IPv6 (Starlink; visitors need the newest launcher)",
            "A relay server (Starlink, shared internet)", "A fixed address" };
    Button startBtn, stopBtn, restartBtn;
    boolean serverBusy;
    boolean statusInFlight;
    String state = "";
    String address = "";

    // world page
    /** The World, Bots and Rules tabs: the same kind of page, each with its own sections. World and Bots come from
     *  xifoctl.lua WORLD (by tab); Rules from xifo_rules.py, which runs the PC launcher's own rule code. */
    static class OptionsPage {
        final String tab;
        final String[] listArgs;
        final String setCmd;
        final boolean rules;
        LinearLayout list;
        boolean loaded;
        TextView presetLine;
        JSONArray presets;

        OptionsPage(String tab) {
            this.tab = tab;
            this.rules = "rules".equals(tab);
            this.listArgs = rules ? new String[] { "rules" } : new String[] { "world", tab };
            this.setCmd = rules ? "rules-set" : "world-set";
        }
    }

    final OptionsPage worldPage = new OptionsPage("world");
    final OptionsPage botsPage = new OptionsPage("bots");
    final OptionsPage rulesPage = new OptionsPage("rules");

    // settings page
    Spinner fileSpinner;
    EditText searchEdit;
    CheckBox changedOnly;
    ListView settingsListView;
    TextView settingsInfo;
    final List<String> fileNames = new ArrayList<String>();
    final List<Setting> allSettings = new ArrayList<Setting>();
    final List<Setting> shownSettings = new ArrayList<Setting>();
    SettingsAdapter settingsAdapter;
    String currentFile = null;
    boolean filesLoaded;
    int fileLoadToken = 0;

    // log page
    Spinner logSpinner;
    TextView logText;
    ScrollView logScroll;
    static final String[] LOG_LABELS = { "Map server", "World server", "Connect server", "Search server", "Database", "Last start",
            "IPv6 bridge", "Open world", "All logs" };
    static final String[][] LOG_ARGS = { { "log", "map" }, { "log", "world" }, { "log", "connect" }, { "log", "search" }, { "log", "db" }, { "log", "run" },
            { "log", "bridge6" }, { "log", "coop" }, { "log", "all" } };

    // backups page
    Spinner backupSpinner;
    boolean backupSpinnerReady;
    int backupHoursNow = -1;
    TextView backupInfo, backupLast, backupStorage, importStatus;
    LinearLayout importList;
    boolean importing, backingUp;
    static final int[] BACKUP_HOURS = { 0, 2, 4, 6, 12, 24 };
    static final String[] BACKUP_LABELS = { "Off", "Every 2 hours", "Every 4 hours", "Every 6 hours", "Every 12 hours", "Every 24 hours" };

    // setup page
    TextView setupTermux, setupPermission, setupServer, setupError;
    // (1.15) the app sets everything up itself: Termux from its GitHub page, the setup script it carries, the progress
    Button getTermuxBtn, allowBtn, startSetupBtn, copyCmdBtn;
    TextView termuxNote, setupCmd, setupProgress;
    boolean downloadingTermux, pendingInstall, checkingSetup;
    String termuxFile;
    final java.util.HashSet<Integer> quietRequests = new java.util.HashSet<Integer>();
    // Server > Updates: the phone tools this app carries (newer app: newer tools)
    TextView toolsText;
    Button toolsBtn;
    boolean toolsRunning;
    /** The setup's steps, by the start of what the script prints for each (its progress file). */
    static final String[][] SETUP_STEPS = {
        { "Updating Termux packages" }, { "Installing Ubuntu" }, { "Switching into Ubuntu" }, { "Installing build tools" },
        { "Setting up the database" }, { "Downloading the server code", "Pulling the latest" }, { "Downloading navigation" },
        { "Downloading the launcher" }, { "Installing dbtool" }, { "Building the server" },
        { "Creating the game database", "Updating the game database" }, { "Writing the server's rules" },
        { "Server installed", "All done" } };
    static final int BUILD_STEP = 10;

    /** While the setup screen shows: is the server there yet, and how far is the setup in Termux? */
    final Runnable setupPoll = new Runnable() {
        public void run() {
            if (resumed && !ready && termuxInstalled() && permissionGranted()) {
                checkReady(true);
            }
            ui.postDelayed(this, 8000);
        }
    };

    final Runnable autoRefresh = new Runnable() {
        public void run() {
            if (resumed && ready && tab == 0 && !serverBusy) {
                refreshStatus();
                if (statusPart != null && statusPart.getVisibility() == View.VISIBLE) {
                    showPhonePerf();
                    if (++perfTicks % 2 == 1) {
                        loadPerf();             // (every 16 seconds: it samples the server for a second in Termux)
                    }
                }
            }
            ui.postDelayed(this, 8000);
        }
    };

    // ================================================================ performance (Server > Status)
    View statusPart;
    LinearLayout perfServer, perfPhone;
    int perfTicks;
    boolean perfInFlight;
    JSONObject perfLast;

    static String gb(double mb) {
        return mb >= 1024 ? String.format(Locale.US, "%.1f GB", mb / 1024) : Math.round(mb) + " MB";
    }

    static String temp(double c) {
        return String.format(Locale.US, "%.0f \u00b0C (%.0f \u00b0F)", c, c * 9 / 5 + 32);
    }

    static String since(long seconds) {
        long h = seconds / 3600, m = seconds % 3600 / 60;
        return h > 0 ? h + " h " + m + " min" : m + " min";
    }

    void loadPerf() {
        if (perfInFlight) {
            return;
        }
        perfInFlight = true;
        ctl(new Done() {
            public void run(Result r) {
                perfInFlight = false;
                JSONObject o = json(r);
                if (problem(r) != null || o == null) {
                    perfServer.removeAllViews();
                    perfServer.addView(text(problem(r) != null ? problem(r) : "No answer.", 13, MUTED, false));
                    return;
                }
                perfLast = o;
                showServerPerf(o);
                showPhonePerf();
            }
        }, "perf");
    }

    void showServerPerf(JSONObject o) {
        perfServer.removeAllViews();
        JSONObject sv = o.optJSONObject("server");
        if (sv == null || !sv.optBoolean("running")) {
            perfServer.addView(text("The server is stopped.", 13, MUTED, false));
            return;
        }
        double cpu = sv.optDouble("cpu", 0);
        String head = String.format(Locale.US, "%.0f%% CPU  \u00b7  %s RAM", cpu, gb(sv.optDouble("ram_mb", 0)))
                + (sv.has("up_seconds") ? "  \u00b7  up " + since(sv.optLong("up_seconds")) : "");
        perfServer.addView(text(head, 15, cpu >= 60 ? AMBER : TEXT, true));
        JSONArray progs = sv.optJSONArray("programs");
        for (int i = 0; progs != null && i < progs.length(); i++) {
            JSONObject p = progs.optJSONObject(i);
            perfServer.addView(text(String.format(Locale.US, "%s  \u00b7  %.0f%% CPU  \u00b7  %s", p.optString("name"),
                    p.optDouble("cpu", 0), gb(p.optDouble("ram_mb", 0))), 13, MUTED, false));
        }
        perfServer.addView(text(String.format(Locale.US, "CPU is of the whole phone (%d cores).", o.optInt("cores", 1)),
                11, MUTED, false));
    }

    /** The phone: from Android (memory, battery, heat) and what Termux could read (CPU speeds, temperatures, GPU). */
    void showPhonePerf() {
        if (perfPhone == null) {
            return;
        }
        perfPhone.removeAllViews();
        try {
            ActivityManager am = (ActivityManager) getSystemService(Context.ACTIVITY_SERVICE);
            ActivityManager.MemoryInfo mi = new ActivityManager.MemoryInfo();
            am.getMemoryInfo(mi);
            double total = mi.totalMem / 1048576.0, free = mi.availMem / 1048576.0;
            int pct = (int) Math.round((total - free) * 100 / total);
            perfPhone.addView(text("RAM  \u00b7  " + gb(total - free) + " of " + gb(total) + " used (" + pct + "%)"
                    + (mi.lowMemory ? "  \u00b7  running low" : ""), 13, mi.lowMemory ? AMBER : TEXT, false));
        } catch (Exception ignored) {
        }
        JSONObject ph = perfLast == null ? null : perfLast.optJSONObject("phone");
        JSONArray freq = ph == null ? null : ph.optJSONArray("freq");
        if (freq != null && freq.length() > 0) {
            int lo = Integer.MAX_VALUE, hi = 0, top = 0;
            for (int i = 0; i < freq.length(); i++) {
                JSONObject f = freq.optJSONObject(i);
                lo = Math.min(lo, f.optInt("mhz"));
                hi = Math.max(hi, f.optInt("mhz"));
                top = Math.max(top, f.optInt("max_mhz"));
            }
            perfPhone.addView(text(String.format(Locale.US, "CPU speed  \u00b7  %d cores at %.1f\u2013%.1f GHz now%s",
                    freq.length(), lo / 1000.0, hi / 1000.0, top > 0 ? String.format(Locale.US, " (top %.1f GHz)", top / 1000.0) : ""),
                    13, TEXT, false));
        }
        JSONArray temps = ph == null ? null : ph.optJSONArray("temps");
        if (temps != null && temps.length() > 0) {
            StringBuilder t = new StringBuilder("Temperatures");
            boolean hot = false;
            for (int i = 0; i < temps.length(); i++) {
                JSONObject z = temps.optJSONObject(i);
                t.append(i == 0 ? "  \u00b7  " : "\n").append(z.optString("name")).append(": ").append(temp(z.optDouble("c")));
                hot |= z.optDouble("c") >= 70;
            }
            perfPhone.addView(text(t.toString(), 13, hot ? AMBER : TEXT, false));
        }
        if (ph != null && ph.has("gpu_busy")) {
            perfPhone.addView(text("GPU  \u00b7  " + ph.optInt("gpu_busy") + "% busy", 13, TEXT, false));
        }
        try {
            Intent b = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (b != null) {
                int level = b.getIntExtra(BatteryManager.EXTRA_LEVEL, -1), scale = b.getIntExtra(BatteryManager.EXTRA_SCALE, 100);
                int st = b.getIntExtra(BatteryManager.EXTRA_STATUS, -1);
                double c = b.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, 0) / 10.0;
                boolean charging = st == BatteryManager.BATTERY_STATUS_CHARGING || st == BatteryManager.BATTERY_STATUS_FULL;
                String line = "Battery  \u00b7  " + (level >= 0 ? Math.round(level * 100f / scale) + "%" : "?")
                        + (charging ? "  \u00b7  charging" : "  \u00b7  on battery") + (c > 0 ? "  \u00b7  " + temp(c) : "");
                perfPhone.addView(text(line, 13, c >= 45 ? AMBER : TEXT, false));
            }
        } catch (Exception ignored) {
        }
        if (Build.VERSION.SDK_INT >= 29) {
            try {
                PowerManager pm = (PowerManager) getSystemService(Context.POWER_SERVICE);
                int status = (Integer) PowerManager.class.getMethod("getCurrentThermalStatus").invoke(pm);
                String[] names = { "Normal", "Warm", "Hot", "Very hot: slowing down", "Critical", "Emergency", "Shutting down" };
                String line = "Heat  \u00b7  " + (status >= 0 && status < names.length ? names[status] : "?");
                if (Build.VERSION.SDK_INT >= 30) {
                    float head = (Float) PowerManager.class.getMethod("getThermalHeadroom", int.class).invoke(pm, 10);
                    if (!Float.isNaN(head) && head >= 0) {
                        line += String.format(Locale.US, "  \u00b7  %.0f%% of the way to slowing down", Math.min(head, 1.5f) * 100);
                    }
                }
                perfPhone.addView(text(line, 13, status >= 3 ? RED : status >= 2 ? AMBER : TEXT, false));
            } catch (Exception ignored) {
            }
        }
        if (ph != null && ph.has("disk_free_gb")) {
            perfPhone.addView(text(String.format(Locale.US, "Storage  \u00b7  %.0f GB free of %.0f GB",
                    ph.optDouble("disk_free_gb"), ph.optDouble("disk_total_gb")), 13, ph.optDouble("disk_free_gb") < 5 ? AMBER : TEXT, false));
        }
    }

    // ================================================================ lifecycle
    @Override
    protected void onCreate(Bundle saved) {
        super.onCreate(saved);
        CrashCatcher.install(this);
        final android.content.SharedPreferences prefs = getSharedPreferences("xifo", MODE_PRIVATE);
        final String lastCrash = CrashCatcher.load(this);
        if (lastCrash != null && prefs.getBoolean("starting", false)) {
            // it stopped while opening last time: show why, with nothing else that could stop it again
            showSafeCrashScreen(lastCrash);
            return;
        }
        prefs.edit().putBoolean("starting", true).commit();
        try {
            build(saved);
        } catch (RuntimeException e) {
            CrashCatcher.save(this, "stopped while opening", e);
            showSafeCrashScreen(CrashCatcher.load(this));
            return;
        }
        new Handler(Looper.getMainLooper()).postDelayed(new Runnable() {
            public void run() {
                prefs.edit().putBoolean("starting", false).apply();
            }
        }, 15000);
        if (lastCrash != null) {
            new Handler(Looper.getMainLooper()).post(new Runnable() {
                public void run() {
                    showCrashDialog(lastCrash);
                }
            });
        }
    }

    /** A crash report to copy: the next build can only fix what the report shows. */
    void copyReport(String trace) {
        ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        if (cm != null) {
            cm.setPrimaryClip(ClipData.newPlainText("XIFO Server crash report", trace));
            Toast.makeText(this, "Report copied. Paste it into your chat with Claude.", Toast.LENGTH_LONG).show();
        }
    }

    void shareReport(String trace) {
        Intent send = new Intent(Intent.ACTION_SEND);
        send.setType("text/plain");
        send.putExtra(Intent.EXTRA_SUBJECT, "XIFO Server crash report");
        send.putExtra(Intent.EXTRA_TEXT, trace);
        try {
            startActivity(Intent.createChooser(send, "Send the report"));
        } catch (RuntimeException e) {
            copyReport(trace);
        }
    }

    /** Plain Android views only (no looks, fonts or pictures), so this screen opens even if those are the problem. */
    void showSafeCrashScreen(final String trace) {
        final String report = trace == null ? "(no report was saved)" : trace;
        ScrollView sv = new ScrollView(this);
        sv.setBackgroundColor(0xFF15171C);
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        int pad = (int) (16 * getResources().getDisplayMetrics().density);
        col.setPadding(pad, pad * 2, pad, pad);
        sv.addView(col);
        TextView title = new TextView(this);
        title.setText("XIFO Server stopped while opening");
        title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 21);
        title.setTextColor(0xFFFFFFFF);
        col.addView(title);
        TextView msg = new TextView(this);
        msg.setText("Copy this report and paste it into your chat with Claude, so the cause can be fixed. "
                + "Try again opens the app normally.");
        msg.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        msg.setTextColor(0xFFC9CED8);
        msg.setPadding(0, pad / 2, 0, pad);
        col.addView(msg);
        Button copy = new Button(this);
        copy.setText("Copy the report");
        copy.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                copyReport(report);
            }
        });
        col.addView(copy);
        Button share = new Button(this);
        share.setText("Share the report");
        share.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                shareReport(report);
            }
        });
        col.addView(share);
        Button retry = new Button(this);
        retry.setText("Try again");
        retry.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                CrashCatcher.clear(MainActivity.this);
                getSharedPreferences("xifo", MODE_PRIVATE).edit().putBoolean("starting", false).commit();
                recreate();
            }
        });
        col.addView(retry);
        TextView t = new TextView(this);
        t.setText(report);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11);
        t.setTypeface(Typeface.MONOSPACE);
        t.setTextColor(0xFFE6E6E6);
        t.setTextIsSelectable(true);
        t.setPadding(0, pad, 0, 0);
        col.addView(t);
        setContentView(sv);
    }

    void showCrashDialog(final String trace) {
        try {
            new AlertDialog.Builder(this)
                    .setTitle("XIFO Server stopped last time")
                    .setMessage("Copy this report and paste it into your chat with Claude, so the cause can be fixed.\n\n" + trace)
                    .setPositiveButton("Copy the report", new DialogInterface.OnClickListener() {
                        public void onClick(DialogInterface d, int which) {
                            copyReport(trace);
                            CrashCatcher.clear(MainActivity.this);
                        }
                    })
                    .setNeutralButton("Share", new DialogInterface.OnClickListener() {
                        public void onClick(DialogInterface d, int which) {
                            shareReport(trace);
                            CrashCatcher.clear(MainActivity.this);
                        }
                    })
                    .setNegativeButton("Close", new DialogInterface.OnClickListener() {
                        public void onClick(DialogInterface d, int which) {
                            CrashCatcher.clear(MainActivity.this);
                        }
                    })
                    .show();
        } catch (RuntimeException ignored) {
            // (the activity is going away)
        }
    }

    void build(Bundle saved) {
        useLook(Look.byId(getSharedPreferences("xifo", MODE_PRIVATE).getString("look", "dark_fantasy")));
        loadFonts();
        Window w = getWindow();
        w.setStatusBarColor(L.nav[0]);
        w.setNavigationBarColor(L.nav[L.nav.length - 1]);

        // the look's picture behind everything
        FrameLayout frame = new FrameLayout(this);
        frame.setBackgroundColor(L.nav[L.nav.length - 1]);
        android.widget.ImageView backdrop = new android.widget.ImageView(this);
        int bgRes = getResources().getIdentifier(L.background, "drawable", getPackageName());
        if (bgRes != 0) {
            backdrop.setImageResource(bgRes);
        }
        backdrop.setScaleType(android.widget.ImageView.ScaleType.CENTER_CROP);
        frame.addView(backdrop, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        frame.addView(root, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // top bar: the app's name on the look's tab bar, what's running, and the gear
        LinearLayout header = new LinearLayout(this);
        header.setOrientation(LinearLayout.HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(dp(14), dp(4), dp(4), dp(4));
        header.setBackground(box(L.tabBar, 0, 9));
        TextView title = text("XIFO Server", 19, L.tabOff, true);
        title.setTypeface(titleFont());
        header.addView(title, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        busyText = text("", 13, L.tabOff, false);
        header.addView(busyText);
        android.widget.ImageView gear = new android.widget.ImageView(this);
        gear.setImageDrawable(new Icon(Icon.GEAR, L.tabOff));
        gear.setPadding(dp(9), dp(9), dp(9), dp(9));
        gear.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                showLookSheet();
            }
        });
        header.addView(gear, new LinearLayout.LayoutParams(dp(42), dp(42)));
        LinearLayout.LayoutParams hp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        hp.setMargins(dp(10), dp(8), dp(10), dp(4));
        root.addView(header, hp);

        // bottom bar (added to root after the pages)
        tabBar = new LinearLayout(this);
        tabBar.setOrientation(LinearLayout.VERTICAL);
        View navLine = new View(this);
        navLine.setBackgroundColor(L.navBorder);
        tabBar.addView(navLine, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Math.max(1, dp(1) / 2 + 1)));
        navBar = new LinearLayout(this);
        navBar.setOrientation(LinearLayout.HORIZONTAL);
        navBar.setBackground(new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, L.nav));
        navBar.setPadding(dp(4), dp(5), dp(4), dp(6));
        tabBar.addView(navBar);
        String[] names = { "Server", "World", "Bots", "Rules", "Config", "Backups", "Logs" };
        int[] icons = { Icon.SERVER, Icon.WORLD, Icon.BOTS, Icon.RULES, Icon.CONFIG, Icon.BACKUPS, Icon.LOGS };
        for (int i = 0; i < TAB_COUNT; i++) {
            final int index = i;
            LinearLayout item = new LinearLayout(this);
            item.setOrientation(LinearLayout.VERTICAL);
            item.setGravity(Gravity.CENTER_HORIZONTAL);
            android.widget.ImageView iv = new android.widget.ImageView(this);
            tabIcons[i] = new Icon(icons[i], L.navOff);
            iv.setImageDrawable(tabIcons[i]);
            iv.setPadding(dp(12), dp(3), dp(12), dp(3));
            item.addView(iv, new LinearLayout.LayoutParams(dp(48), dp(28)));
            TextView label = text(names[i], 11, L.navOff, false);
            label.setTypeface(FONT_SEMI);
            label.setGravity(Gravity.CENTER);
            item.addView(label);
            item.setOnClickListener(new View.OnClickListener() {
                public void onClick(View v) {
                    showTab(index);
                }
            });
            tabs[i] = item;
            tabLabels[i] = label;
            navBar.addView(item, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        }

        // "restart to apply" banner
        restartBanner = new LinearLayout(this);
        restartBanner.setOrientation(LinearLayout.HORIZONTAL);
        restartBanner.setGravity(Gravity.CENTER_VERTICAL);
        restartBanner.setPadding(dp(16), dp(8), dp(10), dp(8));
        restartBanner.setBackground(box(L.panel, L.title, L.panelRadius + 2));
        TextView bannerText = text("Saved. Restart the server to use the changes.", 14, AMBER, false);
        restartBanner.addView(bannerText, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        Button bannerBtn = button("Restart", true);
        bannerBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                serverAction("restart");
                showTab(0);
            }
        });
        restartBanner.addView(bannerBtn);
        LinearLayout.LayoutParams bp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        bp.setMargins(dp(12), dp(4), dp(12), dp(4));
        restartBanner.setVisibility(View.GONE);
        root.addView(restartBanner, bp);

        content = new FrameLayout(this);
        root.addView(content, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));
        root.addView(tabBar);
        setContentView(frame);

        pages[0] = buildServerPage();
        pages[1] = buildOptionsPage(worldPage, "World options",
                "The options the Windows launcher sets on a PC: the crowds in towns and how they behave. Saved here, used at the next start.");
        pages[2] = buildOptionsPage(botsPage, "Bot players",
                "Everything about the bot players: how many, how they grow, how they behave and talk. Saved here, used at the next start.");
        pages[3] = buildRulesPage();
        pages[4] = buildSettingsPage();
        pages[5] = buildBackupPage();
        pages[6] = buildLogPage();
        setupPage = buildSetupPage();
        for (View p : pages) {
            content.addView(p);
        }
        content.addView(setupPage);

        setReady(false); // the setup screen until Termux answers (onResume checks)
        ui.postDelayed(autoRefresh, 8000);
        ui.postDelayed(setupPoll, 8000);
    }

    @Override
    protected void onResume() {
        super.onResume();
        resumed = true;
        if (pendingInstall && termuxFile != null && canInstallApps()) {
            pendingInstall = false;        // back from "Install unknown apps", now allowed
            installTermux();
        }
        if (termuxFile != null && termuxInstalled()) {
            new java.io.File(ApkProvider.dir(this), termuxFile).delete();
            termuxFile = null;
        }
        if (ready) {
            updating = false;
            refreshStatus();
        } else {
            checkReady();
        }
    }

    @Override
    protected void onPause() {
        super.onPause();
        resumed = false;
    }

    @Override
    protected void onDestroy() {
        ui.removeCallbacks(autoRefresh);
        super.onDestroy();
    }

    // ================================================================ Termux link
    boolean termuxInstalled() {
        try {
            getPackageManager().getPackageInfo(TERMUX, 0);
            return true;
        } catch (PackageManager.NameNotFoundException e) {
            return false;
        }
    }

    boolean permissionGranted() {
        return checkSelfPermission(PERMISSION) == PackageManager.PERMISSION_GRANTED;
    }

    /** Run xifo-ctl in Termux with these arguments; done runs on the UI thread with the result. */
    void ctl(final Done done, String... args) {
        termux(done, Termux.CTL, args, "XIFO Server: " + args[0], false);
    }

    /** Run a program in Termux; quiet: no "Working…" (the setup screen's checks every few seconds). */
    void termux(final Done done, String path, String[] args, String label, boolean quiet) {
        int request = nextRequest++;
        PendingIntent reply = createPendingResult(request, new Intent().setPackage(getPackageName()), Termux.mutable());
        waiting.put(request, done);
        if (quiet) {
            quietRequests.add(request);
        }
        updateBusy();
        try {
            Termux.send(this, path, args, reply, false, label);
        } catch (Throwable cause) {
            waiting.remove(request);
            quietRequests.remove(request);
            updateBusy();
            Result r = new Result();
            r.err = 1;
            if (cause instanceof SecurityException) {
                r.errmsg = "Android blocked the command. Allow \"Run commands in Termux environment\" for XIFO Server.";
            } else {
                r.errmsg = "Couldn't reach Termux: " + cause.getMessage();
            }
            done.run(r);
        }
    }

    @Override
    protected void onActivityResult(int request, int code, Intent data) {
        if (request == REQ_DRIVE_TREE) {
            if (code == RESULT_OK && data != null && data.getData() != null) {
                setDriveTree(data.getData());
            }
            return;
        }
        Done done = waiting.remove(request);
        quietRequests.remove(request);
        updateBusy();
        if (done == null) {
            super.onActivityResult(request, code, data);
            return;
        }
        Result r = new Result();
        Bundle b = data == null ? null : data.getBundleExtra("result");
        if (b == null) {
            r.err = 1;
            r.errmsg = "Termux sent no answer.";
        } else {
            r.out = nz(b.getString("stdout"));
            r.errOut = nz(b.getString("stderr"));
            r.exit = b.getInt("exitCode", -1);
            r.err = b.getInt("err", -1);
            r.errmsg = nz(b.getString("errmsg"));
        }
        try {
            done.run(r);
        } catch (RuntimeException e) {
            // an answer the app didn't expect: report it instead of closing the app
            CrashCatcher.save(this, "had an error", e);
            String report = CrashCatcher.load(this);
            showCrashDialog(report != null ? report : String.valueOf(e));
        }
    }

    void updateBusy() {
        boolean loud = false;
        for (Integer k : waiting.keySet()) {
            if (!quietRequests.contains(k)) {
                loud = true;
                break;
            }
        }
        busyText.setText(loud ? "Working…" : "");
    }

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

    // ================================================================ readiness
    void checkReady() {
        checkReady(false);
    }

    void checkReady(final boolean poll) {
        boolean hasTermux = termuxInstalled();
        boolean hasPermission = hasTermux && permissionGranted();
        setupTermux.setText(mark(hasTermux) + "  1. Termux is installed");
        setupTermux.setTextColor(hasTermux ? GREEN : RED);
        setupPermission.setText(mark(hasPermission) + "  2. XIFO Server may send commands to Termux");
        setupPermission.setTextColor(hasPermission ? GREEN : RED);
        updateSetupButtons(hasTermux, hasPermission);
        if (!hasTermux || !hasPermission) {
            setupServer.setText(mark(false) + "  3. The server is built and answers");
            setupServer.setTextColor(MUTED);
            setReady(false);
            return;
        }
        if (checkingSetup) {
            return;
        }
        checkingSetup = true;
        if (!poll) {
            setupServer.setText("…  3. Checking the server in Termux");
            setupServer.setTextColor(MUTED);
        }
        termux(new Done() {
            public void run(Result r) {
                checkingSetup = false;
                String p = problem(r);
                JSONObject o = json(r);
                if (p == null && o != null) {
                    setupServer.setText(mark(true) + "  3. The server is built and answers");
                    setupServer.setTextColor(GREEN);
                    setupError.setText("");
                    setupProgress.setText("");
                    setReady(true);
                    applyStatus(o);
                } else {
                    setupServer.setText(mark(false) + "  3. The server is built and answers");
                    setupServer.setTextColor(RED);
                    readSetupProgress(r, p != null ? p : "Unexpected answer:\n" + lastLines(r.out + "\n" + r.errOut, 8));
                    if (ready) {
                        setReady(false);
                    }
                }
            }
        }, Termux.CTL, new String[] { "status" }, "XIFO Server: status", poll);
    }

    /** The setup's progress file in Termux (~/.xifo/progress): its first and last line, and whether it runs. */
    void readSetupProgress(final Result status, final String statusProblem) {
        if (!status.ran()) {          // Termux takes no commands yet: the setup hasn't started (it switches that on first)
            showSetupProgress(null, status, statusProblem);
            return;
        }
        String sh = "f=$HOME/.xifo/progress; if [ -s \"$f\" ]; then head -n 1 \"$f\"; tail -n 1 \"$f\"; "
                + "else echo NONE; echo NONE; fi; "
                + "if pgrep -f '[s]etup\\.sh' >/dev/null 2>&1; then echo RUNNING; else echo IDLE; fi";
        termux(new Done() {
            public void run(Result r) {
                showSetupProgress(r, status, statusProblem);
            }
        }, Termux.BASH, new String[] { "-c", sh }, "XIFO Server: setup progress", true);
    }

    void showSetupProgress(Result r, Result status, String statusProblem) {
        boolean started = getSharedPreferences("xifo", MODE_PRIVATE).getBoolean("setupStarted", false);
        String waitText = "Waiting for the setup to start in Termux: paste the copied command there "
                + "(long-press, Paste) and press Enter.";
        String[] l = r == null || !r.ran() ? new String[0] : r.out.trim().split("\n");
        if (l.length < 3 || l[0].startsWith("NONE")) {
            if (status.errmsg.contains("allow-external-apps") || l.length >= 3) {
                setupProgress.setText(started ? waitText : "The server isn't set up on this phone yet. Tap Start setup.");
                setupProgress.setTextColor(MUTED);
                setupError.setText(started || l.length < 3 ? "" : statusProblem);
            } else {
                setupProgress.setText("");
                setupError.setText(statusProblem);
            }
            return;
        }
        long start = firstNumber(l[0]);
        String last = l[1].trim();
        String msg = last.indexOf(' ') > 0 ? last.substring(last.indexOf(' ') + 1).trim() : last;
        boolean running = "RUNNING".equals(l[2].trim());
        long now = System.currentTimeMillis() / 1000;
        setupError.setText("");
        if (msg.startsWith("FAILED:")) {
            setupProgress.setText("The setup stopped:\n" + msg.substring(7).trim()
                    + "\n\nTap Start setup to try again. It picks up where it left off.");
            setupProgress.setTextColor(AMBER);
        } else if (msg.equals("DONE")) {
            setupProgress.setText("The setup finished. Connecting to the server…");
            setupProgress.setTextColor(GREEN);
        } else if (!running) {
            setupProgress.setText("The setup isn't running (was Termux closed?). It got to: " + msg
                    + "\n\nTap Start setup again. It picks up where it stopped.");
            setupProgress.setTextColor(AMBER);
        } else {
            int step = setupStep(msg);
            setupProgress.setText((step > 0 ? "Step " + step + " of " + SETUP_STEPS.length + ": " : "") + msg
                    + "\nRunning for " + duration(now - start)
                    + (step == BUILD_STEP ? "\nThis is the long part. Keep the phone plugged in, and leave Termux running." : ""));
            setupProgress.setTextColor(TEXT);
        }
    }

    static int setupStep(String msg) {
        for (int i = 0; i < SETUP_STEPS.length; i++) {
            for (String start : SETUP_STEPS[i]) {
                if (msg.startsWith(start)) {
                    return i + 1;
                }
            }
        }
        return 0;
    }

    static long firstNumber(String line) {
        try {
            return Long.parseLong(line.trim().split(" ")[0]);
        } catch (RuntimeException e) {
            return System.currentTimeMillis() / 1000;
        }
    }

    static String duration(long seconds) {
        long m = Math.max(0, seconds) / 60;
        return m >= 60 ? (m / 60) + " h " + (m % 60) + " min" : m + " min";
    }

    void updateSetupButtons(boolean hasTermux, boolean hasPermission) {
        getTermuxBtn.setVisibility(hasTermux ? View.GONE : View.VISIBLE);
        getTermuxBtn.setEnabled(!downloadingTermux);
        if (hasTermux && !downloadingTermux) {
            termuxNote.setText("");
        }
        allowBtn.setVisibility(hasTermux && !hasPermission ? View.VISIBLE : View.GONE);
        startSetupBtn.setEnabled(hasTermux && hasPermission);
        startSetupBtn.setAlpha(hasTermux && hasPermission ? 1f : 0.45f);
    }

    // ---------------------------------------------------------------- getting Termux
    void getTermux() {
        if (downloadingTermux) {
            return;
        }
        if (termuxFile != null && new java.io.File(ApkProvider.dir(this), termuxFile).isFile()) {
            installTermux();              // downloaded already: just install it
            return;
        }
        downloadingTermux = true;
        getTermuxBtn.setEnabled(false);
        termuxNote.setTextColor(MUTED);
        termuxNote.setText("Finding the newest Termux on its GitHub page…");
        new Thread(new Runnable() {
            public void run() {
                try {
                    final String[] asset = SetupKit.termuxAsset();
                    final String name = SetupKit.downloadTermux(MainActivity.this, asset[1], new SetupKit.Progress() {
                        public void at(final long done, final long total) {
                            ui.post(new Runnable() {
                                public void run() {
                                    termuxNote.setText("Downloading Termux " + asset[2] + "… "
                                            + (total > 0 ? (done * 100 / total) + "%" : (done >> 20) + " MB"));
                                }
                            });
                        }
                    });
                    ui.post(new Runnable() {
                        public void run() {
                            downloadingTermux = false;
                            termuxFile = name;
                            getTermuxBtn.setEnabled(true);
                            termuxNote.setText("Downloaded Termux " + asset[2] + ". Install it in the window that opens.");
                            installTermux();
                        }
                    });
                } catch (final Exception e) {
                    ui.post(new Runnable() {
                        public void run() {
                            downloadingTermux = false;
                            getTermuxBtn.setEnabled(true);
                            termuxNote.setTextColor(AMBER);
                            termuxNote.setText("Couldn't download Termux (" + e.getMessage() + "). Check the internet "
                                    + "connection and tap Get Termux again, or get it yourself from " + SetupKit.TERMUX_PAGE);
                        }
                    });
                }
            }
        }).start();
    }

    boolean canInstallApps() {
        if (Build.VERSION.SDK_INT < 26) {
            return true;
        }
        try {
            return (Boolean) PackageManager.class.getMethod("canRequestPackageInstalls").invoke(getPackageManager());
        } catch (Exception e) {
            return true;
        }
    }

    void installTermux() {
        if (!canInstallApps()) {
            pendingInstall = true;
            toast("Allow XIFO Server to install apps, then come back here.");
            try {
                startActivity(new Intent("android.settings.MANAGE_UNKNOWN_APP_SOURCES",
                        android.net.Uri.parse("package:" + getPackageName())));
            } catch (RuntimeException e) {
                termuxNote.setText("Allow \"Install unknown apps\" for XIFO Server in Android's settings, then tap Get Termux again.");
            }
            return;
        }
        Intent i = new Intent(Intent.ACTION_VIEW);
        i.setDataAndType(ApkProvider.uri(termuxFile), "application/vnd.android.package-archive");
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK);
        try {
            startActivity(i);
        } catch (RuntimeException e) {
            termuxNote.setTextColor(AMBER);
            termuxNote.setText("Android couldn't open the installer (" + e.getMessage() + "). Get Termux from "
                    + SetupKit.TERMUX_PAGE);
        }
    }

    // ---------------------------------------------------------------- the setup in Termux
    void startSetup() {
        if (Build.VERSION.SDK_INT < 29
                && checkSelfPermission("android.permission.WRITE_EXTERNAL_STORAGE") != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] { "android.permission.WRITE_EXTERNAL_STORAGE" }, 3);
            return;
        }
        String path;
        try {
            path = SetupKit.writeScript(this);
        } catch (Exception e) {
            setupError.setText("Couldn't put the setup script in Download/XIFO: " + e.getMessage());
            return;
        }
        String cmd = SetupKit.firstCommand(path);
        setupCmd.setText(cmd);
        setupCmd.setVisibility(View.VISIBLE);
        copyCmdBtn.setVisibility(View.VISIBLE);
        copySetupCommand();
        getSharedPreferences("xifo", MODE_PRIVATE).edit().putBoolean("setupStarted", true).apply();
        setupProgress.setText("Copied. In Termux: long-press, Paste, then Enter. Allow storage when Android asks.");
        setupProgress.setTextColor(TEXT);
        Intent open = getPackageManager().getLaunchIntentForPackage(Termux.PACKAGE);
        if (open != null) {
            startActivity(open);
        }
    }

    void copySetupCommand() {
        ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
        cm.setPrimaryClip(ClipData.newPlainText("XIFO setup", setupCmd.getText()));
        toast("Copied. In Termux: long-press, Paste, Enter.");
    }

    // ---------------------------------------------------------------- phone tools (a newer app carries newer ones)
    int appVersion() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionCode;
        } catch (Exception e) {
            return 0;
        }
    }

    void checkTools() {
        termux(new Done() {
            public void run(Result r) {
                if (toolsText == null) {
                    return;
                }
                if (!r.ran()) {
                    toolsText.setText("Termux didn't answer, so the phone tools can't be checked yet.\n" + problem(r));
                    toolsText.setTextColor(AMBER);
                    return;
                }
                String first = r.out.trim().split("\n")[0].trim();
                long have;
                try {
                    have = Long.parseLong(first);
                } catch (NumberFormatException e) {
                    have = -1;
                }
                long app = appVersion();
                // any other number means the tools came from another build (for example a test script): update them
                boolean older = have != app;
                toolsText.setText(older
                        ? "Phone tools: " + (have < 0 ? "not readable (Termux answered: " + first + ")" : "version " + have)
                          + ". This app carries version " + app + ", which its newest features need. Tap Update phone tools "
                          + "(the server must be stopped). It doesn't rebuild the server."
                        : "Phone tools: version " + have + ". Up to date with this app (" + app + ").");
                toolsText.setTextColor(older ? AMBER : MUTED);
                toolsBtn.setVisibility(older && !toolsRunning ? View.VISIBLE : View.GONE);
            }
        }, Termux.BASH, new String[] { "-c", "cat $HOME/.xifo/tools-version 2>/dev/null || echo 0" },
                "XIFO Server: phone tools version", true);
    }

    void updatePhoneTools() {
        if (!(state.isEmpty() || "stopped".equals(state))) {
            toast("Stop the server first: its start script is one of the files that change.");
            return;
        }
        if (Build.VERSION.SDK_INT < 29
                && checkSelfPermission("android.permission.WRITE_EXTERNAL_STORAGE") != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] { "android.permission.WRITE_EXTERNAL_STORAGE" }, 4);
            return;
        }
        String path;
        try {
            path = SetupKit.writeScript(this);
        } catch (Exception e) {
            toolsText.setText("Couldn't put the tools in Download/XIFO: " + e.getMessage());
            toolsText.setTextColor(AMBER);
            return;
        }
        toolsRunning = true;
        toolsBtn.setVisibility(View.GONE);
        toolsText.setText("Updating the phone tools in Termux…");
        toolsText.setTextColor(TEXT);
        termux(new Done() {
            public void run(Result r) {
                toolsRunning = false;
                String out = (r.out + "\n" + r.errOut).replaceAll("\u001B\\[[;\\d]*m", "");
                if (r.ran() && r.exit == 0) {
                    toast("The phone tools are up to date.");
                    checkTools();
                    refreshStatus();
                } else {
                    String p = problem(r);
                    toolsText.setText("The update didn't finish:\n" + (r.ran() ? lastLines(out, 6) : p)
                            + (out.contains("Permission denied") || out.contains("No such file")
                               ? "\n\nTermux may not see Download: run termux-setup-storage in Termux, allow it, and try again." : ""));
                    toolsText.setTextColor(AMBER);
                    toolsBtn.setVisibility(View.VISIBLE);
                }
            }
        }, Termux.BASH, new String[] { path, "--tools" }, "XIFO Server: update phone tools", false);
    }

    void setReady(boolean ok) {
        ready = ok;
        tabBar.setVisibility(ok ? View.VISIBLE : View.GONE);
        if (ok) {
            setupPage.setVisibility(View.GONE);
            boolean notify = getSharedPreferences("xifo", MODE_PRIVATE).getBoolean("notify", true);
            UpdateJob.schedule(this, notify);
            checkTools();
            if (notify && !getSharedPreferences("xifo", MODE_PRIVATE).getBoolean("askedNotify", false)) {
                getSharedPreferences("xifo", MODE_PRIVATE).edit().putBoolean("askedNotify", true).apply();
                askNotificationPermission();
            }
            showTab(tab);
        } else {
            for (View p : pages) {
                p.setVisibility(View.GONE);
            }
            restartBanner.setVisibility(View.GONE);
            setupPage.setVisibility(View.VISIBLE);
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(requestCode, permissions, results);
        boolean granted = results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED;
        if (requestCode == 3 && granted) {
            startSetup();
            return;
        }
        if (requestCode == 4 && granted) {
            updatePhoneTools();
            return;
        }
        checkReady();
    }

    View buildSetupPage() {
        ScrollView sv = new ScrollView(this);
        LinearLayout col = column();
        sv.addView(col);

        LinearLayout c = card(col, "Set up the server on this phone");
        c.addView(space(8));
        c.addView(text("The server runs in Termux, a Linux app for Android, and is built on the phone itself. This app "
                + "gets Termux and starts the setup for you. The build takes a few hours on most phones: keep the phone "
                + "plugged in.", 14, MUTED, false));
        c.addView(space(14));
        setupTermux = text("", 15, TEXT, false);
        setupPermission = text("", 15, TEXT, false);
        setupServer = text("", 15, MUTED, false);
        c.addView(setupTermux);
        c.addView(space(8));
        c.addView(setupPermission);
        c.addView(space(8));
        c.addView(setupServer);
        c.addView(space(10));
        setupError = text("", 14, AMBER, false);
        c.addView(setupError);

        // 1. Termux
        LinearLayout t = card(col, "1. Get Termux");
        t.addView(space(6));
        t.addView(text("From Termux's own GitHub page (the Play Store version is too old). Android asks you to allow "
                + "XIFO Server to install apps the first time.", 14, MUTED, false));
        t.addView(space(10));
        getTermuxBtn = button("Get Termux", true);
        getTermuxBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                getTermux();
            }
        });
        t.addView(getTermuxBtn);
        termuxNote = text("", 13, MUTED, false);
        termuxNote.setPadding(0, dp(6), 0, 0);
        t.addView(termuxNote);

        // 2. permission
        LinearLayout a = card(col, "2. Let this app use Termux");
        a.addView(space(6));
        a.addView(text("Tap Allow and accept \"Run commands in Termux environment\".", 14, MUTED, false));
        a.addView(space(10));
        allowBtn = button("Allow", true);
        allowBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                requestPermissions(new String[] { PERMISSION }, 1);
            }
        });
        a.addView(allowBtn);

        // 3. the setup
        LinearLayout b = card(col, "3. Build the server");
        b.addView(space(6));
        b.addView(text("Tap Start setup. It copies one command and opens Termux: long-press there, tap Paste, then press "
                + "Enter, and allow storage when Android asks. Termux only runs commands that are typed or pasted into "
                + "it the first time, so this is the one step you do by hand. After that, follow the progress here.",
                14, MUTED, false));
        b.addView(space(10));
        LinearLayout row = row();
        startSetupBtn = button("Start setup", true);
        startSetupBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                startSetup();
            }
        });
        Button again = button("Check again", false);
        again.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                checkReady();
            }
        });
        row.addView(startSetupBtn, weight());
        row.addView(gap());
        row.addView(again, weight());
        b.addView(row);
        setupCmd = text("", 12, MUTED, false);
        setupCmd.setTypeface(Typeface.MONOSPACE);
        setupCmd.setTextIsSelectable(true);
        setupCmd.setPadding(0, dp(10), 0, 0);
        setupCmd.setVisibility(View.GONE);
        b.addView(setupCmd);
        copyCmdBtn = button("Copy the command again", false);
        copyCmdBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                copySetupCommand();
            }
        });
        copyCmdBtn.setVisibility(View.GONE);
        b.addView(copyCmdBtn);
        setupProgress = text("", 15, TEXT, false);
        setupProgress.setPadding(0, dp(12), 0, 0);
        b.addView(setupProgress);
        return sv;
    }

    // ================================================================ tabs
    void showTab(int index) {
        tab = index;
        for (int i = 0; i < TAB_COUNT; i++) {
            boolean on = i == index;
            tabIcons[i].setColor(on ? L.navOn : L.navOff);
            tabLabels[i].setTextColor(on ? L.navOn : L.navOff);
            tabLabels[i].setTypeface(on ? FONT_BOLD : FONT_SEMI);
            tabs[i].getChildAt(0).setBackground(on ? box(L.light ? 0x33FFFFFF : 0x1FFFFFFF, 0, 14) : null);
            pages[i].setVisibility(on && ready ? View.VISIBLE : View.GONE);
        }
        hideKeyboard();
        if (!ready) {
            return;
        }
        if (index == 0) {
            refreshStatus();
            loadAccounts();
            if (System.currentTimeMillis() - lastUpdateCheck > 30L * 60 * 1000) {
                checkUpdates();
            }
        } else if (index == 1 && !worldPage.loaded) {
            loadOptions(worldPage);
        } else if (index == 2 && !botsPage.loaded) {
            loadOptions(botsPage);
        } else if (index == 3 && !rulesPage.loaded) {
            loadOptions(rulesPage);
        } else if (index == 4 && !filesLoaded) {
            loadFiles();
        } else if (index == 5) {
            loadBackups();
        } else if (index == 6) {
            loadLog();
        }
    }

    void needRestart() {
        if ("running".equals(state) || "partial".equals(state)) {
            restartBanner.setVisibility(View.VISIBLE);
        } else {
            toast("Saved. It's used at the next start.");
        }
    }

    // ================================================================ server page
    View buildServerPage() {
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        FrameLayout parts = new FrameLayout(this);
        ScrollView svStatus = new ScrollView(this), svPlayers = new ScrollView(this), svUpdates = new ScrollView(this);
        ScrollView svOpen = new ScrollView(this);
        statusPart = svStatus;
        gmScroll = new ScrollView(this);
        LinearLayout col = column(), colPlayers = column(), colUpdates = column(), colOpen = column(), colGm = column();
        svStatus.addView(col);
        svPlayers.addView(colPlayers);
        svUpdates.addView(colUpdates);
        svOpen.addView(colOpen);
        gmScroll.addView(colGm);
        parts.addView(svStatus);
        parts.addView(svPlayers);
        parts.addView(svOpen);
        parts.addView(gmScroll);
        parts.addView(svUpdates);
        buildOpenWorldPart(colOpen);
        buildGmPart(colGm);
        LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        sp.setMargins(dp(10), dp(4), dp(10), dp(2));
        page.addView(segmented(new String[] { "Status", "Players", "Open world", "GM", "Updates" },
                new View[] { svStatus, svPlayers, svOpen, gmScroll, svUpdates }, new Runnable[] { null, new Runnable() {
                    public void run() {
                        if (ready) {
                            loadCharacters();
                            loadCharSaves();
                        }
                    }
                }, new Runnable() {
                    public void run() {
                        if (ready && !owLoaded) {
                            loadOpenWorld();
                        }
                    }
                }, new Runnable() {
                    public void run() {
                        if (ready) {
                            loadGmPlayers();
                            if (gmCommands == null) {
                                loadGmCommands();
                            }
                        }
                    }
                }, null }), sp);
        page.addView(parts, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));

        LinearLayout c = card(col, "Server");
        stateText = text("…", 28, TEXT, true);
        c.addView(stateText);
        c.addView(space(6));
        procText = text("", 14, MUTED, false);
        c.addView(procText);
        c.addView(space(14));
        LinearLayout r1 = row();
        startBtn = button("Start", true);
        stopBtn = button("Stop", false);
        restartBtn = button("Restart", false);
        startBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                serverAction("start");
            }
        });
        stopBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                serverAction("stop");
            }
        });
        restartBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                serverAction("restart");
            }
        });
        r1.addView(startBtn, weight());
        r1.addView(gap());
        r1.addView(stopBtn, weight());
        r1.addView(gap());
        r1.addView(restartBtn, weight());
        c.addView(r1);
        c.addView(space(10));
        actionText = text("", 14, MUTED, false);
        c.addView(actionText);

        // (1.15) the phone tools this app carries
        LinearLayout pt = card(colUpdates, "Phone tools");
        toolsText = text("Checking…", 14, MUTED, false);
        pt.addView(toolsText);
        pt.addView(space(10));
        toolsBtn = button("Update phone tools", true);
        toolsBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                updatePhoneTools();
            }
        });
        toolsBtn.setVisibility(View.GONE);
        pt.addView(toolsBtn);

        // updates from GitHub
        LinearLayout u = card(colUpdates, "Updates");
        updText = text("Not checked yet", 15, TEXT, false);
        u.addView(updText);
        updMsg = text("", 13, MUTED, false);
        u.addView(updMsg);
        u.addView(space(10));
        LinearLayout ur = row();
        Button check = button("Check now", false);
        check.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                checkUpdates();
            }
        });
        updNowBtn = button("Update now", true);
        updNowBtn.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                confirmUpdate();
            }
        });
        ur.addView(check, weight());
        ur.addView(gap());
        ur.addView(updNowBtn, weight());
        u.addView(ur);
        updProgress = text("", 12, MUTED, false);
        updProgress.setTypeface(Typeface.MONOSPACE);
        updProgress.setVisibility(View.GONE);
        updProgress.setPadding(0, dp(8), 0, 0);
        u.addView(updProgress);
        u.addView(space(8));
        notifySwitch = switchView();
        notifySwitch.setText("Notify me when there's an update");
        notifySwitch.setTextColor(TEXT);
        notifySwitch.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        notifySwitch.setPadding(0, dp(6), 0, dp(6));
        notifySwitch.setChecked(getSharedPreferences("xifo", MODE_PRIVATE).getBoolean("notify", true));
        notifySwitch.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            public void onCheckedChanged(CompoundButton b, boolean on) {
                getSharedPreferences("xifo", MODE_PRIVATE).edit().putBoolean("notify", on).apply();
                UpdateJob.schedule(MainActivity.this, on);
                if (on) {
                    askNotificationPermission();
                }
            }
        });
        u.addView(notifySwitch);
        autoUpdateSwitch = switchView();
        autoUpdateSwitch.setText("Install updates by themselves");
        autoUpdateSwitch.setTextColor(TEXT);
        autoUpdateSwitch.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        autoUpdateSwitch.setPadding(0, dp(6), 0, dp(6));
        autoUpdateSwitch.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            public void onCheckedChanged(CompoundButton b, final boolean on) {
                if (quietUpdateSwitch) {
                    return;
                }
                ctl(new Done() {
                    public void run(Result r) {
                        String p = problem(r);
                        if (p != null) {
                            toast(p);
                            quietUpdateSwitch = true;
                            autoUpdateSwitch.setChecked(!on);
                            quietUpdateSwitch = false;
                        }
                    }
                }, "update-config", on ? "on" : "off");
            }
        });
        u.addView(autoUpdateSwitch);
        u.addView(text("Updates are checked about every 4 hours. Automatic updates only install while the server is "
                + "stopped, never in the middle of a game, and a backup is saved first. After an update, friends "
                + "who join need the same XI: Forever Offline version.", 13, MUTED, false));

        // server name
        LinearLayout n = card(col, "Server name");
        n.addView(text("Shown at character select. Up to 15 letters. Used at the next start.", 13, MUTED, false));
        LinearLayout nr = row();
        nameEdit = edit("e.g. Billy's World", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_WORDS);
        nameEdit.setFilters(new InputFilter[] { new InputFilter.LengthFilter(15) });
        nameEdit.setSingleLine(true);
        nr.addView(nameEdit, weight());
        Button saveName = button("Save", false);
        saveName.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                saveServerName();
            }
        });
        nr.addView(saveName);
        n.addView(nr);

        // who can join, and how they reach this phone
        LinearLayout a = card(colPlayers, "Players and connecting");
        accountsSwitch = switchView();
        accountsSwitch.setText("New players can make accounts");
        accountsSwitch.setTextColor(TEXT);
        accountsSwitch.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        accountsSwitch.setPadding(0, dp(8), 0, dp(8));
        accountsSwitch.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            public void onCheckedChanged(CompoundButton b, boolean on) {
                if (!quietSwitch) {
                    setAccountCreation(on);
                }
            }
        });
        a.addView(accountsSwitch);
        a.addView(text("On: a player types a new account name and password at login and the account is made. "
                + "Off: only accounts that already exist can log in.", 13, MUTED, false));
        a.addView(space(14));
        a.addView(text("Players connect over", 13, MUTED, true));
        addrSpinner = spinner();
        ArrayAdapter<String> am = styledAdapter(ADDR_LABELS);
        addrSpinner.setAdapter(am);
        addrSpinner.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                pickAddressMode(ADDR_MODES[position]);
            }

            public void onNothingSelected(AdapterView<?> parent) {
            }
        });
        a.addView(addrSpinner);
        fixedRow = row();
        ipEdit = edit("e.g. 192.168.1.20", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        fixedRow.addView(ipEdit, weight());
        Button fix = button("Use it", false);
        fix.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                String ip = ipEdit.getText().toString().trim();
                if (!ip.matches("\\d{1,3}(\\.\\d{1,3}){3}")) {
                    toast("Type an address like 192.168.1.20");
                    return;
                }
                setIp(ip);
            }
        });
        fixedRow.addView(fix);
        fixedRow.setVisibility(View.GONE);
        a.addView(fixedRow);
        relayBox = column();
        relayBox.addView(space(4));
        relayPhone = text("", 13, TEXT, false);
        relayBox.addView(relayPhone);
        relayBox.addView(space(8));
        LinearLayout rs = row();
        Button copyRelay = button("Copy relay setup", false);
        copyRelay.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                relaySetup(false);
            }
        });
        rs.addView(copyRelay, weight());
        Button sendRelay = button("Send…", false);
        sendRelay.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                relaySetup(true);
            }
        });
        rs.addView(sendRelay);
        relayBox.addView(rs);
        relayBox.addView(space(8));
        relayBox.addView(text("The relay server's public address", 13, MUTED, true));
        LinearLayout rr = row();
        relayEdit = edit("e.g. 203.0.113.7", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        rr.addView(relayEdit, weight());
        Button useRelay = button("Use it", true);
        useRelay.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                String ip = relayEdit.getText().toString().trim();
                if (!ip.matches("\\d{1,3}(\\.\\d{1,3}){3}")) {
                    toast("Type the address the relay setup printed at the end, like 203.0.113.7");
                    return;
                }
                hideKeyboard();
                ctl(new Done() {
                    public void run(Result r) {
                        String p = problem(r);
                        if (p != null) {
                            toast(p);
                            return;
                        }
                        relayEdit.setText("");
                        choosingFixed = false;
                        needRestart();
                        refreshStatus();
                    }
                }, "ip", "relay", ip);
            }
        });
        rr.addView(useRelay);
        relayBox.addView(rr);
        relayBox.addView(space(6));
        Button checkRelay = button("Check the relay", false);
        checkRelay.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                toast("Checking through the relay…");
                ctl(new Done() {
                    public void run(Result r) {
                        String p = problem(r);
                        JSONObject o = json(r);
                        if (p != null || o == null) {
                            toast(p != null ? p : "No answer.");
                            return;
                        }
                        styled(dialog().setTitle(o.optBoolean("good") ? "The relay works" : "The relay didn't answer")
                                .setMessage(o.optString("message")).setPositiveButton("OK", null).show());
                    }
                }, "relay-check");
            }
        });
        relayBox.addView(checkRelay);
        relayBox.setVisibility(View.GONE);
        a.addView(relayBox);
        a.addView(space(6));
        addrHelp = text("", 13, MUTED, false);
        a.addView(addrHelp);
        a.addView(space(12));
        a.addView(text("Address to give players", 13, MUTED, true));
        addrText = text("…", 24, TEXT, true);
        a.addView(addrText);
        addrMode = text("", 13, MUTED, false);
        a.addView(addrMode);
        a.addView(space(8));
        connectLine = text("", 14, ACCENT, false);
        connectLine.setTypeface(Typeface.MONOSPACE);
        a.addView(connectLine);
        a.addView(space(10));
        LinearLayout cr = row();
        Button copy = button("Copy address", false);
        copy.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                if (address.isEmpty()) {
                    toast("No address yet.");
                    return;
                }
                clip("server address", address);
                toast("Copied " + address);
            }
        });
        cr.addView(copy, weight());
        a.addView(cr);

        // player accounts: one per friend, with a join message made for it
        LinearLayout pa = card(colPlayers, "Player accounts");
        pa.addView(text("Make an account for each friend, then send them the join message: it has their login and the "
                + "exact line for their game's start-up file. Tap an account to give it a new password and a new message.",
                13, MUTED, false));
        pa.addView(space(10));
        Button addPlayer = button("Add a player", true);
        addPlayer.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                accountDialog(null);
            }
        });
        pa.addView(addPlayer);
        accountsList = new LinearLayout(this);
        accountsList.setOrientation(LinearLayout.VERTICAL);
        pa.addView(accountsList);

        // characters: the players' characters, with Delete (the PC launcher's way, after a backup)
        LinearLayout pc = card(colPlayers, "Characters");
        pc.addView(text("Your players' characters. Delete takes a character's squad mates and their gear with it. "
                + "A backup of your world is saved first; stop the server before deleting.", 13, MUTED, false));
        pc.addView(space(8));
        charSaveInfo = text("Character saves: loading…", 13, MUTED, false);
        pc.addView(charSaveInfo);
        pc.addView(space(6));
        charPick = spinner();
        pc.addView(charPick);
        charPick.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            public void onItemSelected(AdapterView<?> parent, View view, int pos, long id) {
                if (pos < 0 || pos >= charIdList.size()) {
                    return;
                }
                int picked = charIdList.get(pos);
                if (picked != defaultCharId) {
                    selectDefaultCharacter(picked);
                }
            }

            public void onNothingSelected(AdapterView<?> parent) {
            }
        });
        LinearLayout saveRow = row();
        owButton(saveRow, "Save now", new View.OnClickListener() {
            public void onClick(View v) {
                saveCharacterNow();
            }
        });
        pc.addView(saveRow);
        pc.addView(space(8));
        pc.addView(text("Restore: pick a save from the folder. Stop the server first; the character's current data is replaced.",
                13, MUTED, false));
        saveFilePick = spinner();
        pc.addView(saveFilePick);
        LinearLayout restoreRow = row();
        owButton(restoreRow, "Restore", new View.OnClickListener() {
            public void onClick(View v) {
                askRestore();
            }
        });
        owButton(restoreRow, "Save folder", new View.OnClickListener() {
            public void onClick(View v) {
                askSaveFolder();
            }
        });
        pc.addView(restoreRow);
        LinearLayout driveRow = row();
        owButton(driveRow, "Restore from Drive", new View.OnClickListener() {
            public void onClick(View v) {
                askRestoreFromDrive();
            }
        });
        owButton(driveRow, "Copy all to Drive", new View.OnClickListener() {
            public void onClick(View v) {
                copyAllToDrive(0);
            }
        });
        pc.addView(driveRow);
        pc.addView(space(8));
        charsList = new LinearLayout(this);
        charsList.setOrientation(LinearLayout.VERTICAL);
        pc.addView(charsList);
        Button reloadChars = button("Reload", false);
        reloadChars.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                loadCharacters();
                loadCharSaves();
            }
        });
        pc.addView(reloadChars);

        // who is in the game now: name, job and zone (from the server's own login records)
        LinearLayout on = card(col, "Online now");
        onlineList = new LinearLayout(this);
        onlineList.setOrientation(LinearLayout.VERTICAL);
        onlineList.addView(text("…", 13, MUTED, false));
        on.addView(onlineList);

        // what the server's programs use, and the phone's own state (2026-12-20)
        LinearLayout pf = card(col, "Performance");
        pf.addView(text("Server", 13, MUTED, true));
        perfServer = column();
        perfServer.addView(text("…", 13, MUTED, false));
        pf.addView(perfServer);
        pf.addView(space(10));
        pf.addView(text("Phone", 13, MUTED, true));
        perfPhone = column();
        pf.addView(perfPhone);
        pf.addView(space(6));
        pf.addView(text("Android doesn't let apps see the whole phone's CPU use (the server's share is above), and "
                + "shows the temperatures and the GPU only on some phones. The server doesn't use the GPU.", 11, MUTED,
                false));

        LinearLayout t = card(col);
        LinearLayout r3 = row();
        updatedText = text("", 13, MUTED, false);
        r3.addView(updatedText, weight());
        Button refresh = button("Refresh", false);
        refresh.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                lastOnline = 0;
                refreshStatus();
            }
        });
        r3.addView(refresh);
        t.addView(r3);
        t.addView(space(8));
        t.addView(text("Keep Termux running in the background (its notification shows). Starting the server "
                + "also keeps the phone from sleeping until you stop it.", 13, MUTED, false));
        return page;
    }

    void refreshStatus() {
        if (statusInFlight) {
            return;
        }
        statusInFlight = true;
        ctl(new Done() {
            public void run(Result r) {
                statusInFlight = false;
                String p = problem(r);
                JSONObject o = json(r);
                if (p != null || o == null) {
                    if (!serverBusy) {
                        actionText.setText(p != null ? p : "No status answer.");
                        actionText.setTextColor(RED);
                    }
                    return;
                }
                if (r.out.contains("XIFO_UPDATING")) {
                    watchUpdate();
                }
                applyStatus(o);
                if (System.currentTimeMillis() - lastOnline >= 15000) {
                    loadOnline();
                }
            }
        }, "status");
    }

    LinearLayout onlineList;
    long lastOnline;
    boolean onlineInFlight;

    void loadOnline() {
        if (onlineInFlight || onlineList == null) {
            return;
        }
        if (!"running".equals(state)) {
            onlineList.removeAllViews();
            onlineList.addView(text("The server is stopped.", 13, MUTED, false));
            return;
        }
        onlineInFlight = true;
        lastOnline = System.currentTimeMillis();
        ctl(new Done() {
            public void run(Result r) {
                onlineInFlight = false;
                String p = problem(r);
                JSONObject o = json(r);
                onlineList.removeAllViews();
                JSONArray players = o == null ? null : o.optJSONArray("players");
                if (p != null || players == null) {
                    onlineList.addView(text(p != null ? p : "No answer.", 13, RED, false));
                    return;
                }
                if (!o.optBoolean("running")) {
                    onlineList.addView(text("The world is still starting.", 13, MUTED, false));
                    return;
                }
                if (players.length() == 0) {
                    onlineList.addView(text("Nobody is logged in.", 13, MUTED, false));
                }
                for (int i = 0; i < players.length(); i++) {
                    JSONObject pl = players.optJSONObject(i);
                    String job = pl.optString("job", "");
                    String zone = pl.optString("zone", "");
                    StringBuilder d = new StringBuilder();
                    if (!job.isEmpty()) {
                        d.append(job);
                    }
                    if (!zone.isEmpty()) {
                        d.append(d.length() > 0 ? "  \u00b7  " : "").append(zone);
                    }
                    d.append(d.length() > 0 ? "  \u00b7  " : "").append(pl.optBoolean("visitor") ? "visitor"
                            : "account " + pl.optString("account"));
                    owRow(onlineList, pl.optString("name"), d.toString());
                }
                int bots = o.optInt("bots");
                if (bots > 0) {
                    onlineList.addView(text("and " + bots + " bot player" + (bots == 1 ? "" : "s"), 12, MUTED, false));
                }
            }
        }, "online");
    }

    void applyStatus(JSONObject o) {
        state = o.optString("state", "");
        boolean built = o.optBoolean("built", true);
        boolean db = o.optBoolean("db", false);
        JSONObject procs = o.optJSONObject("procs");
        if (updating) {
            stateText.setText("Updating…");
            stateText.setTextColor(AMBER);
        } else if (!serverBusy) {
            if (!built) {
                stateText.setText("Not built yet");
                stateText.setTextColor(AMBER);
            } else if ("running".equals(state)) {
                stateText.setText("Running");
                stateText.setTextColor(GREEN);
            } else if ("partial".equals(state)) {
                stateText.setText("Partly running");
                stateText.setTextColor(AMBER);
            } else {
                stateText.setText("Stopped");
                stateText.setTextColor(MUTED);
            }
        }
        SpannableStringBuilder sb = new SpannableStringBuilder();
        for (int i = 0; i < PROCS.length; i++) {
            boolean up = procs != null && procs.optBoolean(PROCS[i], false);
            dot(sb, up);
            sb.append(PROC_NAMES[i]).append("   ");
        }
        dot(sb, db);
        sb.append("database");
        procText.setText(sb);

        address = o.optString("ip", "");
        wifiAddress = o.optString("detected", "");
        tailscaleNow = o.optString("tailscale", "");
        String mode = o.optString("ipMode", "auto");
        addrModeNow = mode;
        int mi = 0;
        for (int i = 0; i < ADDR_MODES.length; i++) {
            if (ADDR_MODES[i].equals(mode)) {
                mi = i;
            }
        }
        if (!choosingFixed) {
            if (addrSpinner.getSelectedItemPosition() != mi) {
                addrSpinner.setSelection(mi, false);
            }
            fixedRow.setVisibility("fixed".equals(mode) ? View.VISIBLE : View.GONE);
            showRelayBox(mode);
            addrHelp.setText(addressHelp(mode));
        }
        addrText.setText(address.isEmpty() ? "No address found" : address);
        if ("tailscale".equals(mode)) {
            addrMode.setText(address.isEmpty() ? "Tailscale isn't connected on this phone" : "This phone's Tailscale address");
        } else if ("public".equals(mode)) {
            addrMode.setText("Your internet address (as of the last check)");
        } else if ("ipv6".equals(mode)) {
            addrMode.setText(address.isEmpty() ? "No IPv6 address on this phone's network right now"
                    : "This phone's IPv6 address (visitors use the world link)");
        } else if ("relay".equals(mode)) {
            addrMode.setText(tailscaleNow.isEmpty() ? "Your relay server (Tailscale isn't connected on this phone!)"
                    : "Your relay server: players reach this phone through it");
        } else if ("fixed".equals(mode)) {
            addrMode.setText("Fixed in this app");
        } else {
            addrMode.setText(address.isEmpty() ? "No Wi-Fi address found: pick a fixed one" : "This phone on your Wi-Fi");
        }
        fingerprint = o.optString("fingerprint", "");
        serverName = o.optString("serverName", "");
        if (!nameEdit.hasFocus()) {
            nameEdit.setText(serverName);
        }
        accountCreation = o.optBoolean("accountCreation", true);
        quietSwitch = true;
        accountsSwitch.setChecked(accountCreation);
        quietSwitch = false;
        String zone = o.optString("zoneip", "");
        String line = address.isEmpty() ? "" : "xiloader --server " + address;
        if ("ipv6".equals(addrModeNow)) {
            line = address.isEmpty() ? "" : "Players join with the world link (Server > Open world)";
        } else if ("running".equals(state) && !zone.isEmpty() && !zone.equals(address)) {
            line += "\n(running on " + zone + " until the next start)";
        }
        connectLine.setText(line);
        updatedText.setText("Updated " + new SimpleDateFormat("HH:mm:ss", Locale.US).format(new Date()));
        updateButtons();
    }

    void dot(SpannableStringBuilder sb, boolean on) {
        int s = sb.length();
        sb.append("● ");
        sb.setSpan(new ForegroundColorSpan(on ? GREEN : (MUTED & 0x00FFFFFF) | 0x66000000), s, s + 1, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
    }

    void updateButtons() {
        boolean running = "running".equals(state) || "partial".equals(state);
        startBtn.setEnabled(!serverBusy && !updating && !running);
        stopBtn.setEnabled(!serverBusy && !updating && running);
        restartBtn.setEnabled(!serverBusy && !updating && running);
        if (updNowBtn != null) {
            updNowBtn.setEnabled(!updating && !serverBusy);
            updNowBtn.setAlpha(updNowBtn.isEnabled() ? 1f : 0.4f);
        }
        startBtn.setAlpha(startBtn.isEnabled() ? 1f : 0.4f);
        stopBtn.setAlpha(stopBtn.isEnabled() ? 1f : 0.4f);
        restartBtn.setAlpha(restartBtn.isEnabled() ? 1f : 0.4f);
    }

    void serverAction(final String what) {
        if (serverBusy) {
            return;
        }
        serverBusy = true;
        updateButtons();
        stateText.setText("start".equals(what) ? "Starting…" : "stop".equals(what) ? "Stopping…" : "Restarting…");
        stateText.setTextColor(AMBER);
        actionText.setTextColor(MUTED);
        actionText.setText("start".equals(what) || "restart".equals(what)
                ? "The database starts first. The map server then loads the zones, which takes a while the first time."
                : "");
        ctl(new Done() {
            public void run(Result r) {
                serverBusy = false;
                String p = problem(r);
                if (p != null) {
                    actionText.setText(p);
                    actionText.setTextColor(RED);
                } else {
                    String said = r.out.trim();
                    int at = said.indexOf("XIFO_STARTED");
                    if (at >= 0) {
                        String rest = said.substring(at + "XIFO_STARTED".length()).split("\n")[0].trim();
                        actionText.setText("Started on " + rest + ". Give the map server a minute before logging in.");
                    } else {
                        actionText.setText("stop".equals(what) ? "Stopped." : lastLines(said, 3));
                    }
                    actionText.setTextColor(MUTED);
                    if (!"stop".equals(what)) {
                        restartBanner.setVisibility(View.GONE);
                    }
                }
                owLoaded = false;          // (the open world's state moves with the server)
                refreshStatus();
            }
        }, what);
    }

    void askNotificationPermission() {
        if (Build.VERSION.SDK_INT >= 33
                && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(new String[] { "android.permission.POST_NOTIFICATIONS" }, 2);
        }
    }

    void checkUpdates() {
        lastUpdateCheck = System.currentTimeMillis();
        if (!updating) {
            updText.setText("Checking GitHub…");
            updText.setTextColor(MUTED);
        }
        ctl(new Done() {
            public void run(Result r) {
                if (r.out.contains("XIFO_UPDATING")) {
                    watchUpdate();
                }
                String p = problem(r);
                JSONObject o = json(r);
                if (p != null || o == null) {
                    if (!updating) {
                        updText.setText(p != null ? p : "No answer.");
                        updText.setTextColor(RED);
                    }
                    return;
                }
                quietUpdateSwitch = true;
                autoUpdateSwitch.setChecked(o.optBoolean("auto"));
                quietUpdateSwitch = false;
                if (updating) {
                    return;
                }
                String cur = o.optString("current");
                long curTime = o.optLong("currentTime");
                String latest = o.optString("latest");
                long latestTime = o.optLong("latestTime");
                String msg = o.optString("message", "");
                if (o.optBoolean("available")) {
                    updText.setText("Update available: " + latest + (latestTime > 0 ? " (" + when(latestTime) + ")" : ""));
                    updText.setTextColor(GREEN);
                    updMsg.setText((msg.isEmpty() ? "" : "\"" + msg + "\"\n") + "Installed: " + cur
                            + (curTime > 0 ? " (" + when(curTime) + ")" : ""));
                } else {
                    updText.setText("Up to date: " + cur + (curTime > 0 ? " (" + when(curTime) + ")" : ""));
                    updText.setTextColor(TEXT);
                    updMsg.setText("Checked " + new SimpleDateFormat("HH:mm", Locale.US).format(new Date()));
                }
            }
        }, "update-check");
    }

    void confirmUpdate() {
        styled(dialog()
                .setTitle("Update the server?")
                .setMessage("The server stops, a backup is saved to Download/XIFO-Backups, then Hurami's newest version "
                        + "is built and the database updated. If the server was running it starts again afterwards.\n\n"
                        + "A small update takes a few minutes; a big one can take much longer. Keep the phone charging.")
                .setPositiveButton("Update", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        ctl(new Done() {
                            public void run(Result r) {
                                String p = problem(r);
                                if (p != null) {
                                    toast(p);
                                    return;
                                }
                                watchUpdate();
                            }
                        }, "update");
                    }
                })
                .setNegativeButton("Cancel", null)
                .show());
    }

    void watchUpdate() {
        if (updating) {
            return;
        }
        updating = true;
        updText.setText("Updating…");
        updText.setTextColor(AMBER);
        updMsg.setText("");
        updProgress.setVisibility(View.VISIBLE);
        updateButtons();
        ui.removeCallbacks(updatePoll);
        ui.postDelayed(updatePoll, 1500);
    }

    void pollUpdate() {
        ctl(new Done() {
            public void run(Result r) {
                String[] lines = r.out.split("\n", 2);
                String head = lines[0].trim();
                String rest = lines.length > 1 ? lines[1] : "";
                String percent = "";
                java.util.regex.Matcher m = java.util.regex.Pattern.compile("\\[(\\d+)/(\\d+)\\]").matcher(rest);
                while (m.find()) {
                    int a = Integer.parseInt(m.group(1));
                    int b = Integer.parseInt(m.group(2));
                    if (b > 0) {
                        percent = "  " + (100 * a / b) + "%";
                    }
                }
                updProgress.setText(lastLines(rest, 6));
                if (head.startsWith("RUNNING")) {
                    updText.setText("Updating: " + head.substring("RUNNING".length()).trim() + percent);
                    if (resumed) {
                        ui.postDelayed(updatePoll, 4000);
                    } else {
                        updating = false; // looked at again when the app comes back
                    }
                    return;
                }
                updating = false;
                if (head.startsWith("DONE")) {
                    updText.setText("Updated to " + head.substring(4).trim());
                    updText.setTextColor(GREEN);
                    updMsg.setText("Friends who join need the same XI: Forever Offline version.");
                    updProgress.setVisibility(View.GONE);
                    filesLoaded = false;
                    worldPage.loaded = false;
                    botsPage.loaded = false;
                    rulesPage.loaded = false;
                    owLoaded = false;
                } else if (head.startsWith("FAILED")) {
                    updText.setText("The update didn't finish");
                    updText.setTextColor(RED);
                    updMsg.setText(head.substring(6).trim() + "\nYour world is unchanged in the backup from just before "
                            + "(Backups tab). The log is below.");
                }
                updateButtons();
                refreshStatus();
            }
        }, "update-status", "40");
    }

    String addressHelp(String mode) {
        if ("tailscale".equals(mode)) {
            return "For players anywhere, no router setup. Install the Tailscale app on this phone and on each "
                    + "player's PC. In Tailscale on the phone, share this device with them (or invite them to your "
                    + "tailnet). Everyone connects to the 100.x address below, your own PC included.";
        }
        if ("public".equals(mode)) {
            return "For players outside your home, over your home internet (not mobile data). On your router, "
                    + "forward these ports to this phone" + (wifiAddress.isEmpty() ? "" : " (" + wifiAddress + ")")
                    + ": TCP 54001, 54002, 54230, 54231 and UDP 54230. Give the phone a reserved address in the "
                    + "router so it doesn't change. Your own PC at home may need to use Same Wi-Fi instead.";
        }
        if ("ipv6".equals(mode)) {
            return "For internet that shares its IPv4 address (Starlink and others) but gives this phone an IPv6 "
                    + "address of its own. The game only speaks IPv4, so visitors' launchers pass it over IPv6 for "
                    + "them: they need the newest launcher (with IPv6 worlds) and IPv6 on their own internet.\n"
                    + "On your router, let incoming IPv6 through to this phone (its address is below) on TCP 54001, "
                    + "54002, 54230, 54231, 51220, 51240 and 54100, and UDP 54230. Players join with the world link "
                    + "(Server > Open world). If the address changes, the world follows it; links shared before "
                    + "then need sending again.";
        }
        if ("relay".equals(mode)) {
            return "For internet that can't take incoming connections (Starlink and other shared internet). A small "
                    + "rented server with a public address passes the game to this phone over Tailscale, and players "
                    + "(and the OPEN WORLDS list) use the server's address.\n"
                    + "1. Rent the smallest Ubuntu server from a cloud provider.\n"
                    + "2. Tap Copy relay setup, open the server's console (in the provider's website), paste and press "
                    + "Enter. Sign in to Tailscale when it shows a link, with the same account as this phone.\n"
                    + "3. Type the address it prints at the end below, tap Use it, and restart your world.\n"
                    + "Your own PC connects through the relay too.";
        }
        if ("fixed".equals(mode)) {
            return "Players connect to the address you type here.";
        }
        return "For players on the same Wi-Fi as this phone (and your own PC).";
    }

    void pickAddressMode(String mode) {
        if (addrModeNow.isEmpty()) {
            return; // the spinner's own first call, before the saved setting is known
        }
        fixedRow.setVisibility("fixed".equals(mode) ? View.VISIBLE : View.GONE);
        showRelayBox(mode);
        addrHelp.setText(addressHelp(mode));
        boolean typed = "fixed".equals(mode) || "relay".equals(mode);
        choosingFixed = typed && !mode.equals(addrModeNow);
        if (mode.equals(addrModeNow) || typed) {
            return; // fixed and relay wait for the address to be typed
        }
        setIp(mode);
    }

    void saveServerName() {
        final String name = nameEdit.getText().toString().trim();
        if (name.isEmpty()) {
            toast("Type a name.");
            return;
        }
        hideKeyboard();
        nameEdit.clearFocus();
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                if (p != null) {
                    toast(p);
                    return;
                }
                serverName = name;
                filesLoaded = false;
                needRestart();
            }
        }, "set", "main", "SERVER_NAME", name);
    }

    void setAccountCreation(final boolean on) {
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                if (p != null) {
                    toast(p);
                    quietSwitch = true;
                    accountsSwitch.setChecked(!on);
                    quietSwitch = false;
                    return;
                }
                accountCreation = on;
                filesLoaded = false;
                needRestart();
            }
        }, "set", "login", "ACCOUNT_CREATION", on ? "true" : "false");
    }

    LinearLayout charsList;
    // the character saves (Server > Players): the default character, Save now, Restore, and the folder
    TextView charSaveInfo;
    Spinner charPick;
    Spinner saveFilePick;
    final ArrayList<Integer> charIdList = new ArrayList<Integer>();
    final ArrayList<String> saveFileList = new ArrayList<String>();
    int defaultCharId = -1;
    String defaultCharName = "";
    String saveFolder = "Download/XIFO-Characters";
    static final int REQ_DRIVE_TREE = 7;

    /** What to say when the phone's answer is not from the character-saves tools (an older install). */
    String toolsMessage(Result r) {
        String p = problem(r);
        if (p != null && !p.contains("xifo_autosave")) {
            return p;
        }
        return "Character saves need the newer phone tools. Go to Updates and tap Update phone tools, then Reload.";
    }

    /** Refreshes the drop-downs and the save folder line from the server's own records. */
    void loadCharSaves() {
        ctl(new Done() {
            public void run(Result r) {
                JSONObject o = json(r);
                if (o == null) {
                    charSaveInfo.setText(toolsMessage(r));
                    return;
                }
                if (!o.optBoolean("ok", false)) {
                    charSaveInfo.setText(o.optString("error", "Character saves: not available."));
                    return;
                }
                int chosen = o.optInt("default", -1);
                defaultCharId = chosen;
                defaultCharName = "";
                charIdList.clear();
                ArrayList<String> labels = new ArrayList<String>();
                int at = -1;
                JSONArray chars = o.optJSONArray("characters");
                if (chars != null) {
                    for (int i = 0; i < chars.length(); i++) {
                        JSONObject c = chars.optJSONObject(i);
                        if (c == null) {
                            continue;
                        }
                        int id = c.optInt("id");
                        charIdList.add(id);
                        labels.add(c.optString("name") + "  \u00b7  account " + c.optString("account")
                                + (c.optBoolean("online") ? "  \u00b7  online" : ""));
                        if (id == chosen) {
                            at = charIdList.size() - 1;
                            defaultCharName = c.optString("name");
                        }
                    }
                }
                if (labels.isEmpty()) {
                    labels.add("No characters yet");
                }
                charPick.setAdapter(styledAdapter(labels));
                if (at >= 0) {
                    charPick.setSelection(at, false);
                }
                saveFileList.clear();
                ArrayList<String> files = new ArrayList<String>();
                JSONArray saves = o.optJSONArray("saves");
                if (saves != null) {
                    for (int i = 0; i < saves.length(); i++) {
                        JSONObject sv = saves.optJSONObject(i);
                        if (sv != null && !sv.optString("file").isEmpty()) {
                            saveFileList.add(sv.optString("file"));
                            files.add(sv.optString("file"));
                        }
                    }
                }
                if (files.isEmpty()) {
                    files.add("No saves in the folder yet");
                }
                saveFilePick.setAdapter(styledAdapter(files));
                ctl(new Done() {
                    public void run(Result f) {
                        JSONObject fo = json(f);
                        if (fo != null && !fo.optString("folder").isEmpty()) {
                            saveFolder = fo.optString("folder");
                        }
                        showSaveInfo();
                    }
                }, "folder", "get");
            }
        }, "char", "json");
    }

    void showSaveInfo() {
        charSaveInfo.setText("Default character: " + (defaultCharId >= 0 && !defaultCharName.isEmpty()
                ? defaultCharName : "none yet (pick one in the list)") + ".\nSaves go to the phone folder "
                + saveFolder + (driveTreeUri().isEmpty() ? "" : "\nand to the Google Drive folder " + driveTreeName()) + ".");
    }

    void showOops(String title, String message) {
        styled(dialog().setTitle(title).setMessage(message).setPositiveButton("OK", null).show());
    }

    /** The drop-down's pick becomes the default character. */
    void selectDefaultCharacter(int id) {
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                if (p != null || r.exit > 0) {
                    showOops("Default not changed", p != null ? p : r.out.trim());
                }
                loadCharSaves();
            }
        }, "char", "select", String.valueOf(id));
    }

    /** Save now: the character shown in the drop-down is made the default, then saved. */
    void saveCharacterNow() {
        if (charIdList.isEmpty()) {
            toast("No characters on this server yet.");
            return;
        }
        int pos = Math.max(0, charPick.getSelectedItemPosition());
        final int id = charIdList.get(pos);
        toast("Saving the character…");
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                if (p != null || r.exit > 0) {
                    showOops("Not saved", p != null ? p : r.out.trim());
                    return;
                }
                ctl(new Done() {
                    public void run(Result s) {
                        String q = problem(s);
                        if (q != null || s.exit > 0) {
                            showOops("Not saved", q != null ? q : s.out.trim());
                            return;
                        }
                        final String msg = s.out.trim();
                        // "Saved <name> to <path>": the file name is the last part of the path
                        int at = msg.lastIndexOf(" to ");
                        String path = at >= 0 ? msg.substring(at + 4).trim() : "";
                        final String file = path.substring(path.lastIndexOf('/') + 1);
                        if (driveTreeUri().isEmpty() || file.isEmpty()) {
                            toast(msg.isEmpty() ? "Saved." : msg);
                            loadCharSaves();
                            return;
                        }
                        ctl(new Done() {
                            public void run(Result rd) {
                                String w = problem(rd);
                                if (w != null || rd.exit > 0) {
                                    showOops("Saved to the phone only", w != null ? w : rd.out.trim());
                                    loadCharSaves();
                                    return;
                                }
                                copyToDrive(file, rd.out.trim(), new Runnable() {
                                    public void run() {
                                        toast("Saved to the phone and to Google Drive.");
                                        loadCharSaves();
                                    }
                                });
                            }
                        }, "char", "read", file);
                    }
                }, "char", "save");
            }
        }, "char", "select", String.valueOf(id));
    }

    /** Restore: puts the picked save back over the same character (the server must be stopped). */
    void askRestore() {
        Object picked = saveFilePick.getSelectedItem();
        final String file = picked == null ? "" : picked.toString();
        if (saveFileList.isEmpty() || !saveFileList.contains(file)) {
            toast("No saves in the folder yet. Save a character first.");
            return;
        }
        styled(dialog().setTitle("Restore " + file + "?")
                .setMessage("This puts the saved character back over the same character on this server. "
                        + "The server must be stopped. The character's current data is replaced.")
                .setPositiveButton("Restore", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        toast("Restoring…");
                        ctl(new Done() {
                            public void run(Result r) {
                                String p = problem(r);
                                if (p != null || r.exit > 0) {
                                    showOops("Not restored", p != null ? p : r.out.trim());
                                    return;
                                }
                                String msg = r.out.trim();
                                toast(msg.isEmpty() ? "Restored." : msg);
                                loadCharSaves();
                                loadCharacters();
                            }
                        }, "char", "load", file);
                    }
                })
                .setNegativeButton("Cancel", null).show());
    }

    /** Where saves go: a folder on the phone, and/or a Google Drive folder picked with Android's folder picker. */
    void askSaveFolder() {
        final boolean driveOn = !driveTreeUri().isEmpty();
        final String[] choices = {
            "Phone folder: " + saveFolder,
            "Google Drive folder: " + (driveOn ? driveTreeName() : "off"),
            "Choose a phone folder",
            "Choose a Google Drive folder",
            "Turn off Google Drive"
        };
        styled(dialog().setTitle("Where saves go")
                .setItems(choices, new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        if (which == 2) {
                            browseSaveFolder("");
                        } else if (which == 3) {
                            chooseDriveFolder();
                        } else if (which == 4) {
                            turnOffDrive();
                        }
                    }
                })
                .setNegativeButton("Cancel", null).show());
    }

    String driveTreeUri() {
        return getSharedPreferences("xifo", MODE_PRIVATE).getString("driveTree", "");
    }

    String driveTreeName() {
        return getSharedPreferences("xifo", MODE_PRIVATE).getString("driveTreeName", "chosen folder");
    }

    /** Opens Android's folder picker. Pick the Google Drive folder there (the Google Drive app must be installed). */
    void chooseDriveFolder() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE);
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION
                | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        try {
            startActivityForResult(i, REQ_DRIVE_TREE);
        } catch (Exception e) {
            showOops("Google Drive", "This phone has no folder picker. Install the Google Drive app, then try again.");
        }
    }

    /** Keeps the picked folder (read and write) and remembers its name for the save line. */
    void setDriveTree(Uri tree) {
        try {
            getContentResolver().takePersistableUriPermission(tree,
                    Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
        } catch (Exception e) {
            showOops("Google Drive", "That folder can't be kept open. Pick it again.");
            return;
        }
        String name = "chosen folder";
        try {
            Uri doc = DocumentsContract.buildDocumentUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree));
            Cursor c = getContentResolver().query(doc,
                    new String[] {DocumentsContract.Document.COLUMN_DISPLAY_NAME}, null, null, null);
            if (c != null) {
                try {
                    if (c.moveToFirst() && c.getString(0) != null) {
                        name = c.getString(0);
                    }
                } finally {
                    c.close();
                }
            }
        } catch (Exception e) {
            // the name is only for the screen; the folder itself is kept either way
        }
        getSharedPreferences("xifo", MODE_PRIVATE).edit()
                .putString("driveTree", tree.toString()).putString("driveTreeName", name).apply();
        toast("Saves will also go to the Google Drive folder " + name + ".");
        loadCharSaves();
    }

    void turnOffDrive() {
        String s = driveTreeUri();
        if (!s.isEmpty()) {
            try {
                getContentResolver().releasePersistableUriPermission(Uri.parse(s),
                        Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION);
            } catch (Exception e) {
                // already released
            }
        }
        getSharedPreferences("xifo", MODE_PRIVATE).edit().remove("driveTree").remove("driveTreeName").apply();
        toast("Google Drive is off. Saves stay on this phone.");
        loadCharSaves();
    }

    /** One save file inside the Drive folder. */
    static final class DriveFile {
        String name;
        Uri uri;
    }

    /** The .xichar saves (and older .xifo ones) in the Drive folder. Call this off the UI thread. */
    ArrayList<DriveFile> driveList(Uri tree) throws Exception {
        Uri kids = DocumentsContract.buildChildDocumentsUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree));
        Cursor c = getContentResolver().query(kids, new String[] {
                DocumentsContract.Document.COLUMN_DOCUMENT_ID, DocumentsContract.Document.COLUMN_DISPLAY_NAME},
                null, null, null);
        ArrayList<DriveFile> out = new ArrayList<DriveFile>();
        if (c == null) {
            return out;
        }
        try {
            while (c.moveToNext()) {
                String name = c.getString(1);
                if (name != null && (name.endsWith(".xichar") || name.endsWith(".xifo"))) {
                    DriveFile f = new DriveFile();
                    f.name = name;
                    f.uri = DocumentsContract.buildDocumentUriUsingTree(tree, c.getString(0));
                    out.add(f);
                }
            }
        } finally {
            c.close();
        }
        return out;
    }

    /** Writes a save into the Drive folder, replacing any save with the same name. Call this off the UI thread. */
    void driveWrite(Uri tree, String name, byte[] data) throws Exception {
        ContentResolver cr = getContentResolver();
        Uri parent = DocumentsContract.buildDocumentUriUsingTree(tree, DocumentsContract.getTreeDocumentId(tree));
        for (DriveFile f : driveList(tree)) {
            if (f.name.equals(name)) {
                DocumentsContract.deleteDocument(cr, f.uri);
            }
        }
        Uri made = DocumentsContract.createDocument(cr, parent, "application/octet-stream", name);
        if (made == null) {
            throw new IOException("Google Drive would not create " + name + ".");
        }
        OutputStream out = cr.openOutputStream(made);
        if (out == null) {
            throw new IOException("Google Drive would not open " + name + " for writing.");
        }
        try {
            out.write(data);
        } finally {
            out.close();
        }
    }

    /** Reads a save from the Drive folder. Call this off the UI thread. */
    byte[] driveRead(DriveFile f) throws Exception {
        InputStream in = getContentResolver().openInputStream(f.uri);
        if (in == null) {
            throw new IOException("Google Drive would not open " + f.name + ".");
        }
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        try {
            byte[] buf = new byte[8192];
            int n;
            while ((n = in.read(buf)) != -1) {
                bo.write(buf, 0, n);
            }
        } finally {
            in.close();
        }
        return bo.toByteArray();
    }

    static String errorText(Exception e) {
        return e.getMessage() != null ? e.getMessage() : e.toString();
    }

    /** Copies one save (its base64 from "char read") into the Drive folder, then runs onDone on the UI thread. */
    void copyToDrive(final String name, final String base64, final Runnable onDone) {
        final Uri tree = Uri.parse(driveTreeUri());
        new Thread(new Runnable() {
            public void run() {
                String err = null;
                try {
                    driveWrite(tree, name, android.util.Base64.decode(base64, android.util.Base64.DEFAULT));
                } catch (Exception e) {
                    err = errorText(e);
                }
                final String error = err;
                ui.post(new Runnable() {
                    public void run() {
                        if (error != null) {
                            showOops("Google Drive", "Not copied to Google Drive: " + error);
                        } else if (onDone != null) {
                            onDone.run();
                        }
                    }
                });
            }
        }).start();
    }

    /** Copies every save in the phone folder to Google Drive, one after another. */
    void copyAllToDrive(final int i) {
        if (driveTreeUri().isEmpty()) {
            toast("Pick a Google Drive folder first (Save folder).");
            return;
        }
        if (i >= saveFileList.size()) {
            toast("All saves copied to Google Drive.");
            return;
        }
        final String file = saveFileList.get(i);
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                if (p != null || r.exit > 0) {
                    showOops("Not copied", file + ": " + (p != null ? p : r.out.trim()));
                    return;
                }
                copyToDrive(file, r.out.trim(), new Runnable() {
                    public void run() {
                        copyAllToDrive(i + 1);
                    }
                });
            }
        }, "char", "read", file);
    }

    /** Restore from Drive: lists the saves in the Drive folder, then asks which one. */
    void askRestoreFromDrive() {
        final String tree = driveTreeUri();
        if (tree.isEmpty()) {
            toast("Pick a Google Drive folder first (Save folder).");
            return;
        }
        toast("Looking in Google Drive…");
        final Uri t = Uri.parse(tree);
        new Thread(new Runnable() {
            public void run() {
                String err = null;
                final ArrayList<DriveFile> found = new ArrayList<DriveFile>();
                try {
                    found.addAll(driveList(t));
                } catch (Exception e) {
                    err = errorText(e);
                }
                final String error = err;
                ui.post(new Runnable() {
                    public void run() {
                        if (error != null) {
                            showOops("Google Drive", "Could not read the Google Drive folder: " + error);
                            return;
                        }
                        if (found.isEmpty()) {
                            toast("No saves in the Google Drive folder yet.");
                            return;
                        }
                        final String[] names = new String[found.size()];
                        for (int i = 0; i < names.length; i++) {
                            names[i] = found.get(i).name;
                        }
                        styled(dialog().setTitle("Restore from Google Drive")
                                .setItems(names, new DialogInterface.OnClickListener() {
                                    public void onClick(DialogInterface d, int which) {
                                        confirmRestoreFromDrive(found.get(which));
                                    }
                                })
                                .setNegativeButton("Cancel", null).show());
                    }
                });
            }
        }).start();
    }

    void confirmRestoreFromDrive(final DriveFile f) {
        styled(dialog().setTitle("Restore " + f.name + "?")
                .setMessage("This copies the save from Google Drive to this phone, then puts it back over the same "
                        + "character on this server. The server must be stopped. The character's current data is replaced.")
                .setPositiveButton("Restore", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        toast("Restoring from Google Drive…");
                        final Uri t = Uri.parse(driveTreeUri());
                        new Thread(new Runnable() {
                            public void run() {
                                String err = null;
                                String b64 = null;
                                try {
                                    b64 = android.util.Base64.encodeToString(driveRead(f), android.util.Base64.NO_WRAP);
                                } catch (Exception e) {
                                    err = errorText(e);
                                }
                                final String error = err;
                                final String data = b64;
                                ui.post(new Runnable() {
                                    public void run() {
                                        if (error != null) {
                                            showOops("Not restored", "Could not read " + f.name + " from Google Drive: " + error);
                                            return;
                                        }
                                        writeAndLoadSave(f.name, data);
                                    }
                                });
                            }
                        }).start();
                    }
                })
                .setNegativeButton("Cancel", null).show());
    }

    /** Puts a save (base64) into the phone folder, then loads it onto its character. */
    void writeAndLoadSave(final String name, String base64) {
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                if (p != null || r.exit > 0) {
                    showOops("Not restored", p != null ? p : r.out.trim());
                    return;
                }
                ctl(new Done() {
                    public void run(Result l) {
                        String q = problem(l);
                        if (q != null || l.exit > 0) {
                            showOops("Not restored", q != null ? q : l.out.trim());
                            return;
                        }
                        String msg = l.out.trim();
                        toast(msg.isEmpty() ? "Restored from Google Drive." : msg);
                        loadCharSaves();
                        loadCharacters();
                    }
                }, "char", "load", name);
            }
        }, "char", "write", name, base64);
    }

    /** Lists the folders inside rel (a folder of phone storage; "" is the top) so one can be picked. */
    void browseSaveFolder(final String rel) {
        ctl(new Done() {
            public void run(Result r) {
                JSONObject o = json(r);
                if (o == null || !o.optBoolean("ok", false)) {
                    String p = problem(r);
                    showOops("Can't open that folder", o != null ? o.optString("error", "No answer.")
                            : (p != null ? p : "No answer."));
                    return;
                }
                final ArrayList<String> names = new ArrayList<String>();
                final ArrayList<String> kinds = new ArrayList<String>();
                final ArrayList<String> targets = new ArrayList<String>();
                String here = rel.isEmpty() ? "phone storage" : rel;
                if (!rel.isEmpty()) {
                    names.add("Use this folder: " + here);
                    kinds.add("use");
                    targets.add(rel);
                    names.add("Up one folder");
                    kinds.add("browse");
                    int slash = rel.lastIndexOf('/');
                    targets.add(slash < 0 ? "" : rel.substring(0, slash));
                }
                JSONArray dirs = o.optJSONArray("dirs");
                if (dirs != null) {
                    for (int i = 0; i < dirs.length(); i++) {
                        String name = dirs.optString(i);
                        if (name.isEmpty()) {
                            continue;
                        }
                        names.add("Open: " + name);
                        kinds.add("browse");
                        targets.add(rel.isEmpty() ? name : rel + "/" + name);
                    }
                }
                if (names.isEmpty()) {
                    names.add("(no folders here)");
                    kinds.add("none");
                    targets.add("");
                }
                styled(dialog().setTitle(rel.isEmpty() ? "Phone storage" : here)
                        .setItems(names.toArray(new String[0]), new DialogInterface.OnClickListener() {
                            public void onClick(DialogInterface d, int which) {
                                String kind = kinds.get(which);
                                if ("use".equals(kind)) {
                                    setSaveFolder(targets.get(which));
                                } else if ("browse".equals(kind)) {
                                    browseSaveFolder(targets.get(which));
                                }
                            }
                        })
                        .setNegativeButton("Cancel", null).show());
            }
        }, "folder", "list", rel);
    }

    void setSaveFolder(final String rel) {
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                if (p != null || r.exit > 0) {
                    showOops("Folder not changed", p != null ? p : r.out.trim());
                    return;
                }
                JSONObject o = json(r);
                toast(o != null ? o.optString("message", "Save folder set.") : "Save folder set.");
                loadCharSaves();
            }
        }, "folder", "set", rel);
    }

    void loadCharacters() {
        charsList.removeAllViews();
        charsList.addView(text("Loading…", 13, MUTED, false));
        ctl(new Done() {
            public void run(Result r) {
                charsList.removeAllViews();
                String p = problem(r);
                JSONObject o = json(r);
                JSONArray items = o == null ? null : o.optJSONArray("characters");
                if (p != null || items == null) {
                    charsList.addView(text(p != null ? p : "No answer.", 13, RED, false));
                    return;
                }
                final boolean running = o.optBoolean("running");
                if (items.length() == 0) {
                    charsList.addView(text("No characters yet.", 13, MUTED, false));
                }
                for (int i = 0; i < items.length(); i++) {
                    final JSONObject c = items.optJSONObject(i);
                    final String name = c.optString("name");
                    String job = c.optString("job", "");
                    final boolean jailed = c.optBoolean("jailed");
                    LinearLayout row = owRow(charsList, name, (job.isEmpty() ? "" : job + "  \u00b7  ")
                            + "account " + c.optString("account") + (c.optBoolean("online") ? "  \u00b7  online" : ""));
                    if (jailed || c.optBoolean("banned")) {
                        row.addView(text((jailed ? "In jail" : "") + (jailed && c.optBoolean("banned") ? "  \u00b7  " : "")
                                + (c.optBoolean("banned") ? "Account banned" : ""), 12, RED, true));
                    }
                    LinearLayout buttons = row();
                    owButton(buttons, jailed ? "Free" : "Jail", new View.OnClickListener() {
                        public void onClick(View v) {
                            if (jailed) {
                                freeCharacter(c.optInt("id"), name);
                            } else {
                                askJail(c.optInt("id"), name);
                            }
                        }
                    });
                    owButton(buttons, "Delete", new View.OnClickListener() {
                        public void onClick(View v) {
                            askDeleteCharacter(c.optInt("id"), name, c.optString("job", ""), running);
                        }
                    });
                    row.addView(buttons);
                }
            }
        }, "chars");
    }

    // ---- jail and bans (Server > Players)
    void askJail(final int id, final String name) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(22), dp(8), dp(22), 0);
        box.addView(text("Sends " + name + " to Mordion Gaol, the GM jail. They can't leave until you free them here. "
                + "Online, it happens now; offline, at their next login.", 14, MUTED, false));
        box.addView(space(10));
        final EditText reason = edit("Reason (optional)", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        reason.setSingleLine(true);
        box.addView(reason);
        styled(dialog().setTitle("Jail " + name + "?").setView(box)
                .setPositiveButton("Jail", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        modAction("Jailing " + name + "…", "char-jail", String.valueOf(id), reason.getText().toString().trim());
                    }
                })
                .setNegativeButton("Cancel", null).show());
    }

    void freeCharacter(int id, String name) {
        modAction("Freeing " + name + "…", "char-free", String.valueOf(id));
    }

    void askBan(final String login) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(22), dp(8), dp(22), 0);
        box.addView(text("Nobody can log in with " + login + " until you unban it here. Its characters that are "
                + "online now are logged off. Its characters stay as they are.", 14, MUTED, false));
        box.addView(space(10));
        final EditText reason = edit("Reason (optional)", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        reason.setSingleLine(true);
        box.addView(reason);
        styled(dialog().setTitle("Ban " + login + "?").setView(box)
                .setPositiveButton("Ban", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        modAction("Banning " + login + "…", "account-ban", login, reason.getText().toString().trim());
                    }
                })
                .setNegativeButton("Cancel", null).show());
    }

    /** Jail, free, ban or unban, then the Players lists again. */
    void modAction(String doing, String... args) {
        toast(doing);
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                JSONObject o = json(r);
                if (p != null || o == null) {
                    styled(dialog().setTitle("It didn't work").setMessage(p != null ? p : "No answer.")
                            .setPositiveButton("OK", null).show());
                } else {
                    toast(o.optString("message", "Done."));
                }
                loadCharacters();
                loadAccounts();
            }
        }, args);
    }

    void askDeleteCharacter(final int id, final String name, String job, boolean running) {
        if (running) {
            styled(dialog()
                    .setTitle("Delete a character")
                    .setMessage("Your world is running. Stop the server first (Status), then delete " + name + " here.")
                    .setPositiveButton("OK", null)
                    .show());
            return;
        }
        styled(dialog()
                .setTitle("Delete " + name + "?")
                .setMessage("Delete " + name + (job.isEmpty() ? "" : " (" + job + ")") + " for good?\n\n"
                        + "Its squad mates, their gear and its squad unlocks go with it. A backup of your whole world is "
                        + "saved in Download/XIFO-Backups first, but there is no undo button.")
                .setPositiveButton("Delete", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        charsList.removeAllViews();
                        charsList.addView(text("Saving a backup, then deleting " + name + "…", 13, MUTED, false));
                        ctl(new Done() {
                            public void run(Result r) {
                                String p = problem(r);
                                JSONObject o = json(r);
                                if (p != null) {
                                    styled(dialog().setTitle("Not deleted").setMessage(p).setPositiveButton("OK", null).show());
                                } else if (o != null) {
                                    toast(o.optString("message", name + " was deleted."));
                                }
                                loadCharacters();
                                loadAccounts();
                            }
                        }, "char-delete", String.valueOf(id));
                    }
                })
                .setNegativeButton("Cancel", null)
                .show());
    }

    void askDeleteAccount(final String login, int characters) {
        styled(dialog()
                .setTitle("Delete " + login + "?")
                .setMessage("Delete the account " + login
                        + (characters == 0 ? "" : characters == 1 ? " and its character" : " and its " + characters + " characters")
                        + " for good?\n\n"
                        + (characters == 0 ? "" : "Each character's squad mates and their gear go with it. ")
                        + "The server has to be stopped. A backup of your whole world is saved in Download/XIFO-Backups first, "
                        + "but there is no undo button.")
                .setPositiveButton("Delete", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        toast("Saving a backup, then deleting " + login + "…");
                        ctl(new Done() {
                            public void run(Result r) {
                                String p = problem(r);
                                JSONObject o = json(r);
                                if (p != null) {
                                    styled(dialog().setTitle("Not deleted").setMessage(p).setPositiveButton("OK", null).show());
                                } else if (o != null) {
                                    toast(o.optString("message", login + " was deleted."));
                                }
                                loadAccounts();
                                if (charsList != null) {
                                    loadCharacters();
                                }
                            }
                        }, "account-delete", login);
                    }
                })
                .setNegativeButton("Cancel", null)
                .show());
    }

    void loadAccounts() {
        accountsList.removeAllViews();
        ctl(new Done() {
            public void run(Result r) {
                accountsList.removeAllViews();
                String p = problem(r);
                JSONObject o = json(r);
                JSONArray items = o == null ? null : o.optJSONArray("accounts");
                if (p != null || items == null) {
                    accountsList.addView(text(p != null ? p : "No answer.", 13, RED, false));
                    return;
                }
                if (items.length() == 0) {
                    accountsList.addView(text("No accounts yet.", 13, MUTED, false));
                }
                for (int i = 0; i < items.length(); i++) {
                    final JSONObject a = items.optJSONObject(i);
                    LinearLayout row = new LinearLayout(MainActivity.this);
                    row.setOrientation(LinearLayout.VERTICAL);
                    row.setPadding(dp(14), dp(10), dp(14), dp(10));
                    row.setBackground(round(CARD2, 12));
                    row.addView(text(a.optString("login"), 15, TEXT, true));
                    int n = a.optInt("characters");
                    row.addView(text(n == 1 ? "1 character" : n + " characters", 12, MUTED, false));
                    final boolean banned = a.optBoolean("banned");
                    if (banned) {
                        row.addView(text("Banned: can't log in", 12, RED, true));
                    }
                    row.setOnClickListener(new View.OnClickListener() {
                        public void onClick(View v) {
                            accountDialog(a.optString("login"));
                        }
                    });
                    LinearLayout buttons = row();
                    owButton(buttons, "New password", new View.OnClickListener() {
                        public void onClick(View v) {
                            accountDialog(a.optString("login"));
                        }
                    });
                    owButton(buttons, banned ? "Unban" : "Ban", new View.OnClickListener() {
                        public void onClick(View v) {
                            if (banned) {
                                modAction("Unbanning " + a.optString("login") + "…", "account-unban", a.optString("login"));
                            } else {
                                askBan(a.optString("login"));
                            }
                        }
                    });
                    owButton(buttons, "Delete", new View.OnClickListener() {
                        public void onClick(View v) {
                            askDeleteAccount(a.optString("login"), a.optInt("characters"));
                        }
                    });
                    row.addView(buttons);
                    LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                            ViewGroup.LayoutParams.WRAP_CONTENT);
                    lp.topMargin = dp(8);
                    accountsList.addView(row, lp);
                }
            }
        }, "accounts");
    }

    static String newPassword() {
        String letters = "abcdefghjkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789";
        java.security.SecureRandom rnd = new java.security.SecureRandom();
        StringBuilder sb = new StringBuilder();
        for (int i = 0; i < 10; i++) {
            sb.append(letters.charAt(rnd.nextInt(letters.length())));
        }
        return sb.toString();
    }

    /** login null: make a new account; otherwise give that account a new password. */
    void accountDialog(final String login) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(22), dp(8), dp(22), 0);
        final EditText name = edit("Account name (3-16 letters and numbers)", InputType.TYPE_CLASS_TEXT);
        name.setSingleLine(true);
        name.setFilters(new InputFilter[] { new InputFilter.LengthFilter(16) });
        if (login == null) {
            box.addView(text("Account name", 13, MUTED, true));
            box.addView(name);
            box.addView(space(10));
        } else {
            box.addView(text("A new password for " + login + ". Their old password stops working.", 14, MUTED, false));
            box.addView(space(10));
        }
        box.addView(text("Password", 13, MUTED, true));
        final EditText pass = edit("", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD);
        pass.setSingleLine(true);
        pass.setText(newPassword());
        box.addView(pass);
        box.addView(text("At least 6 characters, no spaces, # ; or quotes.", 12, MUTED, false));
        styled(dialog()
                .setTitle(login == null ? "Add a player" : login)
                .setView(box)
                .setNegativeButton("Cancel", null)
                .setPositiveButton(login == null ? "Make account" : "Set password", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        final String user = login == null ? name.getText().toString().trim() : login;
                        final String pw = pass.getText().toString();
                        hideKeyboard();
                        ctl(new Done() {
                            public void run(Result r) {
                                String p = problem(r);
                                if (p != null) {
                                    toast(p);
                                    return;
                                }
                                loadAccounts();
                                showJoinMessage(user, pw);
                            }
                        }, login == null ? "account-add" : "account-password", user, pw);
                    }
                })
                .show());
    }

    String joinMessage(String login, String password) {
        String name = serverName.isEmpty() ? "my server" : serverName;
        StringBuilder sb = new StringBuilder();
        sb.append("Join my XI: Forever Offline world \"").append(name).append("\"!\n");
        sb.append("Your account: ").append(login).append("  Password: ").append(password).append("\n\n");
        int step = 1;
        if ("tailscale".equals(addrModeNow)) {
            sb.append(step++).append(". Install Tailscale on your PC (tailscale.com/download), sign in, and accept the "
                    + "invite I send you.\n");
        }
        sb.append(step++).append(". In your XI: Forever Offline install, open Ashita's config\\boot folder.\n");
        sb.append(step++).append(". Copy xiforever.ini and name the copy ").append(FRIEND_BOOT).append(".\n");
        sb.append(step++).append(". Open the copy in Notepad and replace the line that starts with command = with:\n");
        sb.append("command = --server ").append(address).append(" --user ").append(login).append(" --pass ").append(password);
        if (!fingerprint.isEmpty()) {
            sb.append(" --fingerprint ").append(fingerprint);
        }
        sb.append("\n");
        sb.append(step).append(". Start the game with that file: in the Ashita folder, type cmd in the address bar, "
                + "press Enter, then run:\nAshita-cli.exe ").append(FRIEND_BOOT).append("\n\n");
        sb.append("Don't press PLAY in the launcher for this: PLAY starts your own world. "
                + "Use the same XI: Forever Offline version as me.");
        return sb.toString();
    }

    void showJoinMessage(String login, String password) {
        if ("ipv6".equals(addrModeNow)) {       // the game alone can't reach an IPv6 address: the launcher's visit can
            toast("Over IPv6, players join with the world link (Server > Open world) in the newest launcher, not with "
                    + "an account.");
            return;
        }
        if (address.isEmpty()) {
            toast("No server address yet: pick how players connect first.");
            return;
        }
        final String msg = joinMessage(login, password);
        TextView body = text(msg, 13, TEXT, false);
        body.setTextIsSelectable(true);
        body.setPadding(dp(22), dp(8), dp(22), 0);
        ScrollView sv = new ScrollView(this);
        sv.addView(body);
        AlertDialog.Builder b = dialog()
                .setTitle("Join message for " + login)
                .setView(sv)
                .setNegativeButton("Close", null)
                .setNeutralButton("Copy", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        clip("join message", msg);
                        toast("Copied.");
                    }
                })
                .setPositiveButton("Send…", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        Intent send = new Intent(Intent.ACTION_SEND);
                        send.setType("text/plain");
                        send.putExtra(Intent.EXTRA_TEXT, msg);
                        startActivity(Intent.createChooser(send, "Send the join message"));
                    }
                });
        styled(b.show());
        if (fingerprint.isEmpty()) {
            toast("Start the server once, then make the message again: it adds the server's certificate.");
        }
    }

    void clip(String label, String textToCopy) {
        ClipboardManager cm = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
        cm.setPrimaryClip(ClipData.newPlainText(label, textToCopy));
    }

    void showRelayBox(String mode) {
        boolean on = "relay".equals(mode);
        relayBox.setVisibility(on ? View.VISIBLE : View.GONE);
        if (on) {
            relayPhone.setText(tailscaleNow.isEmpty()
                    ? "Connect the Tailscale app on this phone first: the relay reaches the phone over Tailscale."
                    : "This phone's Tailscale address: " + tailscaleNow + " (the relay setup has it already)");
        }
    }

    /** The relay server's setup, ready to paste into the server's console (or to send to a PC). */
    void relaySetup(final boolean send) {
        ctl(new Done() {
            public void run(Result r) {
                String out = r.out;
                int at = out.indexOf("#!/bin/bash");
                int err = out.indexOf("XIFO_ERROR ");
                if (err >= 0) {
                    toast(out.substring(err + 11).split("\n")[0]);
                    return;
                }
                String p = problem(r);
                if (p != null || at < 0) {
                    toast(p != null ? p : "The relay setup isn't on this phone yet: tap Update phone tools under Server > Updates.");
                    return;
                }
                String script = out.substring(at).trim();
                String cmd = "cat > xifo-relay.sh <<'XIFO_RELAY_EOF'\n" + script + "\nXIFO_RELAY_EOF\nsudo bash xifo-relay.sh\n";
                if (send) {
                    Intent i = new Intent(Intent.ACTION_SEND);
                    i.setType("text/plain");
                    i.putExtra(Intent.EXTRA_SUBJECT, "XIFO relay server setup");
                    i.putExtra(Intent.EXTRA_TEXT, cmd);
                    startActivity(Intent.createChooser(i, "Send the relay setup"));
                } else {
                    clip("relay setup", cmd);
                    toast("Copied. Paste it into the relay server's console and press Enter.");
                }
            }
        }, "relay-script");
    }

    void setIp(String ip) {
        hideKeyboard();
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                if (p != null) {
                    toast(p);
                    refreshStatus();
                    return;
                }
                ipEdit.setText("");
                choosingFixed = false;
                needRestart();
                refreshStatus();
            }
        }, "ip", ip);
    }

    // ================================================================ world page
    View buildOptionsPage(final OptionsPage page, String title, String intro) {
        ScrollView sv = new ScrollView(this);
        LinearLayout col = column();
        sv.addView(col);
        LinearLayout top = card(col, title);
        top.addView(text(intro, 14, MUTED, false));
        top.addView(space(10));
        Button reload = button("Reload", false);
        reload.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                loadOptions(page);
            }
        });
        top.addView(reload);
        page.list = new LinearLayout(this);
        page.list.setOrientation(LinearLayout.VERTICAL);
        col.addView(page.list);
        return sv;
    }

    void loadOptions(final OptionsPage page) {
        page.list.removeAllViews();
        LinearLayout wait = card(page.list);
        wait.addView(text("Loading…", 15, MUTED, false));
        ctl(new Done() {
            public void run(Result r) {
                page.list.removeAllViews();
                String p = problem(r);
                JSONObject o = json(r);
                JSONArray sections = o == null ? null : o.optJSONArray("sections");
                if (p != null || sections == null) {
                    LinearLayout e = card(page.list);
                    e.addView(text(p != null ? p : "No answer.", 14, RED, false));
                    return;
                }
                page.loaded = true;
                if (page.rules) {
                    showRulesHeader(page, o);
                }
                for (int i = 0; i < sections.length(); i++) {
                    addWorldSection(page, sections.optJSONObject(i));
                }
            }
        }, page.listArgs);
    }

    static class WorldItem {
        String key, type, label, desc;
        Object value;
        int min, max;
        double dmin, dmax;
        View input;
        List<String> choices;
    }

    /** A decimal for a field: 1.5, not 1.50000001; whole numbers without ".0". */
    static String num(double v) {
        if (v == Math.rint(v) && Math.abs(v) < 1e12) {
            return String.valueOf((long) v);
        }
        String t = String.format(Locale.US, "%.4f", v);
        t = t.replaceAll("0+$", "");
        return t.endsWith(".") ? t.substring(0, t.length() - 1) : t;
    }

    void addWorldSection(final OptionsPage page, final JSONObject s) {
        if (s == null) {
            return;
        }
        LinearLayout list = page.list;
        LinearLayout c = card(list, s.optString("title"));
        String note = s.optString("note", "");
        if (!note.isEmpty() && !"null".equals(note)) {
            c.addView(space(2));
            c.addView(text(note, 13, MUTED, false));
        }
        c.addView(space(8));
        final List<WorldItem> items = new ArrayList<WorldItem>();
        JSONArray arr = s.optJSONArray("items");
        for (int i = 0; arr != null && i < arr.length(); i++) {
            JSONObject it = arr.optJSONObject(i);
            final WorldItem w = new WorldItem();
            w.key = it.optString("key");
            w.type = it.optString("type");
            w.label = it.optString("label");
            w.value = it.opt("value");
            w.min = it.optInt("min", 0);
            w.max = it.optInt("max", 0);
            w.dmin = it.optDouble("min", 0);
            w.dmax = it.optDouble("max", 0);
            w.desc = it.optString("desc", "");
            if ("null".equals(w.desc)) {
                w.desc = "";
            }
            if ("bool".equals(w.type)) {
                Switch sw = switchView();
                sw.setText(w.label);
                sw.setTextColor(TEXT);
                sw.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
                sw.setChecked(Boolean.TRUE.equals(w.value));
                sw.setPadding(0, dp(8), 0, dp(8));
                w.input = sw;
                c.addView(sw);
            } else if ("int".equals(w.type)) {
                LinearLayout r = row();
                r.setPadding(0, dp(4), 0, dp(4));
                LinearLayout lab = new LinearLayout(this);
                lab.setOrientation(LinearLayout.VERTICAL);
                lab.addView(text(w.label, 15, TEXT, false));
                lab.addView(text(w.min + " to " + w.max, 12, MUTED, false));
                r.addView(lab, weight());
                EditText e = edit("", InputType.TYPE_CLASS_NUMBER);
                e.setText(String.valueOf(w.value));
                e.setGravity(Gravity.END);
                r.addView(e, new LinearLayout.LayoutParams(dp(96), ViewGroup.LayoutParams.WRAP_CONTENT));
                w.input = e;
                c.addView(r);
            } else if ("number".equals(w.type)) {
                LinearLayout r = row();
                r.setPadding(0, dp(4), 0, dp(4));
                LinearLayout lab = new LinearLayout(this);
                lab.setOrientation(LinearLayout.VERTICAL);
                lab.addView(text(w.label, 15, TEXT, false));
                lab.addView(text(num(w.dmin) + " to " + num(w.dmax)
                        + (it.has("default") ? "  ·  default " + num(it.optDouble("default", 0)) : ""), 12, MUTED, false));
                r.addView(lab, weight());
                EditText e = edit("", InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL);
                double dv = it.optDouble("value", 0);
                w.value = num(dv);
                e.setText(num(dv));
                e.setGravity(Gravity.END);
                r.addView(e, new LinearLayout.LayoutParams(dp(96), ViewGroup.LayoutParams.WRAP_CONTENT));
                w.input = e;
                c.addView(r);
            } else if ("choice".equals(w.type)) {
                LinearLayout r = row();
                r.setPadding(0, dp(4), 0, dp(4));
                r.addView(text(w.label, 15, TEXT, false), weight());
                w.choices = new ArrayList<String>();
                List<String> shownChoices = new ArrayList<String>();
                JSONArray ch = it.optJSONArray("choices");
                JSONArray lb = it.optJSONArray("labels");
                int sel = 0;
                for (int k = 0; ch != null && k < ch.length(); k++) {
                    w.choices.add(ch.optString(k));
                    shownChoices.add(lb != null && k < lb.length() ? lb.optString(k) : ch.optString(k));
                    if (ch.optString(k).equals(String.valueOf(w.value))) {
                        sel = k;
                    }
                }
                Spinner sp = spinner();
                ArrayAdapter<String> ad = styledAdapter(shownChoices);
                sp.setAdapter(ad);
                sp.setSelection(sel);
                r.addView(sp);
                w.input = sp;
                c.addView(r);
            }
            if (!w.desc.isEmpty()) {
                TextView d = text(w.desc, 12, MUTED, false);
                d.setPadding(0, 0, 0, dp(8));
                c.addView(d);
            }
            if (it.has("override") && !it.isNull("override")) {
                TextView d = text("The Config tab sets this to " + it.optString("override")
                        + ", and that wins. Saving it here takes it out of the Config tab.", 12, AMBER, false);
                d.setPadding(0, 0, 0, dp(8));
                c.addView(d);
            }
            items.add(w);
        }
        c.addView(space(10));
        Button save = button("Save " + s.optString("title").replace(" (advanced)", "").replace(" (era)", "")
                .toLowerCase(Locale.US), true);
        final String id = s.optString("id");
        save.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                saveWorld(page, id, items);
            }
        });
        c.addView(save);
    }

    void saveWorld(final OptionsPage page, String id, final List<WorldItem> items) {
        hideKeyboard();
        final List<String> args = new ArrayList<String>();
        args.add(page.setCmd);
        args.add(id);
        for (WorldItem w : items) {
            String v;
            if ("bool".equals(w.type)) {
                v = ((Switch) w.input).isChecked() ? "true" : "false";
            } else if ("int".equals(w.type)) {
                String t = ((EditText) w.input).getText().toString().trim();
                int n;
                try {
                    n = Integer.parseInt(t);
                } catch (NumberFormatException e) {
                    toast(w.label + ": type a number");
                    return;
                }
                if (n < w.min || n > w.max) {
                    toast(w.label + ": " + w.min + " to " + w.max);
                    return;
                }
                v = String.valueOf(n);
            } else if ("number".equals(w.type)) {
                String t = ((EditText) w.input).getText().toString().trim().replace(',', '.');
                double n;
                try {
                    n = Double.parseDouble(t);
                } catch (NumberFormatException e) {
                    toast(w.label + ": type a number");
                    return;
                }
                if (n < w.dmin - 1e-9 || n > w.dmax + 1e-9) {
                    toast(w.label + ": " + num(w.dmin) + " to " + num(w.dmax));
                    return;
                }
                v = num(n);
            } else {
                int pos = ((Spinner) w.input).getSelectedItemPosition();
                v = pos >= 0 && pos < w.choices.size() ? w.choices.get(pos) : String.valueOf(w.value);
            }
            if (!v.equals(String.valueOf(w.value))) {
                args.add(w.key + "=" + v);
            }
        }
        if (args.size() == 2) {
            toast("Nothing changed.");
            return;
        }
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                if (p != null) {
                    toast(p);
                    return;
                }
                if (page.rules) {
                    // the rules can move each other (a preset match, the Config tab's values): show them fresh
                    filesLoaded = false;
                    showRuleMessages(r);
                    needRestart();
                    loadOptions(page);
                    return;
                }
                for (WorldItem w : items) {
                    if ("bool".equals(w.type)) {
                        w.value = ((Switch) w.input).isChecked();
                    } else if ("int".equals(w.type)) {
                        w.value = Integer.parseInt(((EditText) w.input).getText().toString().trim());
                    } else if ("number".equals(w.type)) {
                        w.value = num(Double.parseDouble(((EditText) w.input).getText().toString().trim().replace(',', '.')));
                    } else {
                        int pos = ((Spinner) w.input).getSelectedItemPosition();
                        if (pos >= 0 && pos < w.choices.size()) {
                            w.value = w.choices.get(pos);
                        }
                    }
                }
                needRestart();
            }
        }, args.toArray(new String[0]));
    }

    // ================================================================ open world (Server tab)
    // The PC launcher's CO-OP hosting, "Anyone (world link)" and "List my world in everyone's OPEN WORLDS", run on the
    // phone by xifo_coop.py with the launcher's own code. Visitors bring characters from their own worlds.
    LinearLayout owList;
    Switch owHostSwitch;
    TextView owStatus;
    boolean owLoaded, owQuiet;

    // ================================================================ GM commands (Server > GM)
    ScrollView gmScroll;
    Spinner gmPlayerSpinner;
    final List<String> gmPlayers = new ArrayList<String>();
    EditText gmCommand, gmSearch;
    TextView gmResult, gmPlayersNote;
    LinearLayout gmList;
    JSONArray gmCommands;
    boolean gmRunning;

    static final String[][] GM_QUICK = {
            { "Give item", "!additem 4096 12" }, { "Give gil", "!givegil 10000" },
            { "Set level", "!setplayerlevel @ 75" }, { "Change job", "!changejob 1 75" },
            { "Home point", "!homepoint" }, { "All warps", "!addallwarps" },
            { "Go to a zone", "!zone 230" }, { "Where am I", "!where" } };

    void buildGmPart(LinearLayout col) {
        LinearLayout c = card(col, "Run a command");
        c.addView(text("Runs a GM command as a player who is online, as if they typed it in chat (they don't need to "
                + "be a GM). What the command says shows in their chat.", 13, MUTED, false));
        c.addView(space(10));
        c.addView(text("Player", 13, MUTED, true));
        LinearLayout pr = row();
        gmPlayerSpinner = spinner();
        pr.addView(gmPlayerSpinner, weight());
        Button refresh = button("Refresh", false);
        refresh.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                loadGmPlayers();
            }
        });
        pr.addView(refresh);
        c.addView(pr);
        gmPlayersNote = text("", 12, MUTED, false);
        c.addView(gmPlayersNote);
        c.addView(space(10));
        c.addView(text("Command", 13, MUTED, true));
        LinearLayout cr = row();
        gmCommand = edit("!additem 4096 12", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        cr.addView(gmCommand, weight());
        Button run = button("Run", true);
        run.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                runGmCommand();
            }
        });
        cr.addView(run);
        c.addView(cr);
        gmResult = text("", 13, MUTED, false);
        c.addView(gmResult);
        c.addView(space(10));
        c.addView(text("Quick fill (change the numbers, then Run)", 13, MUTED, true));
        LinearLayout line = null;
        for (int i = 0; i < GM_QUICK.length; i++) {
            if (i % 2 == 0) {
                line = row();
                c.addView(line);
            }
            final String template = GM_QUICK[i][1];
            Button b = button(GM_QUICK[i][0], false);
            b.setOnClickListener(new View.OnClickListener() {
                public void onClick(View v) {
                    String who = gmPlayerSpinner.getSelectedItem() == null ? "" : gmPlayerSpinner.getSelectedItem().toString();
                    String filled = template.replace("@", who.isEmpty() ? "Name" : who);
                    gmCommand.setText(filled);
                    gmCommand.setSelection(filled.length());
                }
            });
            line.addView(b, weight());
        }

        LinearLayout l = card(col, "All commands");
        l.addView(text("Tap one to put it in the command box. GM level is what a player needs to type it in chat; "
                + "from here any of them runs.", 13, MUTED, false));
        l.addView(space(8));
        gmSearch = edit("Search (item, level, warp...)", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        gmSearch.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence s, int a, int b, int d) {
            }

            public void onTextChanged(CharSequence s, int a, int b, int d) {
            }

            public void afterTextChanged(Editable e) {
                showGmCommands();
            }
        });
        l.addView(gmSearch);
        l.addView(space(8));
        gmList = column();
        l.addView(gmList);
    }

    void loadGmPlayers() {
        if (!"running".equals(state)) {
            setGmPlayers(new ArrayList<String>(), "The server is stopped. Start it, then log in.");
            return;
        }
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                JSONObject o = json(r);
                JSONArray players = o == null ? null : o.optJSONArray("players");
                if (p != null || players == null) {
                    setGmPlayers(new ArrayList<String>(), p != null ? p : "No answer.");
                    return;
                }
                List<String> names = new ArrayList<String>();
                for (int i = 0; i < players.length(); i++) {
                    JSONObject pl = players.optJSONObject(i);
                    if (pl != null && !pl.optString("name").isEmpty()) {
                        names.add(pl.optString("name"));
                    }
                }
                setGmPlayers(names, names.isEmpty() ? "Nobody is logged in. Log in, then tap Refresh." : "");
            }
        }, "online");
    }

    void setGmPlayers(List<String> names, String note) {
        String was = gmPlayerSpinner.getSelectedItem() == null ? "" : gmPlayerSpinner.getSelectedItem().toString();
        gmPlayers.clear();
        gmPlayers.addAll(names);
        gmPlayerSpinner.setAdapter(styledAdapter(new ArrayList<String>(gmPlayers)));
        int at = gmPlayers.indexOf(was);
        if (at >= 0) {
            gmPlayerSpinner.setSelection(at);
        }
        gmPlayersNote.setText(note);
        gmPlayersNote.setVisibility(note.isEmpty() ? View.GONE : View.VISIBLE);
    }

    void runGmCommand() {
        final String command = gmCommand.getText().toString().trim();
        Object picked = gmPlayerSpinner.getSelectedItem();
        if (picked == null) {
            toast("Pick a player who is online (log in, then tap Refresh).");
            return;
        }
        if (command.replace("!", "").trim().isEmpty()) {
            toast("Type a command, like !additem 4096 12");
            return;
        }
        if (gmRunning) {
            return;
        }
        hideKeyboard();
        gmRunning = true;
        gmResult.setTextColor(MUTED);
        gmResult.setText("Running " + command + " ... (the server looks every few seconds)");
        ctl(new Done() {
            public void run(Result r) {
                gmRunning = false;
                String p = problem(r);
                JSONObject o = json(r);
                if (p != null || o == null) {
                    gmResult.setTextColor(RED);
                    gmResult.setText(p != null ? p : "No answer.");
                    return;
                }
                gmResult.setTextColor(GREEN);
                gmResult.setText(o.optString("message"));
            }
        }, "gm-run", picked.toString(), command);
    }

    void loadGmCommands() {
        gmList.removeAllViews();
        gmList.addView(text("Loading the commands...", 13, MUTED, false));
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                JSONObject o = json(r);
                JSONArray rows = o == null ? null : o.optJSONArray("commands");
                if (p != null || rows == null) {
                    gmList.removeAllViews();
                    gmList.addView(text(p != null ? p : "No answer.", 13, RED, false));
                    return;
                }
                gmCommands = rows;
                showGmCommands();
            }
        }, "gm-list");
    }

    void showGmCommands() {
        if (gmCommands == null) {
            return;
        }
        gmList.removeAllViews();
        String q = gmSearch.getText().toString().trim().toLowerCase(Locale.US).replace("!", "");
        int shown = 0, matched = 0;
        for (int i = 0; i < gmCommands.length(); i++) {
            JSONObject cmd = gmCommands.optJSONObject(i);
            if (cmd == null) {
                continue;
            }
            final String name = cmd.optString("name");
            String usage = cmd.optString("usage"), desc = cmd.optString("desc");
            if (!q.isEmpty() && !(name + " " + usage + " " + desc).toLowerCase(Locale.US).contains(q)) {
                continue;
            }
            matched++;
            if (shown >= 60) {
                continue;
            }
            shown++;
            LinearLayout row = owRow(gmList, usage, desc + (desc.isEmpty() ? "" : "  \u00b7  ") + "GM level "
                    + cmd.optInt("level"));
            row.setOnClickListener(new View.OnClickListener() {
                public void onClick(View v) {
                    String filled = "!" + name + " ";
                    gmCommand.setText(filled);
                    gmCommand.setSelection(filled.length());
                    gmScroll.smoothScrollTo(0, 0);
                    gmCommand.requestFocus();
                }
            });
        }
        if (matched == 0) {
            gmList.addView(text("No command matches.", 13, MUTED, false));
        } else if (matched > shown) {
            gmList.addView(text((matched - shown) + " more: search to narrow it down.", 12, MUTED, false));
        }
    }
    JSONObject owState;

    void buildOpenWorldPart(LinearLayout col) {
        LinearLayout c = card(col, "Open world");
        c.addView(text("Like the launcher's CO-OP page, open to anyone: players with your world's link visit with a "
                + "character from their own world. Their launcher brings it here and takes it home again.", 14, MUTED, false));
        c.addView(space(10));
        owHostSwitch = switchView();
        owHostSwitch.setText("Open my world to anyone");
        owHostSwitch.setTextColor(TEXT);
        owHostSwitch.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        owHostSwitch.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            public void onCheckedChanged(CompoundButton b, boolean on) {
                if (!owQuiet) {
                    confirmHosting(on);
                }
            }
        });
        c.addView(owHostSwitch);
        owStatus = text("", 13, MUTED, false);
        c.addView(owStatus);
        c.addView(space(8));
        Button reload = button("Reload", false);
        reload.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                loadOpenWorld();
            }
        });
        c.addView(reload);
        owList = new LinearLayout(this);
        owList.setOrientation(LinearLayout.VERTICAL);
        col.addView(owList);
    }

    void coop(final String done, final boolean reload, String... args) {
        String[] all = new String[args.length + 1];
        all[0] = "coop";
        System.arraycopy(args, 0, all, 1, args.length);
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                JSONObject o = json(r);
                if (p != null) {
                    toast(p);
                } else if (o != null) {
                    String msg = o.optString("message", "");
                    JSONArray m = o.optJSONArray("messages");
                    if (m != null && m.length() > 0) {
                        msg = m.optString(0);
                        if (msg.startsWith("Restart")) {
                            needRestart();
                        }
                    }
                    if (!msg.isEmpty()) {
                        toast(msg);
                    } else if (done != null) {
                        toast(done);
                    }
                }
                if (reload) {
                    loadOpenWorld();
                }
            }
        }, all);
    }

    void confirmHosting(final boolean on) {
        int most = owState == null ? 3 : owState.optInt("max_guests", 3);
        int days = owState == null ? 90 : owState.optInt("keep_days", 90);
        String msg = on
                ? "Anyone who has your world's link can bring a character in, up to " + most + " visitor(s) at a time. "
                + "They do not need an invite code.\n\n"
                + "\u2022 The link shows the address the server starts on.\n"
                + "\u2022 A password can be set below.\n"
                + "\u2022 You can kick, ban, or send a visitor home.\n"
                + "\u2022 A visitor's place here (name, linkshells, auction listings, delivery box) is kept for " + days
                + " days after each visit.\n\nThe first time, the app saves a backup of your world first.\n\nOpen your world?"
                : "Visitors who are out of the game are packed for their trip home, and those playing are told to log out. "
                + "Their launchers pick their characters up, then your world is private again.\n\nStop hosting?";
        styled(dialog()
                .setTitle(on ? "Open to everyone" : "Stop hosting")
                .setMessage(msg)
                .setPositiveButton(on ? "Open my world" : "Stop hosting", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        coop(on ? "Your world is open." : "Hosting is off.", true, "set", on ? "hosting=1" : "hosting=0");
                    }
                })
                .setNegativeButton("Cancel", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        setHostSwitch(!on);
                    }
                })
                .setOnCancelListener(new DialogInterface.OnCancelListener() {
                    public void onCancel(DialogInterface d) {
                        setHostSwitch(!on);
                    }
                })
                .show());
    }

    void setHostSwitch(boolean on) {
        owQuiet = true;
        owHostSwitch.setChecked(on);
        owQuiet = false;
    }

    void loadOpenWorld() {
        owList.removeAllViews();
        owStatus.setText("Loading…");
        owStatus.setTextColor(MUTED);
        ctl(new Done() {
            public void run(Result r) {
                owList.removeAllViews();
                String p = problem(r);
                JSONObject o = json(r);
                if (p != null || o == null) {
                    owStatus.setText(p != null ? p : "No answer.");
                    owStatus.setTextColor(RED);
                    return;
                }
                owLoaded = true;
                owState = o;
                showOpenWorld(o);
            }
        }, "coop", "status");
    }

    /** A line of text with buttons under it, in a little panel (visitors, kept places, bans). */
    LinearLayout owRow(LinearLayout parent, String title, String detail) {
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.VERTICAL);
        row.setPadding(dp(12), dp(8), dp(12), dp(8));
        row.setBackground(round(CARD2, 12));
        row.addView(text(title, 15, TEXT, true));
        if (detail != null && !detail.isEmpty()) {
            row.addView(text(detail, 12, MUTED, false));
        }
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.bottomMargin = dp(6);
        parent.addView(row, lp);
        return row;
    }

    Button owButton(LinearLayout buttons, String label, View.OnClickListener click) {
        Button b = button(label, false);
        b.setOnClickListener(click);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.rightMargin = dp(6);
        buttons.addView(b, lp);
        return b;
    }

    void showOpenWorld(final JSONObject o) {
        final boolean hosting = o.optBoolean("hosting");
        setHostSwitch(hosting);
        String address = o.optString("address", "");
        StringBuilder st = new StringBuilder();
        int color = MUTED;
        if (!o.optBoolean("database")) {
            st.append("Start the server to see your visitors (the world's database runs with it).");
        } else if (hosting && o.optBoolean("service")) {
            st.append("Open: listening for visitors on port ").append(o.optInt("port")).append(".");
            color = GREEN;
        } else if (hosting) {
            st.append(o.optBoolean("server") ? "Open, but the visitors' door isn't listening yet: restart the server."
                    : "Open from the next start of the server.");
            color = AMBER;
        } else if (o.optBoolean("service")) {
            st.append("Closing: waiting for visitors' launchers to pick their characters up.");
            color = AMBER;
        } else {
            st.append("Private: only players with an account here can play.");
        }
        String note = o.optString("service_note", "");
        if (!note.isEmpty()) {
            st.append("\n").append(note);
            color = AMBER;
        }
        owStatus.setText(st.toString());
        owStatus.setTextColor(color);

        // the world's link
        LinearLayout c = card(owList, "Your world's link");
        final String link = o.optString("link", "");
        if (!link.isEmpty()) {
            c.addView(text("Give this to players: in their launcher, CO-OP, they paste it to visit "
                    + o.optString("world", "your world") + ".", 13, MUTED, false));
            c.addView(space(6));
            TextView lt = text(link, 12, TEXT, false);
            lt.setTextIsSelectable(true);
            lt.setTypeface(Typeface.MONOSPACE);
            c.addView(lt);
            c.addView(space(8));
            LinearLayout b = row();
            owButton(b, "Copy link", new View.OnClickListener() {
                public void onClick(View v) {
                    ClipboardManager cm = (ClipboardManager) getSystemService(CLIPBOARD_SERVICE);
                    if (cm != null) {
                        cm.setPrimaryClip(ClipData.newPlainText("XIFO world link", link));
                        toast("Link copied.");
                    }
                }
            });
            owButton(b, "Share", new View.OnClickListener() {
                public void onClick(View v) {
                    Intent send = new Intent(Intent.ACTION_SEND);
                    send.setType("text/plain");
                    send.putExtra(Intent.EXTRA_TEXT, "Visit my XI: Forever Offline world: in the launcher, CO-OP, paste this link\n" + link);
                    startActivity(Intent.createChooser(send, "Share the link"));
                }
            });
            c.addView(b);
        } else {
            c.addView(text(!o.optBoolean("certificate") ? "Start the server once: it makes the certificate a link needs."
                    : address.isEmpty() ? "Start the server once: the link needs the address it starts on."
                    : "The link shows here once your world is open.", 13, MUTED, false));
        }
        if (!address.isEmpty()) {
            c.addView(space(6));
            String kind = o.optString("address_kind");
            c.addView(text("Address in the link: " + address + ("lan".equals(kind) ? " (this Wi-Fi only)"
                    : "tailscale".equals(kind) ? " (Tailscale only)" : o.optBoolean("internet") ? " (on the internet)" : ""),
                    12, MUTED, false));
        }

        // who may visit
        c = card(owList, "Who may visit");
        LinearLayout r = row();
        r.addView(text("Visitors at most (1 to " + o.optInt("max_most", 64) + ")", 15, TEXT, false), weight());
        final EditText most = edit("", InputType.TYPE_CLASS_NUMBER);
        most.setText(String.valueOf(o.optInt("max_guests", 3)));
        most.setGravity(Gravity.END);
        r.addView(most, new LinearLayout.LayoutParams(dp(72), ViewGroup.LayoutParams.WRAP_CONTENT));
        c.addView(r);
        LinearLayout b = row();
        owButton(b, "Save", new View.OnClickListener() {
            public void onClick(View v) {
                hideKeyboard();
                coop("Saved.", true, "set", "max_guests=" + most.getText().toString().trim());
            }
        });
        c.addView(b);
        c.addView(space(8));
        c.addView(text(o.optBoolean("password") ? "Password: set. Visitors type it in their launcher."
                : "Password: none. Anyone with the link may come in.", 14, TEXT, false));
        b = row();
        owButton(b, o.optBoolean("password") ? "Change password" : "Set a password", new View.OnClickListener() {
            public void onClick(View v) {
                askPassword();
            }
        });
        if (o.optBoolean("password")) {
            owButton(b, "Remove", new View.OnClickListener() {
                public void onClick(View v) {
                    coop("The password is removed.", true, "set", "password_clear=1");
                }
            });
        }
        c.addView(b);
        c.addView(space(8));
        c.addView(text("Characters it takes", 14, TEXT, true));
        JSONArray kinds = o.optJSONArray("visitors");
        for (int i = 0; kinds != null && i < kinds.length(); i++) {
            final JSONObject k = kinds.optJSONObject(i);
            Switch sw = switchView();
            sw.setText(k.optString("name"));
            sw.setTextColor(TEXT);
            sw.setChecked(k.optBoolean("on"));
            sw.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
                public void onCheckedChanged(CompoundButton btn, boolean on) {
                    coop(null, true, "set", "visitors_" + k.optInt("mode") + "=" + (on ? "1" : "0"));
                }
            });
            c.addView(sw);
        }

        // everyone's OPEN WORLDS
        c = card(owList, "Everyone's OPEN WORLDS");
        Switch listed = switchView();
        listed.setText("List my world in everyone's OPEN WORLDS");
        listed.setTextColor(TEXT);
        listed.setChecked(o.optBoolean("listed"));
        listed.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            public void onCheckedChanged(CompoundButton btn, boolean on) {
                coop(on ? "Your world will be listed while it is open." : "Your world won't be listed.", true, "set",
                        "listed=" + (on ? "1" : "0"));
            }
        });
        c.addView(listed);
        String listing = o.optString("listing_note", "");
        if (o.optBoolean("listed") && "ipv6".equals(o.optString("address_kind")) && listing.isEmpty()) {
            c.addView(text("Your world is listed at its IPv6 address. The worlds list and visitors' launchers need "
                    + "their IPv6 update to show it; until then, send friends the world link.", 12, MUTED, false));
        } else if (o.optBoolean("listed") && !address.isEmpty() && !o.optBoolean("internet")) {
            StringBuilder how = new StringBuilder("Listing needs an address on the internet, and the server starts on "
                    + address + ". On Starlink and other shared internet, pick A relay server in the app's address choice "
                    + "(Status page). Otherwise pick Internet, and on your router forward these to this phone:");
            JSONArray ports = o.optJSONArray("ports");
            for (int i = 0; ports != null && i < ports.length(); i++) {
                JSONObject pt = ports.optJSONObject(i);
                how.append("\n\u2022 ").append(pt.optString("protocol")).append(" ").append(pt.optInt("port"))
                        .append(" (").append(pt.optString("what")).append(")");
            }
            how.append("\nMobile data almost never lets visitors in.");
            c.addView(text(how.toString(), 12, AMBER, false));
        } else if (!listing.isEmpty()) {
            c.addView(text("Last answer from the worlds list: " + listing, 12, MUTED, false));
        } else {
            c.addView(text("Needs an address on the internet. The list checks your world itself.", 12, MUTED, false));
        }
        c.addView(space(8));
        c.addView(text("About my world (" + o.optInt("about_most", 160) + " letters at most)", 14, TEXT, true));
        final EditText about = edit("A line for your world's card", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        about.setText(o.optString("about", ""));
        about.setFilters(new InputFilter[] { new InputFilter.LengthFilter(o.optInt("about_most", 160)) });
        c.addView(about);
        b = row();
        owButton(b, "Save", new View.OnClickListener() {
            public void onClick(View v) {
                hideKeyboard();
                coop("Saved.", true, "set", "about=" + about.getText().toString());
            }
        });
        c.addView(b);
        c.addView(space(8));
        c.addView(text(o.optBoolean("banner") ? "Banner: set (shown on your world's card)." : "Banner: none.", 14, TEXT, false));
        b = row();
        owButton(b, "Pick from Download", new View.OnClickListener() {
            public void onClick(View v) {
                pickBanner();
            }
        });
        if (o.optBoolean("banner")) {
            owButton(b, "Remove", new View.OnClickListener() {
                public void onClick(View v) {
                    coop(null, true, "banner-remove");
                }
            });
        }
        c.addView(b);

        // visitors
        c = card(owList, "Visitors");
        JSONArray guests = o.optJSONArray("guests");
        if (guests == null || guests.length() == 0) {
            c.addView(text("Nobody is visiting.", 13, MUTED, false));
        }
        for (int i = 0; guests != null && i < guests.length(); i++) {
            final JSONObject g = guests.optJSONObject(i);
            final String id = g.optString("id"), name = g.optString("name");
            boolean leaving = "left".equals(g.optString("state"));
            LinearLayout row = owRow(c, name, leaving ? "leaving: their launcher hasn't picked the character up yet"
                    : (g.optBoolean("online") ? "playing" : "resting") + ", arrived " + g.optString("arrived"));
            if (leaving) {
                continue;
            }
            LinearLayout buttons = row();
            owButton(buttons, "Kick", new View.OnClickListener() {
                public void onClick(View v) {
                    ask("Kick", "Log " + name + " out of your world?\n\nThey can come straight back. To keep them out, use Ban.",
                            "Kick", new Runnable() {
                                public void run() {
                                    coop(null, true, "kick", id);
                                }
                            });
                }
            });
            owButton(buttons, "Send home", new View.OnClickListener() {
                public void onClick(View v) {
                    ask("Send home", "End " + name + "'s visit? Their character is packed for the trip home (they must be out "
                            + "of the game), and their launcher picks it up.", "Send home", new Runnable() {
                                public void run() {
                                    coop(null, true, "send-home", id);
                                }
                            });
                }
            });
            owButton(buttons, "Ban", new View.OnClickListener() {
                public void onClick(View v) {
                    askBan(id, name);
                }
            });
            row.addView(buttons);
        }

        // kept places and bans
        c = card(owList, "Kept places");
        c.addView(text("A visitor's place (their name here, linkshells, auction listings and delivery box) is kept for "
                + o.optInt("keep_days", 90) + " days after their last visit.", 12, MUTED, false));
        c.addView(space(6));
        JSONArray places = o.optJSONArray("places");
        if (places == null || places.length() == 0) {
            c.addView(text("No places are kept right now.", 13, MUTED, false));
        }
        for (int i = 0; places != null && i < places.length(); i++) {
            final JSONObject pl = places.optJSONObject(i);
            final String id = pl.optString("id"), name = pl.optString("name");
            LinearLayout row = owRow(c, name, "last here " + pl.optString("since") + ", kept until " + pl.optString("expires"));
            LinearLayout buttons = row();
            owButton(buttons, "Forget", new View.OnClickListener() {
                public void onClick(View v) {
                    ask("Forget this place", "Clear the place kept for " + name + "?\n\nIts copy here goes, with anything "
                            + "it left in your auction house or delivery box. They can still visit again and start fresh.",
                            "Forget", new Runnable() {
                                public void run() {
                                    coop(null, true, "forget", id);
                                }
                            });
                }
            });
            owButton(buttons, "Ban", new View.OnClickListener() {
                public void onClick(View v) {
                    ask("Ban", "Ban " + name + " from your world?\n\nTheir launcher cannot bring any character in again. "
                            + "The place stays until you forget it or its time runs out.", "Ban", new Runnable() {
                                public void run() {
                                    coop(null, true, "ban", id);
                                }
                            });
                }
            });
            row.addView(buttons);
        }
        c = card(owList, "Bans");
        JSONArray bans = o.optJSONArray("bans");
        if (bans == null || bans.length() == 0) {
            c.addView(text("Nobody is banned.", 13, MUTED, false));
        }
        for (int i = 0; bans != null && i < bans.length(); i++) {
            final JSONObject ban = bans.optJSONObject(i);
            LinearLayout row = owRow(c, ban.optString("name"), ("key".equals(ban.optString("kind")) ? "their launcher"
                    : "the address " + ban.optString("value")) + ", since " + ban.optString("since"));
            LinearLayout buttons = row();
            owButton(buttons, "Lift ban", new View.OnClickListener() {
                public void onClick(View v) {
                    coop(null, true, "unban", ban.optString("kind"), ban.optString("value"));
                }
            });
            row.addView(buttons);
        }
    }

    void ask(String title, String message, String yes, final Runnable then) {
        styled(dialog()
                .setTitle(title)
                .setMessage(message)
                .setPositiveButton(yes, new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        then.run();
                    }
                })
                .setNegativeButton("Cancel", null)
                .show());
    }

    void askBan(final String id, final String name) {
        ask("Ban", "Ban " + name + " from your world?\n\n"
                + "\u2022 They are logged out, and their launcher cannot bring any character in again.\n"
                + "\u2022 Their character is not harmed: their launcher can still bring it home.\n"
                + "\u2022 You can lift a ban below.", "Ban", new Runnable() {
                    public void run() {
                        if ("relay".equals(addrModeNow)) {
                            coop(null, true, "ban", id); // through the relay every visitor has the relay's address
                            return;
                        }
                        styled(dialog()
                                .setTitle("Ban")
                                .setMessage("Also ban the internet address they came from?\n\nThat is stronger, but it can lock "
                                        + "out other people in the same house, and addresses change.")
                                .setPositiveButton("Address too", new DialogInterface.OnClickListener() {
                                    public void onClick(DialogInterface d, int which) {
                                        coop(null, true, "ban", id, "address");
                                    }
                                })
                                .setNegativeButton("Just their launcher", new DialogInterface.OnClickListener() {
                                    public void onClick(DialogInterface d, int which) {
                                        coop(null, true, "ban", id);
                                    }
                                })
                                .show());
                    }
                });
    }

    void askPassword() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(20), dp(8), dp(20), 0);
        box.addView(text("Visitors type it in their launcher. Only a scrambled form of it is kept.", 13, MUTED, false));
        final EditText pw = edit("Password", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD);
        box.addView(pw);
        styled(dialog()
                .setTitle("World password")
                .setView(box)
                .setPositiveButton("Set", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        String t = pw.getText().toString();
                        if (t.isEmpty()) {
                            toast("Type a password, or use Remove.");
                            return;
                        }
                        coop("The password is set.", true, "set", "password=" + t);
                    }
                })
                .setNegativeButton("Cancel", null)
                .show());
    }

    void pickBanner() {
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                JSONObject o = json(r);
                if (p != null || o == null) {
                    toast(p != null ? p : "No answer.");
                    return;
                }
                if (!o.optBoolean("storage")) {
                    toast("Termux can't reach Download. Run termux-setup-storage in Termux and allow it.");
                    return;
                }
                JSONArray items = o.optJSONArray("items");
                if (items == null || items.length() == 0) {
                    toast("No pictures in Download. Save one there (any size: it is cropped to a wide banner).");
                    return;
                }
                final String[] names = new String[items.length()];
                for (int i = 0; i < names.length; i++) {
                    names[i] = items.optJSONObject(i).optString("path");
                }
                styled(dialog()
                        .setTitle("A picture for the banner")
                        .setItems(names, new DialogInterface.OnClickListener() {
                            public void onClick(DialogInterface d, int which) {
                                coop(null, true, "banner-set", names[which]);
                            }
                        })
                        .setNegativeButton("Cancel", null)
                        .show());
            }
        }, "coop", "banner-list");
    }

    // ================================================================ rules page
    View buildRulesPage() {
        final OptionsPage page = rulesPage;
        ScrollView sv = new ScrollView(this);
        LinearLayout col = column();
        sv.addView(col);
        buildAuctionCard(col);
        LinearLayout top = card(col, "Rules");
        top.addView(text("The PC launcher's Rules page: the same rules, ranges and defaults, written into the server's files "
                + "by the launcher's own code. Saved here, used at the next start.", 14, MUTED, false));
        top.addView(space(10));
        page.presetLine = text("", 14, TEXT, true);
        top.addView(page.presetLine);
        top.addView(space(10));
        LinearLayout r = row();
        Button defaults = button("Use XIFO's defaults", true);
        defaults.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                confirmPreset(page, "Era+", true);
            }
        });
        r.addView(defaults, weight());
        Button presets = button("Presets", false);
        presets.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                pickPreset(page);
            }
        });
        LinearLayout.LayoutParams pp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        pp.leftMargin = dp(8);
        r.addView(presets, pp);
        top.addView(r);
        top.addView(space(8));
        Button reload = button("Reload", false);
        reload.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                loadOptions(page);
            }
        });
        top.addView(reload);
        page.list = new LinearLayout(this);
        page.list.setOrientation(LinearLayout.VERTICAL);
        col.addView(page.list);
        return sv;
    }

    /** The auction house stocking: off, stock only, or stock and buy (the phone's own copy of the launcher's ah_sim). */
    static final String[] AH_MODES = {"off", "stock", "stock-buy"};
    static final String[] AH_LABELS = {"Off", "Stock only", "Stock and buy"};
    Spinner ahPick;
    TextView ahStatus;
    String ahLoaded = "off";

    void buildAuctionCard(LinearLayout col) {
        LinearLayout ah = card(col, "Auction house");
        ah.addView(text("Keeps the auction house stocked with the era's items. Stock only lists them. Stock and buy also "
                + "buys the player's own listings at fair prices, so the player is paid. Off by default. It starts with the "
                + "server; a change while the server runs takes effect at once.", 14, MUTED, false));
        ah.addView(space(10));
        ahPick = spinner();
        ahPick.setAdapter(styledAdapter(AH_LABELS));
        ahPick.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            public void onItemSelected(AdapterView<?> parent, View view, int pos, long id) {
                final String mode = AH_MODES[pos];
                if (mode.equals(ahLoaded)) {
                    return;
                }
                ctl(new Done() {
                    public void run(Result r) {
                        JSONObject o = json(r);
                        if (o == null || !o.optBoolean("ok", false)) {
                            showOops("Auction house not changed", o == null ? toolsMessage(r) : o.optString("error", "No answer."));
                        }
                        loadAuctionMode();
                    }
                }, "ah", "mode", mode);
            }
            public void onNothingSelected(AdapterView<?> parent) {
            }
        });
        ah.addView(ahPick);
        ah.addView(space(6));
        ahStatus = text("", 13, MUTED, false);
        ah.addView(ahStatus);
        loadAuctionMode();
    }

    /** Reads the mode from the server's files and shows it in the dropdown and the status line. */
    void loadAuctionMode() {
        ctl(new Done() {
            public void run(Result r) {
                JSONObject o = json(r);
                if (o == null || !o.optBoolean("ok", false)) {
                    ahStatus.setText(o == null ? toolsMessage(r) : o.optString("error", "Auction house: not available."));
                    return;
                }
                String mode = o.optString("mode", "off");
                ahLoaded = mode;
                for (int i = 0; i < AH_MODES.length; i++) {
                    if (AH_MODES[i].equals(mode)) {
                        ahPick.setSelection(i, false);
                    }
                }
                if ("off".equals(mode)) {
                    ahStatus.setText("Off.");
                } else if (o.optBoolean("running")) {
                    ahStatus.setText("Running now.");
                } else {
                    ahStatus.setText("Set, but not running: it starts with the server.");
                }
            }
        }, "ah", "json");
    }

    void showRulesHeader(OptionsPage page, JSONObject o) {
        page.presets = o.optJSONArray("presets");
        String now = o.isNull("preset") ? "" : o.optString("preset", "");
        if (now.isEmpty()) {
            page.presetLine.setText("Your own rules (they match none of the launcher's presets).");
        } else if (now.equals(o.optString("default_preset", "Era+"))) {
            page.presetLine.setText("These are XIFO's defaults (" + now + ").");
        } else {
            page.presetLine.setText("These match the launcher's " + now + " preset.");
        }
        String how = o.optString("how", "");
        if ("defaults".equals(how)) {
            toast("The server's rules are set to XIFO's defaults.");
        } else if ("kept".equals(how)) {
            toast("The rules were taken from this server's own settings.");
        }
        showRuleMessages(o);
    }

    void showRuleMessages(Result r) {
        JSONObject o = json(r);
        if (o != null) {
            showRuleMessages(o);
        }
    }

    /** What the launcher's code reported (a setting it couldn't find, a module it put right). */
    void showRuleMessages(JSONObject o) {
        JSONArray m = o.optJSONArray("messages");
        if (m == null || m.length() == 0) {
            return;
        }
        StringBuilder b = new StringBuilder();
        for (int i = 0; i < m.length() && i < 6; i++) {
            b.append(i == 0 ? "" : "\n").append(m.optString(i));
        }
        toast(b.toString());
    }

    void pickPreset(final OptionsPage page) {
        if (page.presets == null || page.presets.length() == 0) {
            toast("Open the Rules tab once it has loaded.");
            return;
        }
        final String[] names = new String[page.presets.length()];
        String[] shown = new String[names.length];
        for (int i = 0; i < names.length; i++) {
            JSONObject p = page.presets.optJSONObject(i);
            names[i] = p.optString("name");
            shown[i] = names[i] + ("Era+".equals(names[i]) ? " (XIFO's defaults)" : "") + "\n" + p.optString("words");
        }
        styled(dialog()
                .setTitle("The launcher's presets")
                .setItems(shown, new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        confirmPreset(page, names[which], "Era+".equals(names[which]));
                    }
                })
                .setNegativeButton("Cancel", null)
                .show());
    }

    void confirmPreset(final OptionsPage page, final String name, boolean isDefault) {
        String title = isDefault ? "Use XIFO's defaults?" : "Use " + name + "?";
        styled(dialog()
                .setTitle(title)
                .setMessage("Every rule on this tab is set to the launcher's " + name + " preset"
                        + (isDefault ? " (XIFO's defaults)" : "") + ", and rules changed in the Config tab go back to it too. "
                        + "The World and Bots tabs keep their settings. Used at the next start.")
                .setPositiveButton("Set the rules", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        ctl(new Done() {
                            public void run(Result r) {
                                String p = problem(r);
                                if (p != null) {
                                    toast(p);
                                    return;
                                }
                                filesLoaded = false;
                                showRuleMessages(r);
                                needRestart();
                                loadOptions(page);
                            }
                        }, "rules-preset", name);
                    }
                })
                .setNegativeButton("Cancel", null)
                .show());
    }

    // ================================================================ settings page
    static class Setting {
        String key, type, value, def, desc, rules;
        boolean changed, mine;
    }

    View buildSettingsPage() {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(dp(12), dp(6), dp(12), 0);

        LinearLayout ctl = card(col, "Server settings");
        ctl.addView(text("Every setting in the server's files. A change here wins over the Rules tab.", 13, MUTED, false));
        ctl.addView(space(8));
        LinearLayout r1 = row();
        fileSpinner = spinner();
        r1.addView(fileSpinner, weight());
        changedOnly = new CheckBox(this);
        changedOnly.setText("Changed only");
        changedOnly.setTextColor(TEXT);
        changedOnly.setTypeface(FONT);
        changedOnly.setButtonTintList(android.content.res.ColorStateList.valueOf(L.title));
        r1.addView(changedOnly);
        ctl.addView(r1);

        searchEdit = edit("Search (e.g. EXP_RATE)", InputType.TYPE_CLASS_TEXT);
        ctl.addView(searchEdit);
        settingsInfo = text("", 13, MUTED, false);
        settingsInfo.setPadding(dp(4), dp(6), dp(4), 0);
        ctl.addView(settingsInfo);

        settingsListView = new ListView(this);
        settingsListView.setDivider(null);
        settingsAdapter = new SettingsAdapter();
        settingsListView.setAdapter(settingsAdapter);
        col.addView(settingsListView, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1));

        fileSpinner.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                if (position >= 0 && position < fileNames.size()) {
                    String f = fileNames.get(position);
                    if (!f.equals(currentFile)) {
                        loadSettings(f);
                    }
                }
            }

            public void onNothingSelected(AdapterView<?> parent) {
            }
        });
        searchEdit.addTextChangedListener(new TextWatcher() {
            public void beforeTextChanged(CharSequence s, int a, int b, int c) {
            }

            public void onTextChanged(CharSequence s, int a, int b, int c) {
            }

            public void afterTextChanged(Editable s) {
                filterSettings();
            }
        });
        changedOnly.setOnCheckedChangeListener(new CompoundButton.OnCheckedChangeListener() {
            public void onCheckedChanged(CompoundButton b, boolean on) {
                filterSettings();
            }
        });
        settingsListView.setOnItemClickListener(new AdapterView.OnItemClickListener() {
            public void onItemClick(AdapterView<?> parent, View view, int position, long id) {
                editSetting(shownSettings.get(position));
            }
        });
        return col;
    }

    void loadFiles() {
        settingsInfo.setText("Loading…");
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                JSONObject o = json(r);
                JSONArray files = o == null ? null : o.optJSONArray("files");
                if (p != null || files == null) {
                    settingsInfo.setText(p != null ? p : "No answer.");
                    settingsInfo.setTextColor(RED);
                    return;
                }
                settingsInfo.setTextColor(MUTED);
                filesLoaded = true;
                fileNames.clear();
                List<String> labels = new ArrayList<String>();
                int keep = 0;
                for (int i = 0; i < files.length(); i++) {
                    JSONObject f = files.optJSONObject(i);
                    fileNames.add(f.optString("name"));
                    int changed = f.optInt("changed");
                    labels.add(f.optString("name") + ".lua" + (changed > 0 ? "  (" + changed + " changed)" : ""));
                    if (f.optString("name").equals(currentFile)) {
                        keep = i;
                    }
                }
                ArrayAdapter<String> ad = styledAdapter(labels);
                fileSpinner.setAdapter(ad);
                String want = fileNames.isEmpty() ? null : fileNames.get(keep);
                currentFile = null;
                fileSpinner.setSelection(keep);
                if (want != null) {
                    loadSettings(want);
                }
            }
        }, "files");
    }

    void loadSettings(final String file) {
        currentFile = file;
        final int token = ++fileLoadToken;
        allSettings.clear();
        filterSettings();
        settingsInfo.setText("Loading " + file + ".lua…");
        loadSettingsPage(file, 1, token);
    }

    void loadSettingsPage(final String file, final int from, final int token) {
        ctl(new Done() {
            public void run(Result r) {
                if (token != fileLoadToken) {
                    return; // another file was picked meanwhile
                }
                String p = problem(r);
                JSONObject o = json(r);
                JSONArray items = o == null ? null : o.optJSONArray("items");
                if (p != null || items == null) {
                    settingsInfo.setText(p != null ? p : "No answer.");
                    return;
                }
                for (int i = 0; i < items.length(); i++) {
                    JSONObject it = items.optJSONObject(i);
                    Setting s = new Setting();
                    s.key = it.optString("key");
                    s.type = it.optString("type");
                    s.value = it.optString("value");
                    s.def = it.optString("default");
                    s.desc = it.optString("desc");
                    s.changed = it.optBoolean("changed");
                    s.mine = it.optBoolean("mine", s.changed);
                    s.rules = it.optString("rules", s.def);
                    allSettings.add(s);
                }
                int total = o.optInt("total", allSettings.size());
                int next = from + 60;
                if (items.length() > 0 && next <= total) {
                    settingsInfo.setText("Loading " + file + ".lua… " + allSettings.size() + " of " + total);
                    loadSettingsPage(file, next, token);
                }
                filterSettings();
            }
        }, "settings", file, String.valueOf(from), "60");
    }

    void filterSettings() {
        String q = searchEdit == null ? "" : searchEdit.getText().toString().trim().toLowerCase(Locale.US);
        boolean onlyChanged = changedOnly != null && changedOnly.isChecked();
        shownSettings.clear();
        int changed = 0;
        for (Setting s : allSettings) {
            if (s.changed) {
                changed++;
            }
            if (onlyChanged && !s.changed) {
                continue;
            }
            if (!q.isEmpty() && !s.key.toLowerCase(Locale.US).contains(q) && !s.desc.toLowerCase(Locale.US).contains(q)) {
                continue;
            }
            shownSettings.add(s);
        }
        if (settingsAdapter != null) {
            settingsAdapter.notifyDataSetChanged();
        }
        if (currentFile != null && !allSettings.isEmpty()) {
            settingsInfo.setText(shownSettings.size() + " of " + allSettings.size() + " settings in " + currentFile
                    + ".lua, " + changed + " changed. Tap one to change it.");
        }
    }

    class SettingsAdapter extends BaseAdapter {
        public int getCount() {
            return shownSettings.size();
        }

        public Object getItem(int i) {
            return shownSettings.get(i);
        }

        public long getItemId(int i) {
            return i;
        }

        public View getView(int i, View convert, ViewGroup parent) {
            TextView[] h;
            LinearLayout row;
            if (convert == null) {
                row = new LinearLayout(MainActivity.this);
                row.setOrientation(LinearLayout.VERTICAL);
                row.setPadding(dp(14), dp(10), dp(14), dp(10));
                h = new TextView[3];
                h[0] = text("", 15, TEXT, true);
                h[1] = text("", 14, ACCENT, false);
                h[2] = text("", 13, MUTED, false);
                h[1].setSingleLine(true);
                h[1].setEllipsize(TextUtils.TruncateAt.END);
                h[2].setMaxLines(2);
                h[2].setEllipsize(TextUtils.TruncateAt.END);
                row.addView(h[0]);
                row.addView(h[1]);
                row.addView(h[2]);
                row.setTag(h);
                LinearLayout frame = new LinearLayout(MainActivity.this);
                frame.setPadding(0, dp(3), 0, dp(3));
                frame.addView(row, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
                frame.setTag(row);
                convert = frame;
            }
            row = (LinearLayout) convert.getTag();
            h = (TextView[]) row.getTag();
            Setting s = shownSettings.get(i);
            row.setBackground(box(L.panel, s.changed ? L.title : L.panelBorder, L.panelRadius));
            h[0].setText(s.key);
            h[1].setText(s.value.replace("\n", " ⏎ ") + (s.changed ? "   (default " + s.def.replace("\n", " ") + ")" : ""));
            h[1].setTextColor(s.changed ? AMBER : ACCENT);
            h[2].setText(s.desc);
            h[2].setVisibility(s.desc.isEmpty() ? View.GONE : View.VISIBLE);
            return convert;
        }
    }

    void editSetting(final Setting s) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(22), dp(8), dp(22), 0);
        if (!s.desc.isEmpty()) {
            box.addView(text(s.desc, 14, MUTED, false));
            box.addView(space(10));
        }
        box.addView(text("Default: " + s.def, 13, MUTED, false));
        if (s.rules != null && !s.rules.equals(s.def)) {
            box.addView(text("Rules tab: " + s.rules, 13, MUTED, false));
        }
        box.addView(space(10));

        View input = null;
        if ("bool".equals(s.type)) {
            Switch sw = switchView();
            sw.setText("On (true)");
            sw.setTextColor(TEXT);
            sw.setChecked("true".equals(s.value));
            input = sw;
        } else if ("number".equals(s.type)) {
            EditText e = edit("", InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL | InputType.TYPE_NUMBER_FLAG_SIGNED);
            e.setText(s.value);
            e.setSelection(e.getText().length());
            input = e;
        } else if ("string".equals(s.type)) {
            EditText e = edit("", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
            e.setText(s.value);
            input = e;
        } else {
            box.addView(text("Current: " + s.value, 14, TEXT, false));
            box.addView(space(6));
            box.addView(text("This one is a table. Change it by hand in settings/" + currentFile + ".lua (xifo-shell in Termux).",
                    13, AMBER, false));
        }
        if (input != null) {
            box.addView(input);
        }
        ScrollView sv = new ScrollView(this);
        sv.addView(box);
        final View in = input;
        AlertDialog.Builder b = dialog()
                .setTitle(s.key)
                .setView(sv)
                .setNegativeButton("Cancel", null);
        if (in != null) {
            b.setPositiveButton("Save", new DialogInterface.OnClickListener() {
                public void onClick(DialogInterface d, int which) {
                    String v;
                    if (in instanceof Switch) {
                        v = ((Switch) in).isChecked() ? "true" : "false";
                    } else {
                        v = ((EditText) in).getText().toString();
                        if ("number".equals(s.type)) {
                            v = v.trim();
                        }
                    }
                    saveSetting(s, "set", v);
                }
            });
            if (s.mine) {
                b.setNeutralButton(s.rules != null && !s.rules.equals(s.def) ? "Rules value" : "Default",
                        new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        saveSetting(s, "reset", null);
                    }
                });
            }
        }
        styled(b.show());
    }

    void saveSetting(final Setting s, String how, String value) {
        hideKeyboard();
        Done done = new Done() {
            public void run(Result r) {
                String p = problem(r);
                JSONObject o = json(r);
                if (p != null || o == null) {
                    toast(p != null ? p : "No answer.");
                    return;
                }
                s.value = o.optString("value", s.value);
                s.changed = o.optBoolean("changed", s.changed);
                filterSettings();
                filesLoaded = false; // the change counts in the file list
                rulesPage.loaded = false; // (a rule set here shows as the Config tab's on the Rules tab)
                needRestart();
            }
        };
        if ("reset".equals(how)) {
            ctl(done, "reset", currentFile, s.key);
        } else {
            ctl(done, "set", currentFile, s.key, value);
        }
    }


    // ================================================================ backups page
    View buildBackupPage() {
        ScrollView sv = new ScrollView(this);
        LinearLayout col = column();
        sv.addView(col);

        LinearLayout a = card(col, "Automatic backups");
        a.addView(space(4));
        a.addView(text("While the server runs, the whole world (database and world files) is saved to "
                + "Download/XIFO-Backups. Automatic backups older than 2 days are deleted; "
                + "the ones you make with Back up now are kept.", 14, MUTED, false));
        a.addView(space(10));
        LinearLayout r = row();
        r.addView(text("Back up", 15, TEXT, false), weight());
        backupSpinner = spinner();
        ArrayAdapter<String> ad = styledAdapter(BACKUP_LABELS);
        backupSpinner.setAdapter(ad);
        r.addView(backupSpinner);
        a.addView(r);
        backupSpinner.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                if (backupSpinnerReady && BACKUP_HOURS[position] != backupHoursNow) {
                    setBackupHours(BACKUP_HOURS[position]);
                }
            }

            public void onNothingSelected(AdapterView<?> parent) {
            }
        });
        a.addView(space(6));
        backupLast = text("", 13, MUTED, false);
        a.addView(backupLast);
        backupStorage = text("", 14, AMBER, false);
        backupStorage.setVisibility(View.GONE);
        a.addView(backupStorage);
        a.addView(space(10));
        Button now = button("Back up now", true);
        now.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                backupNow();
            }
        });
        a.addView(now);
        a.addView(space(6));
        backupInfo = text("", 14, MUTED, false);
        a.addView(backupInfo);

        LinearLayout b = card(col, "Import or restore");
        b.addView(space(4));
        b.addView(text("Pick a backup to load. Backups from this app are listed, and so are database files "
                + "you put in Download: a .sql or .sql.gz from the PC client, or a zip from Export-XIFOWorld.ps1. "
                + "The server stops while it loads, and this phone's current world is saved first.", 14, MUTED, false));
        b.addView(space(10));
        Button refresh = button("Refresh list", false);
        refresh.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                loadImportList();
            }
        });
        b.addView(refresh);
        b.addView(space(6));
        importStatus = text("", 14, AMBER, false);
        importStatus.setVisibility(View.GONE);
        b.addView(importStatus);
        importList = new LinearLayout(this);
        importList.setOrientation(LinearLayout.VERTICAL);
        b.addView(importList);
        return sv;
    }

    void loadBackups() {
        loadBackupConfig(null);
        loadImportList();
    }

    void loadBackupConfig(String hours) {
        Done done = new Done() {
            public void run(Result r) {
                String p = problem(r);
                JSONObject o = json(r);
                if (p != null || o == null) {
                    backupLast.setText(p != null ? p : "No answer.");
                    backupLast.setTextColor(RED);
                    return;
                }
                backupLast.setTextColor(MUTED);
                int h = o.optInt("hours", 0);
                backupHoursNow = h;
                int pos = 0;
                for (int i = 0; i < BACKUP_HOURS.length; i++) {
                    if (BACKUP_HOURS[i] == h) {
                        pos = i;
                    }
                }
                backupSpinnerReady = false;
                backupSpinner.setSelection(pos, false);
                backupSpinner.post(new Runnable() {
                    public void run() {
                        backupSpinnerReady = true;
                    }
                });
                long last = o.optLong("last", 0);
                backupLast.setText(last > 0 ? "Last backup: " + when(last) : "No backup made yet.");
                boolean storage = o.optBoolean("storage", false);
                backupStorage.setVisibility(storage ? View.GONE : View.VISIBLE);
                backupStorage.setText("Termux can't reach your Download folder yet. In Termux, run "
                        + "termux-setup-storage and allow it, then come back here.");
            }
        };
        if (hours == null) {
            ctl(done, "backup-config");
        } else {
            ctl(done, "backup-config", hours);
        }
    }

    void setBackupHours(final int hours) {
        backupHoursNow = hours;
        loadBackupConfig(String.valueOf(hours));
        toast(hours == 0 ? "Automatic backups off." : "Backing up every " + hours + " hours while the server runs.");
    }

    void backupNow() {
        if (backingUp || importing) {
            return;
        }
        backingUp = true;
        backupInfo.setTextColor(MUTED);
        backupInfo.setText("Saving a backup…");
        ctl(new Done() {
            public void run(Result r) {
                backingUp = false;
                String out = r.out;
                int at = out.indexOf("XIFO_BACKUP ");
                int failed = out.indexOf("XIFO_BACKUP_FAILED");
                if (failed >= 0) {
                    backupInfo.setText(out.substring(failed + "XIFO_BACKUP_FAILED".length()).trim().split("\n")[0]);
                    backupInfo.setTextColor(RED);
                } else if (at >= 0) {
                    backupInfo.setText("Saved " + out.substring(at + "XIFO_BACKUP ".length()).trim().split("\n")[0]);
                } else {
                    String p = problem(r);
                    backupInfo.setText(p != null ? p : lastLines(out, 4));
                    backupInfo.setTextColor(RED);
                }
                loadBackupConfig(null);
                loadImportList();
            }
        }, "backup");
    }

    void loadImportList() {
        if (importing) {
            return;
        }
        importList.removeAllViews();
        importList.addView(text("Loading…", 14, MUTED, false));
        ctl(new Done() {
            public void run(Result r) {
                importList.removeAllViews();
                String p = problem(r);
                JSONObject o = json(r);
                JSONArray items = o == null ? null : o.optJSONArray("items");
                if (p != null || items == null) {
                    importList.addView(text(p != null ? p : "No answer.", 14, RED, false));
                    return;
                }
                if (!o.optBoolean("storage", true)) {
                    importList.addView(text("Termux can't see your Download folder yet. In Termux, run "
                            + "termux-setup-storage and allow it.", 14, AMBER, false));
                    return;
                }
                if (items.length() == 0) {
                    importList.addView(text("Nothing to import yet. Put the database file from the PC client in "
                            + "your Download folder, then tap Refresh list.", 14, MUTED, false));
                    return;
                }
                for (int i = 0; i < items.length(); i++) {
                    addImportRow(items.optJSONObject(i));
                }
            }
        }, "import-list");
    }

    void addImportRow(final JSONObject it) {
        if (it == null) {
            return;
        }
        final String path = it.optString("path");
        final String name = it.optString("name");
        String kind = it.optString("kind");
        String what = "auto".equals(kind) ? "Automatic backup" : "backup".equals(kind) ? "Backup" : "In Download";
        LinearLayout row = new LinearLayout(this);
        row.setOrientation(LinearLayout.VERTICAL);
        row.setPadding(dp(14), dp(10), dp(14), dp(10));
        row.setBackground(round(CARD2, 12));
        row.addView(text(name, 14, TEXT, true));
        row.addView(text(what + "  ·  " + size(it.optLong("size")) + "  ·  " + when(it.optLong("time")), 12, MUTED, false));
        row.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                confirmImport(path, name);
            }
        });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(8);
        importList.addView(row, lp);
    }

    void confirmImport(final String path, String name) {
        if (importing) {
            toast("An import is already running.");
            return;
        }
        // one of this phone's own backups brings everything back; a world from a PC comes without its players
        final boolean own = path.startsWith("XIFO-Backups/") && (name.startsWith("xifo-auto-")
                || name.startsWith("xifo-manual-") || name.startsWith("xifo-preupdate-"));
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(22), dp(8), dp(22), 0);
        box.addView(text(name, 14, TEXT, true));
        box.addView(space(6));
        box.addView(text("This replaces the world on this phone. The server stops while it loads (a few minutes), and the "
                + "current world is saved to /root/xifo-backups first.", 14, MUTED, false));
        final CheckBox withChars = new CheckBox(this);
        if (own) {
            box.addView(space(6));
            box.addView(text("A backup from this phone: everything comes back, players and characters too.", 13, MUTED, false));
        } else {
            box.addView(space(6));
            box.addView(text("The PC's players and their characters stay on the PC: they come over when they visit "
                    + "(Open world), the way the launcher brings them. The world itself (bot players, settings, the "
                    + "auction house and the rest) comes here.", 13, MUTED, false));
            withChars.setText("Also bring the PC's player accounts and characters");
            withChars.setTextColor(TEXT);
            withChars.setButtonTintList(android.content.res.ColorStateList.valueOf(ACCENT));
            box.addView(withChars);
        }
        styled(dialog()
                .setTitle("Load this world?")
                .setView(box)
                .setPositiveButton("Load it", new DialogInterface.OnClickListener() {
                    public void onClick(DialogInterface d, int which) {
                        doImport(path, !own && withChars.isChecked());
                    }
                })
                .setNegativeButton("Cancel", null)
                .show());
    }

    void doImport(String path, boolean withCharacters) {
        importing = true;
        importList.setAlpha(0.4f);
        importStatus.setVisibility(View.VISIBLE);
        importStatus.setTextColor(AMBER);
        importStatus.setText("Loading the world… this takes a few minutes. You can leave the app; Termux keeps going.");
        ctl(new Done() {
            public void run(Result r) {
                importing = false;
                importList.setAlpha(1f);
                StringBuilder sb = new StringBuilder();
                boolean ok = false;
                for (String line : r.out.split("\n")) {
                    String l = line.trim();
                    if (l.startsWith("XIFO_IMPORTED")) {
                        ok = true;
                        String acc = between(l, "accounts=", " ");
                        String chars = between(l, "characters=", " ");
                        String left = between(l, "left=", " ");
                        if (left.matches("[1-9][0-9]*")) {
                            sb.insert(0, "Loaded the world. " + left + " character(s) stayed on the PC: they come over "
                                    + "when their players visit (Open world). Start the server when you're ready.\n");
                        } else {
                            sb.insert(0, "Loaded: " + acc + " player account(s), " + chars + " character(s). Start the "
                                    + "server when you're ready.\n");
                        }
                    } else if (l.startsWith("!!") || l.startsWith("XX")) {
                        sb.append('\n').append(l.substring(2).trim());
                    } else if (sb.length() > 0 && line.startsWith("    ")) {
                        sb.append(' ').append(l);
                    }
                }
                if (!ok && sb.length() == 0) {
                    String p = problem(r);
                    sb.append(p != null ? p : lastLines(r.out + "\n" + r.errOut, 8));
                }
                importStatus.setText(sb.toString().trim());
                importStatus.setTextColor(ok ? GREEN : RED);
                restartBanner.setVisibility(View.GONE);
                worldPage.loaded = false;
                botsPage.loaded = false;
                rulesPage.loaded = false;
                filesLoaded = false;
                refreshStatus();
                loadImportList();
            }
        }, withCharacters ? new String[] { "import", path, "characters" } : new String[] { "import", path });
    }

    static String between(String s, String start, String end) {
        int a = s.indexOf(start);
        if (a < 0) {
            return "?";
        }
        a += start.length();
        int b = s.indexOf(end, a);
        return b < 0 ? s.substring(a) : s.substring(a, b);
    }

    static String size(long bytes) {
        if (bytes >= 1024L * 1024L) {
            return String.format(Locale.US, "%.1f MB", bytes / (1024.0 * 1024.0));
        }
        return Math.max(1, bytes / 1024) + " KB";
    }

    static String when(long epochSeconds) {
        return new SimpleDateFormat("MMM d, HH:mm", Locale.US).format(new Date(epochSeconds * 1000L));
    }

    // ================================================================ log page
    View buildLogPage() {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(dp(12), dp(6), dp(12), dp(12));
        LinearLayout lc = card(col, "Server logs");
        LinearLayout r = row();
        logSpinner = spinner();
        ArrayAdapter<String> ad = styledAdapter(LOG_LABELS);
        logSpinner.setAdapter(ad);
        r.addView(logSpinner, weight());
        Button refresh = button("Refresh", false);
        refresh.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                loadLog();
            }
        });
        r.addView(refresh);
        lc.addView(r);
        logSpinner.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
            boolean first = true;

            public void onItemSelected(AdapterView<?> p, View v, int pos, long id) {
                if (first) {
                    first = false;
                    return;
                }
                loadLog();
            }

            public void onNothingSelected(AdapterView<?> p) {
            }
        });

        logScroll = new ScrollView(this);
        logScroll.setBackground(box(L.panel, L.panelBorder, L.panelRadius));
        HorizontalScrollView hs = new HorizontalScrollView(this);
        logText = text("", 11, TEXT, false);
        logText.setTypeface(Typeface.MONOSPACE);
        logText.setPadding(dp(10), dp(10), dp(10), dp(10));
        logText.setTextIsSelectable(true);
        hs.addView(logText);
        logScroll.addView(hs);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1);
        lp.topMargin = dp(8);
        col.addView(logScroll, lp);
        return col;
    }

    void loadLog() {
        int pos = Math.max(0, logSpinner.getSelectedItemPosition());
        String[] a = LOG_ARGS[pos];
        logText.setText("Loading…");
        ctl(new Done() {
            public void run(Result r) {
                String p = problem(r);
                if (p != null && r.out.trim().isEmpty()) {
                    logText.setText(p);
                    return;
                }
                logText.setText(r.out.isEmpty() ? "(empty)" : r.out);
                logScroll.post(new Runnable() {
                    public void run() {
                        logScroll.fullScroll(View.FOCUS_DOWN);
                    }
                });
            }
        }, a[0], a[1], "150");
    }

    // ================================================================ small helpers
    int dp(int v) {
        return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
    }

    static String nz(String s) {
        return s == null ? "" : s;
    }

    static String mark(boolean ok) {
        return ok ? "✓" : "✗";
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

    GradientDrawable round(int color, int radiusDp) {
        GradientDrawable g = new GradientDrawable();
        g.setColor(color);
        g.setCornerRadius(dp(radiusDp));
        return g;
    }

    /** A filled box with a thin border (border 0: none), the look's way of drawing panels and controls. */
    GradientDrawable box(int fill, int border, int radiusDp) {
        GradientDrawable g = round(fill, radiusDp);
        if (border != 0) {
            g.setStroke(Math.max(1, dp(1)), border);
        }
        return g;
    }

    TextView text(String s, int sp, int color, boolean bold) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(color);
        t.setTypeface(bold ? FONT_BOLD : FONT);
        return t;
    }

    /** Primary: the look's glossy button. Secondary: an outlined one, like the XIFO app's choice cards. */
    Button button(String label, boolean primary) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        if (primary) {
            b.setTextColor(L.buttonText);
            b.setTypeface(L.buttonCinzel ? FONT_CINZEL : FONT_BOLD);
            GradientDrawable g = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, L.button);
            g.setCornerRadius(dp(L.buttonRadius));
            g.setStroke(Math.max(1, dp(1)), L.buttonBorder);
            b.setBackground(g);
        } else {
            b.setTextColor(L.text);
            b.setTypeface(FONT_SEMI);
            b.setBackground(box(L.light ? 0xCCFFFFFF : 0x22000000, L.panelBorder, 8));
        }
        b.setPadding(dp(14), dp(10), dp(14), dp(10));
        b.setMinHeight(dp(44));
        b.setMinimumHeight(dp(44));
        b.setStateListAnimator(null);
        return b;
    }

    EditText edit(String hint, int type) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setHintTextColor((L.muted & 0x00FFFFFF) | 0xAA000000);
        e.setTextColor(L.text);
        e.setTypeface(FONT);
        e.setInputType(type);
        e.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        e.setBackgroundTintList(android.content.res.ColorStateList.valueOf(L.panelBorder));
        return e;
    }

    Spinner spinner() {
        Spinner sp = new Spinner(this);
        sp.setPopupBackgroundDrawable(box(L.sheet, L.sheetBorder, 8));
        sp.setBackgroundTintList(android.content.res.ColorStateList.valueOf(L.title));
        return sp;
    }

    ArrayAdapter<String> styledAdapter(final List<String> items) {
        return new ArrayAdapter<String>(this, android.R.layout.simple_spinner_item, items) {
            @Override
            public View getView(int position, View convert, ViewGroup parent) {
                TextView t = (TextView) super.getView(position, convert, parent);
                t.setTextColor(L.text);
                t.setTypeface(FONT_SEMI);
                t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
                return t;
            }

            @Override
            public View getDropDownView(int position, View convert, ViewGroup parent) {
                TextView t = (TextView) super.getView(position, null, parent);
                t.setTextColor(L.text);
                t.setTypeface(FONT);
                t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
                t.setPadding(dp(16), dp(12), dp(16), dp(12));
                return t;
            }
        };
    }

    ArrayAdapter<String> styledAdapter(String[] items) {
        return styledAdapter(java.util.Arrays.asList(items));
    }

    Switch switchView() {
        Switch sw = new Switch(this);
        int[][] states = { { android.R.attr.state_checked }, {} };
        sw.setThumbTintList(new android.content.res.ColorStateList(states, new int[] { L.switchThumb, L.light ? 0xFFFFFFFF : 0xFFB5BFD2 }));
        sw.setTrackTintList(new android.content.res.ColorStateList(states, new int[] { L.switchTrack, (L.muted & 0x00FFFFFF) | 0x66000000 }));
        sw.setTypeface(FONT);
        return sw;
    }

    AlertDialog.Builder dialog() {
        return new AlertDialog.Builder(this, L.light ? android.R.style.Theme_Material_Light_Dialog_Alert
                : android.R.style.Theme_Material_Dialog_Alert);
    }

    /** A shown dialog in the look: the sheet's colours and border, buttons in the look's accent. */
    AlertDialog styled(AlertDialog d) {
        try {
            d.getWindow().setBackgroundDrawable(box(L.sheet, L.sheetBorder, 12));
            int[] which = { AlertDialog.BUTTON_POSITIVE, AlertDialog.BUTTON_NEGATIVE, AlertDialog.BUTTON_NEUTRAL };
            for (int w : which) {
                Button b = d.getButton(w);
                if (b != null) {
                    b.setTextColor(L.light ? L.title : L.title);
                    b.setTypeface(FONT_BOLD);
                }
            }
            int titleId = getResources().getIdentifier("alertTitle", "id", "android");
            TextView t = titleId == 0 ? null : (TextView) d.findViewById(titleId);
            if (t != null) {
                t.setTextColor(L.sheetTitle);
                t.setTypeface(titleFont());
            }
            TextView msg = (TextView) d.findViewById(android.R.id.message);
            if (msg != null) {
                msg.setTextColor(L.text);
                msg.setTypeface(FONT);
            }
        } catch (Exception ignored) {
            // a plain dialog is fine too
        }
        return d;
    }

    /** The XIFO app's top tab bar: a dark rounded strip, the chosen part in the look's colour. */
    LinearLayout segmented(final String[] names, final View[] parts) {
        return segmented(names, parts, null);
    }

    /** onShow: run when that part is picked (null: nothing). */
    LinearLayout segmented(final String[] names, final View[] parts, final Runnable[] onShow) {
        final LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL);
        bar.setPadding(dp(3), dp(3), dp(3), dp(3));
        bar.setBackground(box(L.tabBar, 0, 9));
        final TextView[] items = new TextView[names.length];
        for (int i = 0; i < names.length; i++) {
            final int index = i;
            TextView t = text(names[i], 14, L.tabOff, false);
            t.setGravity(Gravity.CENTER);
            t.setPadding(0, dp(7), 0, dp(7));
            t.setOnClickListener(new View.OnClickListener() {
                public void onClick(View v) {
                    for (int k = 0; k < items.length; k++) {
                        boolean on = k == index;
                        items[k].setBackground(on ? box(L.tabSel, 0, 7) : null);
                        items[k].setTextColor(on ? L.tabSelText : L.tabOff);
                        items[k].setTypeface(on ? FONT_BOLD : FONT_SEMI);
                        parts[k].setVisibility(on ? View.VISIBLE : View.GONE);
                    }
                    hideKeyboard();
                    if (onShow != null && index < onShow.length && onShow[index] != null) {
                        onShow[index].run();
                    }
                }
            });
            items[i] = t;
            bar.addView(t, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        }
        items[0].performClick();
        return bar;
    }

    LinearLayout column() {
        LinearLayout col = new LinearLayout(this);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setPadding(dp(10), dp(4), dp(10), dp(24));
        return col;
    }

    LinearLayout card(LinearLayout parent) {
        return card(parent, null);
    }

    /** An XIFO window: the look's panel and border, and with a title its header strip (diamond, Cinzel or Selawik). */
    LinearLayout card(LinearLayout parent, String title) {
        LinearLayout outer = new LinearLayout(this);
        outer.setOrientation(LinearLayout.VERTICAL);
        outer.setBackground(box(L.panel, L.panelBorder, L.panelRadius));
        int inset = Math.max(1, dp(1));
        outer.setPadding(inset, inset, inset, inset);
        if (title != null) {
            LinearLayout head = new LinearLayout(this);
            head.setOrientation(LinearLayout.HORIZONTAL);
            head.setGravity(Gravity.CENTER_VERTICAL);
            head.setPadding(dp(12), dp(9), dp(12), dp(9));
            if (L.head != null) {
                GradientDrawable g = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, L.head);
                float r = dp(Math.max(0, L.panelRadius - 1));
                g.setCornerRadii(new float[] { r, r, r, r, 0, 0, 0, 0 });
                head.setBackground(g);
            }
            if (L.diamond) {
                View d = new View(this);
                d.setBackgroundColor(L.title);
                d.setRotation(45);
                LinearLayout.LayoutParams dl = new LinearLayout.LayoutParams(dp(6), dp(6));
                dl.setMargins(dp(2), 0, dp(10), 0);
                head.addView(d, dl);
            }
            TextView t = text(title, L.cinzelTitles ? 14 : 15, L.title, true);
            t.setTypeface(titleFont());
            head.addView(t, weight());
            outer.addView(head);
            View line = new View(this);
            line.setBackgroundColor(L.headLine);
            outer.addView(line, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, inset));
        }
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        body.setPadding(dp(14), dp(title != null ? 10 : 14), dp(14), dp(14));
        outer.addView(body);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.setMargins(0, dp(6), 0, dp(6));
        parent.addView(outer, lp);
        return body;
    }

    // ================================================================ settings sheet (the gear): the look
    void showLookSheet() {
        final android.app.Dialog sheet = new android.app.Dialog(this);
        sheet.requestWindowFeature(Window.FEATURE_NO_TITLE);
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        GradientDrawable bg = new GradientDrawable();
        bg.setColor(L.sheet);
        float r = dp(16);
        bg.setCornerRadii(new float[] { r, r, r, r, 0, 0, 0, 0 });
        bg.setStroke(Math.max(1, dp(1)), L.sheetBorder);
        box.setBackground(bg);
        box.setPadding(dp(18), dp(14), dp(18), dp(22));

        LinearLayout top = row();
        TextView title = text("Settings", 17, L.sheetTitle, true);
        title.setTypeface(titleFont());
        top.addView(title, weight());
        android.widget.ImageView close = new android.widget.ImageView(this);
        close.setImageDrawable(new Icon(Icon.CLOSE, L.muted));
        close.setPadding(dp(8), dp(8), dp(8), dp(8));
        close.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                sheet.dismiss();
            }
        });
        top.addView(close, new LinearLayout.LayoutParams(dp(38), dp(38)));
        box.addView(top);
        box.addView(space(10));

        TextView section = text("LOOK", 11, L.muted, true);
        section.setLetterSpacing(0.08f);
        box.addView(section);
        box.addView(space(6));
        for (int rowIndex = 0; rowIndex < 2; rowIndex++) {
            LinearLayout r2 = row();
            for (int k = 0; k < 2; k++) {
                final Look look = Look.ALL[rowIndex * 2 + k];
                boolean on = look == L;
                LinearLayout c = row();
                c.setPadding(dp(12), dp(10), dp(10), dp(10));
                c.setBackground(box(0x00000000, on ? L.title : L.panelBorder, 8));
                TextView name = text(look.name, 15, on ? L.title : L.text, false);
                c.addView(name, weight());
                if (on) {
                    android.widget.ImageView check = new android.widget.ImageView(this);
                    check.setImageDrawable(new Icon(Icon.CHECK, L.title));
                    c.addView(check, new LinearLayout.LayoutParams(dp(18), dp(18)));
                }
                c.setOnClickListener(new View.OnClickListener() {
                    public void onClick(View v) {
                        sheet.dismiss();
                        if (look != L) {
                            getSharedPreferences("xifo", MODE_PRIVATE).edit().putString("look", look.id).apply();
                            recreate();
                        }
                    }
                });
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1);
                lp.setMargins(k == 0 ? 0 : dp(5), dp(5), k == 0 ? dp(5) : 0, dp(5));
                r2.addView(c, lp);
            }
            box.addView(r2);
        }
        box.addView(space(14));
        TextView about = text("ABOUT", 11, L.muted, true);
        about.setLetterSpacing(0.08f);
        box.addView(about);
        box.addView(space(6));
        box.addView(text("XIFO Server " + versionName() + ". Runs and sets up the XI: Forever Offline server on this phone. "
                + "The looks, pictures and fonts follow the XIFO app. Fonts: Cinzel and Selawik (SIL Open Font License). "
                + "An unofficial fan project, not affiliated with Square Enix.", 13, L.text, false));
        box.addView(space(10));
        Button lic = button("Font licenses", false);
        lic.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                String t;
                try {
                    java.io.InputStream in = getAssets().open("fonts/FONTS-LICENSE.txt");
                    java.io.ByteArrayOutputStream out = new java.io.ByteArrayOutputStream();
                    byte[] buf = new byte[4096];
                    for (int n; (n = in.read(buf)) > 0;) {
                        out.write(buf, 0, n);
                    }
                    in.close();
                    t = out.toString("UTF-8");
                } catch (Exception e) {
                    t = "Cinzel and Selawik: SIL Open Font License 1.1 (https://openfontlicense.org)";
                }
                TextView body = text(t, 12, L.text, false);
                body.setPadding(dp(20), dp(8), dp(20), dp(8));
                body.setTextIsSelectable(true);
                ScrollView sv = new ScrollView(MainActivity.this);
                sv.addView(body);
                styled(dialog().setTitle("Font licenses").setView(sv).setPositiveButton("Close", null).show());
            }
        });
        box.addView(lic);

        sheet.setContentView(box);
        Window win = sheet.getWindow();
        if (win != null) {
            win.setBackgroundDrawable(new android.graphics.drawable.ColorDrawable(0x00000000));
            win.setLayout(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            win.setGravity(Gravity.BOTTOM);
        }
        sheet.show();
    }

    String versionName() {
        try {
            return getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
        } catch (Exception e) {
            return "";
        }
    }

    LinearLayout row() {
        LinearLayout r = new LinearLayout(this);
        r.setOrientation(LinearLayout.HORIZONTAL);
        r.setGravity(Gravity.CENTER_VERTICAL);
        return r;
    }

    LinearLayout.LayoutParams weight() {
        return new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1);
    }

    View gap() {
        View v = new View(this);
        v.setLayoutParams(new LinearLayout.LayoutParams(dp(8), 1));
        return v;
    }

    View space(int h) {
        View v = new View(this);
        v.setLayoutParams(new LinearLayout.LayoutParams(1, dp(h)));
        return v;
    }

    void toast(String s) {
        Toast.makeText(this, s, Toast.LENGTH_LONG).show();
    }

    void hideKeyboard() {
        View f = getCurrentFocus();
        if (f != null) {
            InputMethodManager imm = (InputMethodManager) getSystemService(INPUT_METHOD_SERVICE);
            imm.hideSoftInputFromWindow(f.getWindowToken(), 0);
        }
    }
}
