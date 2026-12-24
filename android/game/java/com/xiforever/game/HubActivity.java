package com.xiforever.game;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.res.ColorStateList;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Typeface;
import android.net.ConnectivityManager;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.provider.Settings;
import android.text.InputFilter;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.AdapterView;
import android.widget.ArrayAdapter;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.Spinner;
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
 * files, and the way into the game itself, which is XI on Anything's
 * GameActivity in a process of its own. This page signs nobody in: it asks
 * the Hub for a one-time game sign-in and hands it to the game as its
 * launcher does on a PC (--server, --user and FFXI_PASSWORD).
 */
public final class HubActivity extends Activity {
    private static final int NAVY = 0xFF0B1741, PANEL = 0xFF13275B, GOLD = 0xFFFFE0A3, LIGHT = 0xFFBDD9FA,
            WHITE = 0xFFFFFFFF, RED = 0xFFFF9A8A;
    /* where a copy from a PC goes, on the phone's own storage */
    private static final String SHARED = "XIFO";

    private interface Job {
        /* off the main thread; returns what to do with the result on it */
        Runnable run() throws Exception;
    }

    /* one download at a time in this app, whichever page started it */
    private static final Object DOWNLOAD = new Object();

    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final ArrayDeque<Runnable> back = new ArrayDeque<>();
    private final SecureRandom random = new SecureRandom();
    private LinearLayout page;
    private TextView note;
    private Vault vault;
    private HubApi hub;
    private File base;
    private boolean busy, asked, waitingForAccess;
    /* when this page last started the game, to tell on return why it closed at once; 0 otherwise */
    private long gameStarted;
    private volatile boolean stop;
    private String latest;
    private List<HubApi.Character> roster = new ArrayList<>();
    private HubApi.Visit visit;
    private Runnable current;

    // ----- small view helpers -----
    private int dp(float v) {
        return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, getResources().getDisplayMetrics()));
    }

    private TextView text(String s, float sp, int colour) {
        TextView t = new TextView(this);
        t.setText(s);
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(colour);
        t.setPadding(0, dp(4), 0, dp(4));
        page.addView(t, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        return t;
    }

    private TextView title(String s) {
        TextView t = text(s, 22, GOLD);
        t.setTypeface(Typeface.DEFAULT_BOLD);
        return t;
    }

    private Button button(String label, final Runnable action) {
        Button b = new Button(this);
        b.setText(label);
        b.setAllCaps(false);
        b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 17);
        b.setTextColor(WHITE);
        b.setBackgroundTintList(ColorStateList.valueOf(PANEL));
        b.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View v) {
                if (!busy)
                    action.run();
            }
        });
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(6);
        page.addView(b, lp);
        return b;
    }

    private EditText field(String hint, int most, int type) {
        EditText e = new EditText(this);
        e.setHint(hint);
        e.setSingleLine(true);
        e.setInputType(type);
        e.setTextColor(WHITE);
        e.setHintTextColor(LIGHT);
        e.setFilters(new InputFilter[] {new InputFilter.LengthFilter(most)});
        page.addView(e, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        return e;
    }

    private Spinner choice(String label, String[] options, int picked) {
        text(label, 14, LIGHT);
        Spinner s = new Spinner(this);
        ArrayAdapter<String> a = new ArrayAdapter<>(this, android.R.layout.simple_spinner_item, options);
        a.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        s.setAdapter(a);
        s.setSelection(picked);
        page.addView(s, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        return s;
    }

    private void say(String s) {
        note.setText(s == null ? "" : s);
        note.setVisibility(s == null || s.isEmpty() ? View.GONE : View.VISIBLE);
    }

    private void confirm(String question, String yes, final Runnable action) {
        new AlertDialog.Builder(this).setMessage(question)
                .setPositiveButton(yes, new DialogInterface.OnClickListener() {
                    @Override
                    public void onClick(DialogInterface d, int which) {
                        action.run();
                    }
                }).setNegativeButton("Go back", null).show();
    }

    /* Shows a page. `again` draws it; Back returns to the page shown before. */
    private void open(Runnable again) {
        if (current != null)
            back.push(current);
        show(again);
    }

    private void show(Runnable again) {
        current = again;
        page.removeAllViews();
        say("");
        again.run();
    }

    private void home() {
        back.clear();
        current = null;
        show(vault.state() == Vault.UNREADABLE ? lockedPage : vault.token() == null ? welcomePage : homePage);
    }

    /* Runs a job off the main thread, with the page's buttons held meanwhile. */
    private void work(String doing, final Job job) {
        if (busy)
            return;
        busy = true;
        say(doing);
        worker.execute(new Runnable() {
            @Override
            public void run() {
                Runnable after;
                try {
                    after = job.run();
                } catch (final HubException e) {
                    after = new Runnable() {
                        @Override
                        public void run() {
                            say(e.say());
                        }
                    };
                } catch (final Exception e) {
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
                == android.content.pm.PackageManager.PERMISSION_GRANTED;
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

    private String[] gameArgs(String... extra) {
        List<String> args = new ArrayList<>();
        File dats = new File(base, "dats");
        if (dats.isDirectory()) {
            args.add("--dats");
            args.add(dats.getPath());
        }
        for (String a : extra)
            args.add(a);
        return args.toArray(new String[0]);
    }

    private void startGame(String[] args, String[] env) {
        String problem = gameProblem();
        if (problem != null) {
            say(problem);
            return;
        }
        gameStarted = System.currentTimeMillis();
        startActivity(new Intent(this, BuildActivity.class).putExtra(GameActivity.EXTRA_ARGS, args)
                .putExtra(GameActivity.EXTRA_ENV, env).putExtra(GameActivity.EXTRA_BUILD, Config.GAME_BUILD));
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

    private void enterHub(HubApi.Ticket t) {
        // every link the game makes must show the Hub's key (XIFO_LOGIN_PIN), and its lobby must be the TLS one
        // (loader 3). --trust off: no "trust this computer" token is asked for, the sign-in is used once.
        startGame(gameArgs("--server", Config.HUB_HOST, "--user", t.login, "--loader-version", "3.0.0", "--trust",
                "off"), new String[] {"FFXI_PASSWORD=" + t.password, "XIFO_LOGIN_PIN=" + Pin.hex(Config.HUB_PIN)});
    }

    // ----- pages -----
    private void banner() {
        try (InputStream in = getAssets().open("xifo/hub_banner.jpg")) {
            Bitmap picture = BitmapFactory.decodeStream(in);
            if (picture != null) {
                ImageView v = new ImageView(this);
                v.setImageBitmap(picture);
                v.setAdjustViewBounds(true);
                v.setScaleType(ImageView.ScaleType.FIT_CENTER);
                LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                        ViewGroup.LayoutParams.WRAP_CONTENT);
                lp.bottomMargin = dp(8);
                page.addView(v, lp);
                return;
            }
        } catch (IOException e) {
            // a build without the picture
        }
        title("XI: Forever Offline");
    }

    private void footer() {
        String problem = gameProblem();
        text(problem == null ? "Game files: ready (" + Config.GAME_BUILD + ")" : problem, 14,
                problem == null ? LIGHT : RED);
        button("Game files", new Runnable() {
            @Override
            public void run() {
                open(filesPage);
            }
        });
        button("Play on another world", new Runnable() {
            @Override
            public void run() {
                confirm("This opens the game's own sign-in screen, for a world on your PC or another server. "
                        + "You need that world's address, account and password.", "Open", new Runnable() {
                            @Override
                            public void run() {
                                startGame(gameArgs(), new String[0]);
                            }
                        });
            }
        });
        button("Game log", new Runnable() {
            @Override
            public void run() {
                open(logPage);
            }
        });
        button("About and licenses", new Runnable() {
            @Override
            public void run() {
                open(aboutPage);
            }
        });
        String line = "TEST build " + Config.VERSION;
        if (HubApi.newer(latest, Config.VERSION))
            line += "   -   The Hub runs " + latest + ": get the newer app from xiforever.com.";
        text(line, 12, HubApi.newer(latest, Config.VERSION) ? GOLD : LIGHT);
    }

    private final Runnable welcomePage = new Runnable() {
        @Override
        public void run() {
            banner();
            title("Welcome");
            text("Play XI: Forever Offline on The Hub from this phone. Make characters here, or bring one over "
                    + "from your PC.", 16, WHITE);
            button("Link this phone to The Hub", new Runnable() {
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
            title("This phone's profile can't be read");
            text("It was made on another phone, or it is damaged. Nothing is lost on The Hub: bring your "
                    + "characters back with the backup code you saved.", 16, WHITE);
            button("Restore characters with a backup code", new Runnable() {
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
            title("The Hub");
            button("Play", new Runnable() {
                @Override
                public void run() {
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
                                if (HubApi.newer(latest, Config.VERSION) && current == homePage && !busy) {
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

    private final Runnable rosterPage = new Runnable() {
        @Override
        public void run() {
            title("Characters");
            if (roster.isEmpty())
                text("Your first adventure starts here. Create a character: no PC or account is needed.", 16,
                        WHITE);
            for (final HubApi.Character c : roster) {
                String label = c.name + "   -   " + c.jobName() + "   -   " + (c.dead ? "Fallen" : c.modeName());
                Button b = button(label, new Runnable() {
                    @Override
                    public void run() {
                        if (c.dead) {
                            say(c.name + " has fallen. Entry is disabled.");
                            return;
                        }
                        confirm("Enter the Hub as " + c.name + "? Choose " + c.name
                                + " on the game's character list.", "Enter the Hub", new Runnable() {
                                    @Override
                                    public void run() {
                                        play(c);
                                    }
                                });
                    }
                });
                if (c.dead)
                    b.setTextColor(RED);
            }
            if (roster.size() < 16)
                button("Create character", new Runnable() {
                    @Override
                    public void run() {
                        open(createPage);
                    }
                }).setTextColor(GOLD);
        }
    };

    private void play(final HubApi.Character c) {
        if (gameProblem() != null) {
            say(gameProblem());
            return;
        }
        final String key = vault.token();
        work("Asking The Hub for a way in...", new Job() {
            @Override
            public Runnable run() throws Exception {
                final HubApi.Ticket t = hub.play(key, c.id);
                return new Runnable() {
                    @Override
                    public void run() {
                        enterHub(t);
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
            title("Create character");
            final EditText name = field("Name: 3 to 15 letters", 15,
                    InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
                            | InputType.TYPE_TEXT_FLAG_CAP_WORDS);
            String[] modes = new String[HubApi.MODES.length];
            for (int i = 0; i < modes.length; i++)
                modes[i] = HubApi.modeName(HubApi.MODES[i]);
            final Spinner mode = choice("Mode", modes, 0);
            final TextView rules = text("", 14, GOLD);
            final CheckBox option = new CheckBox(HubActivity.this);
            option.setTextColor(WHITE);
            page.addView(option);
            final LinearLayout outer = page, looks = new LinearLayout(HubActivity.this);
            looks.setOrientation(LinearLayout.VERTICAL);
            outer.addView(looks);
            page = looks;
            final Spinner race = choice("Race", HubApi.RACES, 0);
            final Spinner face = choice("Face", new String[] {"1", "2", "3", "4", "5", "6", "7", "8"}, 0);
            final Spinner hair = choice("Hair", new String[] {"A", "B"}, 0);
            final Spinner size = choice("Size", HubApi.SIZES, 1);
            final Spinner job = choice("Job", HubApi.JOBS, 0);
            final Spinner nation = choice("Home nation", HubApi.NATIONS, 0);
            page = outer;
            final Runnable follow = new Runnable() {
                @Override
                public void run() {
                    int m = HubApi.MODES[mode.getSelectedItemPosition()];
                    option.setVisibility(m == 4 || m == 6 ? View.VISIBLE : View.GONE);
                    option.setText(m == 4 ? "Permadeath" : "Era+");
                    looks.setVisibility(m == 4 ? View.GONE : View.VISIBLE);
                    rules.setText(HubApi.modeRules(m, option.isChecked()));
                }
            };
            mode.setOnItemSelectedListener(new AdapterView.OnItemSelectedListener() {
                @Override
                public void onItemSelected(AdapterView<?> parent, View view, int position, long id) {
                    option.setChecked(false);
                    follow.run();
                }

                @Override
                public void onNothingSelected(AdapterView<?> parent) {
                }
            });
            option.setOnClickListener(new View.OnClickListener() {
                @Override
                public void onClick(View v) {
                    follow.run();
                }
            });
            follow.run();
            button("Review", new Runnable() {
                @Override
                public void run() {
                    final HubApi.Character c = new HubApi.Character();
                    c.name = name.getText().toString().trim();
                    c.mode = HubApi.MODES[mode.getSelectedItemPosition()];
                    c.option = (c.mode == 4 || c.mode == 6) && option.isChecked();
                    c.race = race.getSelectedItemPosition() + 1;
                    c.face = 2 * face.getSelectedItemPosition() + hair.getSelectedItemPosition();
                    c.size = size.getSelectedItemPosition();
                    c.job = job.getSelectedItemPosition() + 1;
                    c.nation = nation.getSelectedItemPosition();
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
            }).setTextColor(GOLD);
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
            title("Bring a character from your PC");
            text("On your PC, stop the game. In the launcher open Characters with Co-op on, pick the character "
                    + "and press Play on 3DS... (the same code works here). Type the 12-character code within "
                    + "five minutes.", 16, WHITE);
            text("Your save at home stays locked during the visit. Keep the launcher open.", 14, LIGHT);
            final EditText code = field("Visit code", 16,
                    InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS
                            | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
            button("Link", new Runnable() {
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
            title("Hub visit");
            final boolean active = visit != null && "active".equals(visit.state);
            if (visit == null)
                text("Press Refresh to check your visit.", 16, WHITE);
            else if (active)
                text(visit.name + " from your PC is visiting The Hub" + (visit.online ? " and is in the game now."
                        : "."), 16, WHITE);
            else if ("left".equals(visit.state))
                text("The visit is over. Pick your character up on your home PC.", 16, WHITE);
            else
                text("This visit has ended.", 16, WHITE);
            button("Refresh", new Runnable() {
                @Override
                public void run() {
                    refreshVisit(false, false);
                }
            });
            if (active) {
                button("Enter the Hub", new Runnable() {
                    @Override
                    public void run() {
                        if (gameProblem() != null) {
                            say(gameProblem());
                            return;
                        }
                        final String key = vault.token();
                        final HubApi.Visit known = visit;
                        work("Asking The Hub for a way in...", new Job() {
                            @Override
                            public Runnable run() throws Exception {
                                final HubApi.Ticket t = hub.playVisit(key, known);
                                return new Runnable() {
                                    @Override
                                    public void run() {
                                        enterHub(t);
                                    }
                                };
                            }
                        });
                    }
                });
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
            title("Back up characters");
            text("Your characters open only with this phone's private key. If the phone is lost, reset or the "
                    + "app is removed, this code is the only way to get them back.", 16, WHITE);
            text("Anyone with the code can play your characters. Never post it. Write it down, or keep a "
                    + "screenshot somewhere private.", 14, GOLD);
            final TextView code = text("", 20, WHITE);
            code.setTypeface(Typeface.MONOSPACE);
            code.setTextIsSelectable(true);
            button("Show my backup code", new Runnable() {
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
                    code.setText(lines.toString().trim());
                }
            });
        }
    };

    private final Runnable restorePage = new Runnable() {
        @Override
        public void run() {
            title("Restore characters");
            text("Type the backup code you saved, from this app or from a New 3DS. Dashes, spaces and small "
                    + "letters are fine.", 16, WHITE);
            final EditText code = field("Backup code", 120,
                    InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS
                            | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD);
            button("Restore", new Runnable() {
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

    private ProgressBar bar;
    private TextView barLine;

    private final Runnable filesPage = new Runnable() {
        @Override
        public void run() {
            title("Game files");
            String problem = gameProblem();
            File chosen = chosenFolder();
            String tag = GameFiles.installedTag(base);
            if (problem == null)
                text(chosen != null ? "Ready: your own copy in " + chosen.getPath() + "."
                        : "Ready: " + tag + " (game version " + Config.GAME_BUILD + ").", 16, WHITE);
            else
                text(problem, 16, RED);
            text("The game is about 8 GB to download and 15 GB on the phone. Use Wi-Fi and keep the app open: "
                    + "a download that stops carries on where it was.", 14, LIGHT);
            long free = base.getUsableSpace();
            if (free > 0)
                text(String.format(Locale.ROOT, "Free space on this phone: %.1f GB", free / 1e9), 14, LIGHT);
            bar = new ProgressBar(HubActivity.this, null, android.R.attr.progressBarStyleHorizontal);
            bar.setMax(1000);
            bar.setVisibility(View.GONE);
            page.addView(bar, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.WRAP_CONTENT));
            barLine = text("", 14, WHITE);
            if (chosen == null)
                button(tag == null ? "Download the game files" : "Check for missing files", new Runnable() {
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
                }).setTextColor(GOLD);
            button(chosen == null ? "Use a copy from my PC instead" : "Check my copy again", new Runnable() {
                @Override
                public void run() {
                    open(copyPage);
                }
            });
            if (chosen != null)
                button("Use the app's own download instead", new Runnable() {
                    @Override
                    public void run() {
                        if (!new File(base, "game-dir.txt").delete())
                            say("Could not switch.");
                        else
                            show(filesPage);
                    }
                });
        }
    };

    private void download() {
        if (busy)
            return;
        busy = true;
        stop = false;
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        final ProgressBar progress = bar;
        final TextView line = barLine;
        progress.setVisibility(View.VISIBLE);
        final Button halt = button("Stop", new Runnable() {
            @Override
            public void run() {
            }
        });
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
                        progress.setProgress(total > 0 ? (int) (done * 1000 / total) : 0);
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
                    }
                });
            }
        });
    }

    private final Runnable copyPage = new Runnable() {
        @Override
        public void run() {
            final File shared = new File(Environment.getExternalStorageDirectory(), SHARED);
            title("Use a copy from my PC");
            text("1. Connect the phone to your PC with a USB cable and choose File transfer on the phone.", 16, WHITE);
            text("2. On the phone's storage make a folder named " + SHARED + ". Copy into it the FINAL FANTASY XI "
                    + "folder your launcher plays, and the PlayOnlineViewer folder beside it if there is one.", 16,
                    WHITE);
            text("3. Press the button below and allow All files access, so the app can read that folder.", 16, WHITE);
            text("A copy from your PC already has the era files your launcher put in. It stays on the phone "
                    + "when the app is removed. Never share it.", 14, LIGHT);
            button("Use the copy in " + SHARED, new Runnable() {
                @Override
                public void run() {
                    useCopy(shared);
                }
            }).setTextColor(GOLD);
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
            title("Game log");
            text("The end of the game's own log from its last run. Check it for names before you share it.", 14,
                    LIGHT);
            File log = new File(new File(base, "data"), "host64.log");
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
            TextView body = text(tail, 11, WHITE);
            body.setTypeface(Typeface.MONOSPACE);
            body.setTextIsSelectable(true);
            text(log.getPath(), 11, LIGHT);
        }
    };

    private String licence;

    private final Runnable aboutPage = new Runnable() {
        @Override
        public void run() {
            title("About");
            text("XIFO Hub " + Config.VERSION + ", a test build. XI: Forever Offline is an unofficial, "
                    + "non-commercial fan project, not affiliated with or endorsed by Square Enix. FINAL FANTASY XI "
                    + "is Square Enix's.", 15, WHITE);
            text("The game runs on XI on Anything by its contributors (github.com/ff-on-anything/"
                    + "xi-on-anything), with XI: Forever Offline's Hub pages in front. Thank you to them, and to "
                    + "Inamul_Hasan, whose New 3DS client the Hub's handheld door was made for.", 15, WHITE);
            text("The source of this app's own pages is in the XI: Forever Offline kit, in its android folder "
                    + "(github.com/Hurami89/xi-forever-offline).", 15, WHITE);
            text("Licenses", 18, GOLD);
            String[] names;
            try {
                names = getAssets().list("licenses");
            } catch (IOException e) {
                names = null;
            }
            if (names == null || names.length == 0)
                text("This build carries no license files.", 14, RED);
            else
                for (final String name : names)
                    button(name.replace(".txt", ""), new Runnable() {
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
            title(licence.replace(".txt", ""));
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
            text(body, 11, WHITE).setTypeface(Typeface.MONOSPACE);
        }
    };

    // ----- the activity -----
    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        base = getExternalFilesDir(null);
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(NAVY);
        scroll.setFillViewport(true);
        scroll.setFitsSystemWindows(true);
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        column.setPadding(dp(18), dp(14), dp(18), dp(18));
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        column.addView(page, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        note = new TextView(this);
        note.setTextSize(TypedValue.COMPLEX_UNIT_SP, 15);
        note.setTextColor(GOLD);
        note.setGravity(Gravity.START);
        note.setPadding(dp(10), dp(8), dp(10), dp(8));
        note.setBackgroundColor(0xFF06112C);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT);
        lp.topMargin = dp(12);
        column.addView(note, lp);
        scroll.addView(column, new ScrollView.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.WRAP_CONTENT));
        setContentView(scroll);
        if (base == null) {
            title("Storage is not available");
            text("This phone's storage cannot be reached right now. Close the app and try again.", 16, WHITE);
            say("");
            return;
        }
        vault = new Vault(this);
        hub = new HubApi(new HubHttp(Config.HUB_HOST, Config.HUB_PORT, Config.HUB_PIN));
        home();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (base == null || busy || current == null)
            return;
        if (waitingForAccess) {
            waitingForAccess = false;
            if (canReadAnywhere())
                useCopy(new File(Environment.getExternalStorageDirectory(), SHARED));
            return;
        }
        String why = gameStarted == 0 ? null : signInProblem(gameStarted);
        gameStarted = 0;
        // the game may have changed things: a visit's state, the log, the files' line
        if (current == homePage || current == welcomePage || current == lockedPage || current == logPage)
            show(current);
        if (why != null)
            say(why);
    }

    @Override
    public void onBackPressed() {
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
        stop = true;
        worker.shutdown();
        super.onDestroy();
    }
}
