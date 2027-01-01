package com.xifo.servercontrol;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.Switch;
import android.widget.TextView;

import com.xiforever.game.Handed;
import com.xiforever.game.HubActivity;
import com.xiforever.game.LocalWorld;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;

/*
 * PLAY ON THIS PHONE and the Updates card's switch (java/com/xifo/servercontrol/PlayHere.java), on a PC: the
 * real PlayHere against a stand-in for XIFO Server's page, with a test in the place of Termux and the phone's
 * tools. It checks which commands go to the phone's tools and when, that an account is only ever made or, after
 * its owner said so, given a new password, and what is handed to the Hub page's side.
 *
 *   java com.xifo.servercontrol.PlayTests <XIFO Server's MainActivity.java> <the stand-in's MainActivity.java>
 */
public final class PlayTests {
    private static final String KEY = "SHA256:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";
    private static final String NOBODY = "{\"ok\":true,\"accounts\":[]}";
    private static final String PLAYERS = "proot warning: can't sanitize binding\n{\"ok\": true, \"accounts\": ["
            + "{\"id\": 1000, \"login\": \"hurami\", \"characters\": 3, \"banned\": false}, "
            + "{\"id\": 1001, \"login\": \"Solo\", \"characters\": 1, \"banned\": false}]}\n";
    private static int checks;
    private static MainActivity page;
    private static LinearLayout card;
    private static PlayHere play;
    private static Button button;
    private static TextView note, account;
    private static final List<String> passwords = new ArrayList<>();
    /* everything a player could read so far: notes, toasts, questions, and what the app keeps */
    private static final List<String> shown = new ArrayList<>();

    private static void ok(boolean condition, String what) {
        checks++;
        if (!condition)
            throw new AssertionError(what);
    }

    private static void same(Object want, Object got, String what) {
        checks++;
        if (want == null ? got != null : !want.equals(got))
            throw new AssertionError(what + ": expected <" + want + "> but got <" + got + ">");
    }

    /* A phone on which the pages are opened for the first time, with a world that runs and has shown its key. */
    private static void fresh() {
        collect();
        Activity.preferences.clear();
        AlertDialog.open.clear();
        Handed.take();
        page = new MainActivity();
        page.state = "running";
        page.fingerprint = KEY;
        page.addrModeNow = "local";
        card = new LinearLayout(page);
        play = new PlayHere(page, card);
        same(4, card.getChildCount(), "a gap, the button, its note and the account's line");
        button = (Button) card.getChildAt(1);
        note = (TextView) card.getChildAt(2);
        account = (TextView) card.getChildAt(3);
        same("PLAY ON THIS PHONE", button.getText().toString(), "the button");
    }

    private static void collect() {
        if (page == null)
            return;
        shown.addAll(page.toasts);
        shown.add(note.getText().toString());
        shown.add(account.getText().toString());
        for (Map<String, String> held : Activity.preferences.values())
            shown.addAll(held.values());
    }

    private static Map<String, String> kept() {
        Map<String, String> held = Activity.preferences.get("xifo");
        return held == null ? new java.util.HashMap<String, String>() : held;
    }

    /* The last command that went to the phone's tools, its words joined. A password is kept aside and left out. */
    private static String sent() {
        String[] words = page.sent.get(page.sent.size() - 1);
        if (words[0].equals("account-add") || words[0].equals("account-password")) {
            same(3, words.length, "an account command is the command, the name and the password");
            ok(words[2].matches("[A-Za-z0-9]{16}"), "a password of 16 letters and numbers");
            passwords.add(words[2]);
            return words[0] + " " + words[1];
        }
        return String.join(" ", words);
    }

    private static String password() {
        return passwords.get(passwords.size() - 1);
    }

    private static AlertDialog question() {
        same(1, AlertDialog.open.size(), "one question is open");
        AlertDialog d = AlertDialog.open.get(0);
        shown.add(String.valueOf(d.title));
        shown.add(String.valueOf(d.message));
        return d;
    }

    /* The name box of "Your account on this phone". */
    private static EditText nameBox() {
        AlertDialog d = question();
        same("Your account on this phone", d.title.toString(), "the question");
        LinearLayout box = (LinearLayout) d.view;
        for (int i = 0; i < box.getChildCount(); i++)
            if (box.getChildAt(i) instanceof EditText)
                return (EditText) box.getChildAt(i);
        throw new AssertionError("no name box");
    }

    private static void handed(String login) {
        String[] got = Handed.take();
        ok(got != null, "a sign-in was handed to the Hub page's side");
        same(Arrays.asList("127.0.0.1", login, password(), KEY), Arrays.asList(got), "the sign-in");
        ok(Handed.take() == null, "once");
        Intent start = page.started.get(page.started.size() - 1);
        same(HubActivity.class, start.target, "the Hub page is asked to come forward");
        same(Intent.FLAG_ACTIVITY_CLEAR_TOP | Intent.FLAG_ACTIVITY_SINGLE_TOP, start.flags, "over these pages");
        ok(button.isEnabled() && button.alpha == 1f, "the button is free again");
    }

    private static void nothingHanded(int startedBefore) {
        ok(Handed.take() == null, "no sign-in was handed over");
        same(startedBefore, page.started.size(), "and the Hub page was not asked for");
    }

    private static String lastToast() {
        return page.toasts.isEmpty() ? "" : page.toasts.get(page.toasts.size() - 1);
    }

    // ----- the tests -----
    private static void aNewPlayer() {
        fresh();
        same(View.GONE, account.getVisibility(), "no account is named yet");
        same("Starts the game on this phone, in this world. No Wi-Fi needed.", note.getText().toString(), "the note");
        ok(button.isEnabled(), "the world runs: the button can be pressed");
        button.performClick();
        same(0, page.sent.size(), "nothing is sent before the player has named an account");
        EditText name = nameBox();
        same("player", name.getText().toString(), "a name is offered");
        ok(name.single, "one line");
        same("Play", question().yes.toString(), "the question's button");
        question().press(true);
        same("accounts", sent(), "the world is asked who has that name");
        ok(!button.isEnabled() && button.alpha < 1f, "the button waits meanwhile");
        same("One moment\u2026", note.getText().toString(), "and says so");
        button.performClick();
        account.performClick();
        same(1, page.sent.size(), "a press while it waits does nothing");
        same(0, AlertDialog.open.size(), "and opens nothing");
        page.answer(NOBODY, 0);
        same("account-add player", sent(), "nobody has it: the account is made, with a password of the app's making");
        same("player", kept().get(PlayHere.ACCOUNT), "the name is kept");
        ok(kept().get(PlayHere.READY) == null, "and is not this player's own before the world has made it");
        page.answer("{\"ok\":true,\"login\":\"player\"}", 0);
        handed("player");
        same("player", kept().get(PlayHere.READY), "now it is");
        same(0, page.toasts.size(), "nothing to say");
        same("Plays as player (tap to change)", account.getText().toString(), "the account's line");
        same(View.VISIBLE, account.getVisibility(), "is shown");

        // every time after: a new password for it, and nothing asked
        String first = password();
        button.performClick();
        same("account-password player", sent(), "the account gets a new password");
        ok(!first.equals(password()), "another one than last time");
        same(3, page.sent.size(), "and the world is not asked who has the name again");
        page.answer("{\"ok\": true, \"login\": \"player\"}", 0);
        handed("player");

        // the account was deleted under Players since: it is made again
        button.performClick();
        same("account-password player", sent(), "as before");
        String sentPassword = password();
        page.answer("{\"ok\": false, \"error\": \"There is no player account player.\"}", 1);
        same("account-add player", sent(), "the world has no such account any more: it is made again");
        same(sentPassword, password(), "with the password this press made");
        ok(kept().get(PlayHere.READY) == null, "not the player's own until the world has made it");
        page.answer("{\"ok\": true, \"login\": \"player\"}", 0);
        handed("player");
        same("player", kept().get(PlayHere.READY), "the player's own again");

        // the phone's tools fail: the page says what they said, and the game is not started
        int started = page.started.size();
        button.performClick();
        page.answer("Database: Can't connect to server on '127.0.0.1' (115)", 1);
        same("Database: Can't connect to server on '127.0.0.1' (115)", lastToast(), "the tools' own words");
        nothingHanded(started);
        button.performClick();
        page.refuse("RUN_COMMAND: allow-external-apps is not set");
        ok(lastToast().startsWith("Termux isn't taking commands from other apps yet."), "Termux's refusal, explained");
        nothingHanded(started);
        ok(button.isEnabled(), "the button is free again after a failure");
    }

    private static void anAccountThatWasThereBefore() {
        fresh();
        button.performClick();
        nameBox().setText(" Hurami ");
        question().press(true);
        same("accounts", sent(), "the world is asked who has that name");
        page.answer(PLAYERS, 0);
        AlertDialog d = question();
        same("Play as hurami?", d.title.toString(), "the account is a player's already: its owner is asked first");
        String said = d.message.toString();
        ok(said.contains("with 3 characters") && said.contains("new password every time")
                && said.contains("is refused after that, until you set one again under Players")
                && said.contains("Play on another world"), "what it means, and the other way: " + said);
        same(1, page.sent.size(), "nothing is done to the account meanwhile");
        d.press(false);
        same(0, kept().size(), "Cancel: nothing is kept");
        same(1, page.sent.size(), "and nothing was done to the account");
        same(View.GONE, account.getVisibility(), "no account is named");

        button.performClick();
        nameBox().setText("solo");
        question().press(true);
        page.answer(PLAYERS, 0);
        d = question();
        same("Play as Solo?", d.title.toString(), "the name as the world writes it");
        ok(d.message.toString().contains("with 1 character.\n"), "one character: " + d.message);
        same("Play as Solo", d.yes.toString(), "the button says what it does");
        d.press(true);
        same("Solo", kept().get(PlayHere.ACCOUNT), "the owner said yes: the name is kept");
        same("Solo", kept().get(PlayHere.READY), "as this player's own");
        same("account-password Solo", sent(), "and the game is started with a new password for it");
        for (String[] words : page.sent)
            ok(!words[0].equals("account-add"), "an account that is there is never made again");
        page.answer("{\"ok\": true, \"login\": \"Solo\"}", 0);
        handed("Solo");
        // and after that without the question
        button.performClick();
        same("account-password Solo", sent(), "the owner is asked once");
        same(0, AlertDialog.open.size(), "no question");
        page.answer("{\"ok\": true, \"login\": \"Solo\"}", 0);
        handed("Solo");
    }

    private static void aNameSomeoneElseHolds() {
        // a visitor of an open world, or a bot player: not in the players' list, and not this player's to take
        fresh();
        button.performClick();
        nameBox().setText("guest7");
        question().press(true);
        page.answer(PLAYERS, 0);
        same("account-add guest7", sent(), "not a player's: the app only ever tries to make it");
        page.answer("{\"ok\": false, \"error\": \"The account guest7 already exists.\"}", 1);
        ok(lastToast().startsWith("The name guest7 is taken in this world."), "taken: " + lastToast());
        nothingHanded(0);
        ok(kept().get(PlayHere.READY) == null, "it is not this player's");
        for (String[] words : page.sent)
            ok(!words[0].equals("account-password"), "and its password was never touched");
        // again: still only ever made
        button.performClick();
        same("account-add guest7", sent(), "a second press tries the same");
        page.answer("{\"ok\": false, \"error\": \"The account guest7 already exists.\"}", 1);
        nothingHanded(0);
    }

    private static void namesAndAnswersThatAreNotUsable() {
        fresh();
        for (String bad : new String[] {"ab", "", "has space", "seventeen_letters", "semi;colon", "\u00fcml\u00e4ut"}) {
            button.performClick();
            nameBox().setText(bad);
            question().press(true);
            same("An account name is 3 to 16 letters and numbers.", lastToast(), "refused: " + bad);
        }
        same(0, page.sent.size(), "nothing was sent for them");
        same(0, kept().size(), "and nothing kept");
        ok(page.keyboardHides > 0, "the keyboard is put away");
        // the list of accounts does not come
        String[] answers = {"", "{\"ok\": true}", "{\"ok\": true, \"accounts\": 3}", "not json"};
        for (String answer : answers) {
            button.performClick();
            question().press(true);
            page.answer(answer, 0);
            same("The phone's tools gave no list of accounts. Try again.", lastToast(), "no list: " + answer);
        }
        button.performClick();
        question().press(true);
        page.answer("", 1);
        same("The command failed (exit 1).", lastToast(), "the tools failed");
        button.performClick();
        question().press(true);
        page.answer("{\"ok\": false, \"error\": \"Database: down\"}", 1);
        same("Database: down", lastToast(), "the tools' own words");
        same(0, kept().size(), "no name is kept without the list");
        nothingHanded(0);
        ok(button.isEnabled(), "the button is free again");
        // Cancel
        button.performClick();
        question().press(false);
        same(6, page.sent.size(), "Cancel sends nothing");
    }

    private static void whenTheWorldIsNotReady() {
        fresh();
        page.state = "stopped";
        play.update();
        ok(!button.isEnabled() && button.alpha < 1f, "no world: the button is greyed out");
        ok(note.getText().toString().startsWith("Start the world, then play it on this phone."), "and says why");
        button.performClick();
        same("Start the world first.", lastToast(), "a press says so too");
        for (String state : new String[] {"partial", "", "starting"}) {
            page.state = state;
            play.update();
            ok(!button.isEnabled(), "not while the world is " + state);
        }
        page.state = "running";
        page.serverBusy = true;
        play.update();
        ok(!button.isEnabled(), "not while the world is being started or stopped");
        page.serverBusy = false;
        page.updating = true;
        play.update();
        ok(!button.isEnabled(), "not during an update");
        page.updating = false;
        play.update();
        ok(button.isEnabled(), "now");
        // the world has not shown its key: the game would have nothing to check the server by
        for (String key : new String[] {"", "SHA256:short", "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", KEY + "="}) {
            page.fingerprint = key;
            int refreshes = page.statusRefreshes;
            button.performClick();
            same("The world has not shown its key yet. Wait a moment, then press PLAY again.", lastToast(), key);
            same(refreshes + 1, page.statusRefreshes, "the status is asked for again");
        }
        same(0, page.sent.size(), "nothing was sent");
        same(0, AlertDialog.open.size(), "and nothing asked");
        // where the game has to get to
        page.fingerprint = KEY;
        play.zone = "127.0.0.1";
        page.addrModeNow = "auto";            // (changed in the app since the world started)
        play.update();
        same("Starts the game on this phone, in this world. No Wi-Fi needed.", note.getText().toString(),
                "the world runs at the phone's own address");
        play.zone = "192.168.1.20";
        page.addrModeNow = "local";           // (changed in the app since the world started)
        play.update();
        String said = note.getText().toString();
        ok(said.contains("for other players too, at 192.168.1.20, and the game here goes the same way")
                && said.contains("choose Only this phone under Players and restart the world"), said);
        play.zone = "";
        page.addrModeNow = "tailscale";
        play.update();
        ok(note.getText().toString().contains("for other players too, and the game here"), "no address known");
        page.addrModeNow = "local";
        play.update();
        ok(note.getText().toString().endsWith("No Wi-Fi needed."), "the setting, when the world gave no address");
    }

    private static void pageClosedWhileWaiting() {
        for (boolean finished : new boolean[] {true, false}) {
            fresh();
            button.performClick();
            nameBox().setText("solo");
            question().press(true);
            page.finished = finished;
            page.destroyed = !finished;
            page.answer(PLAYERS, 0);
            same(0, AlertDialog.open.size(), "a closed page cannot open an account dialog");
            same(1, page.sent.size(), "no further commands on a closed page");
            nothingHanded(0);

            fresh();
            button.performClick();
            question().press(true);
            page.answer(NOBODY, 0);
            page.finished = finished;
            page.destroyed = !finished;
            page.answer("{\"ok\":true,\"login\":\"player\"}", 0);
            nothingHanded(0);
        }
    }

    private static void failedHandoff() {
        fresh();
        Activity blocked = new Activity() {
            @Override
            public void startActivity(Intent intent) {
                throw new IllegalStateException("cannot launch from this activity");
            }
        };
        String error = LocalWorld.play(blocked, "127.0.0.1", "player", "abc12345", KEY);
        ok(error != null && !error.contains("abc12345"), "a failed launch explains how to retry");
        ok(Handed.take() == null, "no delayed sign-in on a later Hub resume");
    }

    private static void changingTheAccount() {
        fresh();
        button.performClick();
        question().press(true);
        page.answer(NOBODY, 0);
        same("account-add player", sent(), "the account is made");
        page.answer("{\"ok\": true}", 0);
        handed("player");
        int sent = page.sent.size();
        account.performClick();
        same("Save", question().yes.toString(), "the account's line opens the question, to save");
        same("player", nameBox().getText().toString(), "with the name in use");
        question().press(true);
        same(sent, page.sent.size(), "the same name again: nothing to ask the world");
        same("player", kept().get(PlayHere.READY), "and it stays the player's own");
        account.performClick();
        nameBox().setText("second");
        question().press(true);
        same("accounts", sent(), "another name: the world is asked who has it");
        page.answer(PLAYERS, 0);
        same("second", kept().get(PlayHere.ACCOUNT), "kept");
        ok(kept().get(PlayHere.READY) == null, "to be made at the next play");
        same("Plays as second (tap to change)", account.getText().toString(), "the line");
        same(sent + 1, page.sent.size(), "saving does not start the game");
        nothingHanded(1);
        button.performClick();
        same("account-add second", sent(), "the next play makes it");
        page.answer("{\"ok\": true}", 0);
        handed("second");
    }

    private static void importedAccountMissingAtPlay() {
        fresh();
        ok(play.beforeImport(), "safe to import");
        play.imported(true);
        button.performClick();
        nameBox().setText("Solo");
        question().press(true);
        page.answer(PLAYERS, 0);
        ok(question().message.toString().contains("with 1 character."), "show the original count");
        question().press(true);
        same("account-password Solo", sent(), "play an existing account");
        page.answer("{\"ok\":true}", 0);
        handed("Solo");

        // Reopen the page. A temporarily absent login must not silently become a blank one.
        card = new LinearLayout(page);
        play = new PlayHere(page, card);
        button = (Button) card.getChildAt(1);
        button.performClick();
        same("account-password Solo", sent(), "selected login survives restart");
        int before = page.sent.size();
        page.answer("{\"ok\":false,\"error\":\"There is no player account Solo.\"}", 1);
        same(before, page.sent.size(), "no silent account creation after importing a PC world");
        ok(button.isEnabled() && lastToast().contains("Players"), "return to the account picker");
        ok(!kept().containsKey(PlayHere.READY) && !kept().containsKey(PlayHere.ACCOUNT),
                "the missing login cannot be reused automatically");
        nothingHanded(1);
        button.performClick();
        same("", nameBox().getText().toString(), "do not offer a new default login");
        nameBox().setText("Solo");
        question().press(true);
        page.answer(NOBODY, 0);
        same("Create a new account?", question().title.toString(), "new account still needs confirmation");
        question().press(false);
        nothingHanded(1);
        button.performClick();
        nameBox().setText("solo");
        question().press(true);
        page.answer(PLAYERS, 0);
        same("Play as Solo?", question().title.toString(), "confirm recovery when the login returns");
        question().press(true);
        same("account-password Solo", sent(), "recovered login");
        page.answer("{\"ok\":true}", 0);
        handed("Solo");
    }

    private static void importingAnotherWorld() {
        fresh();
        button.performClick();
        nameBox().setText("Solo");
        question().press(true);
        page.answer(PLAYERS, 0);
        question().press(true);
        same("account-password Solo", sent(), "the first world's account");
        ok(!play.beforeImport(), "an outstanding sign-in cannot cross an import");
        page.answer("{\"ok\": true}", 0);
        handed("Solo");
        int before = page.sent.size();
        ok(play.beforeImport(), "start import");
        page.importing = true;
        play.update();
        ok(!button.isEnabled(), "PLAY waits while the tools are replacing the database");
        button.performClick();
        same(before, page.sent.size(), "no command to a half-loaded world");
        ok(!kept().containsKey(PlayHere.READY) && !kept().containsKey(PlayHere.ACCOUNT),
                "the old login and consent are gone before any callback");
        // An import can report a database update failure after loading the world.
        page.importing = false;
        play.update();
        same(View.GONE, account.getVisibility(), "the old world's name disappears");
        ok(!kept().containsKey(PlayHere.READY), "a login on another world grants no permission here");
        button.performClick();
        same(before, page.sent.size(), "no automatic password change after an import");
        same("", nameBox().getText().toString(), "no default new player over imported characters");
        nameBox().setText("Sool");
        question().press(true);
        page.answer(PLAYERS, 0);
        same("accounts", sent(), "a typo does not create an empty account");
        question().press(false);
        button.performClick();
        nameBox().setText("solo");
        question().press(true);
        page.answer(PLAYERS, 0);
        same("Play as Solo?", question().title.toString(), "even the same name must be confirmed again");
        same("accounts", sent(), "wait for the owner");
        question().press(true);
        same("account-password Solo", sent(), "use the existing login");
        page.answer("{\"ok\": true}", 0);
        handed("Solo");
        ok(play.beforeImport(), "a subsequent import starts");
        play.imported(true);
        button.performClick();
        nameBox().setText("NewOne");
        question().press(true);
        page.answer(PLAYERS, 0);
        question().press(true);
        same("account-add NewOne", sent(), "explicit new account still works");
        page.answer("{\"ok\": true}", 0);
        handed("NewOne");
        ok(play.beforeImport(), "import a world with no players");
        play.imported(false);
        button.performClick();
        same("player", nameBox().getText().toString(), "a world without players still offers the default");
        question().press(false);
    }

    private static void whichVersionsThePhoneBuilds() {
        fresh();
        play.channel("release", "v0.5.8");       // before the Updates card is there: nothing to set
        LinearLayout updates = new LinearLayout(page);
        play.addChannel(updates);
        same(1, page.switches.size(), "one switch");
        Switch newest = page.switches.get(0);
        TextView words = (TextView) updates.getChildAt(1);
        same("Follow the newest work (for testers)", newest.getText().toString(), "the switch");
        ok(!newest.isEnabled() && !newest.isChecked(), "nothing can be chosen before the phone has said what it follows");
        ok(words.getText().toString().startsWith("Off: the phone builds released versions"), "what it means");
        // phone tools from before there was a choice
        play.channel("", "abc1234");
        ok(newest.isChecked() && !newest.isEnabled(), "old phone tools: the newest work, and no choice");
        ok(words.getText().toString().contains("Update the phone tools (above)"), "with the way to get the choice");
        // this app's tools
        play.channel("release", "v0.5.8");
        ok(newest.isEnabled() && !newest.isChecked(), "released versions");
        ok(words.getText().toString().startsWith("Off: the phone builds released versions"), "the plain words");
        play.channel("dev", "abc1234");
        ok(newest.isEnabled() && newest.isChecked(), "the newest work");
        same(0, page.sent.size(), "showing what the phone follows sends nothing");
        // the owner switches
        ok(newest.toggle(), "a tap");
        same("update-channel release", sent(), "the phone is told");
        page.answer("{\"ok\":true,\"channel\":\"release\"}", 0);
        same(1, page.updateChecks, "and asked again what there is for it");
        play.channel("release", "abc1234");      // what that check answers on a phone that holds newer work
        ok(!newest.isChecked(), "off");
        same("This phone holds newer work (abc1234) than the newest released version. It keeps it, and moves to "
                + "released versions with the next release.", words.getText().toString(), "never backwards, and said");
        ok(newest.toggle(), "a tap");
        same("update-channel dev", sent(), "the phone is told");
        page.answer("{\"ok\":false,\"error\":\"release or dev\"}", 1);
        same("release or dev", lastToast(), "refused: the tools' words");
        ok(!newest.isChecked(), "and the switch is back where it was");
        same(2, page.sent.size(), "without telling the phone anything more");
        same(1, page.updateChecks, "or asking again");
    }

    /* Nothing a player can read ever holds a password the app made. */
    private static void passwordsAreNeverShown() {
        ok(passwords.size() >= 10, "passwords were made: " + passwords.size());
        ok(new java.util.HashSet<>(passwords).size() >= 8, "and they differ");
        collect();
        ok(shown.size() > 60, "and there was something to read: " + shown.size());
        for (String text : shown) {
            boolean clean = true;
            for (String password : passwords)
                clean &= !text.contains(password);
            ok(clean, "a password in: " + text);
        }
    }

    /* The stand-in page answers like the real one: the three methods PlayHere leans on are the page's own text. */
    private static void theStandInIsThePagesOwn(File real, File standIn) throws Exception {
        String theirs = new String(Files.readAllBytes(real.toPath()), StandardCharsets.UTF_8);
        String ours = new String(Files.readAllBytes(standIn.toPath()), StandardCharsets.UTF_8);
        for (String head : new String[] {"    static JSONObject json(Result r) {\n", "    static String problem(Result r) {\n",
                "    static String lastLines(String s, int n) {\n", "    static class Result {\n", "    interface Done {\n"}) {
            same(method(theirs, head), method(ours, head), "the page's own " + head.trim());
        }
        for (String member : new String[] {"    void ctl(final Done done, String... args) {\n", "    int dp(int v) {\n",
                "    TextView text(String s, int sp, int color, boolean bold) {\n",
                "    Button button(String label, boolean primary) {\n", "    EditText edit(String hint, int type) {\n",
                "    Switch switchView() {\n", "    AlertDialog.Builder dialog() {\n",
                "    AlertDialog styled(AlertDialog d) {\n", "    View space(int h) {\n", "    void toast(String s) {\n",
                "    void hideKeyboard() {\n", "    void refreshStatus() {\n", "    void checkUpdates() {\n",
                "    String state = \"\";\n", "    String fingerprint = \"\";\n", "    String addrModeNow = \"\";\n",
                "    boolean updating;\n", "    boolean serverBusy;\n"})
            ok(theirs.contains(member), "the page still has " + member.trim());
    }

    private static String method(String source, String head) {
        int from = source.indexOf(head);
        if (from < 0 || source.indexOf(head, from + 1) >= 0)
            throw new AssertionError("expected once: " + head.trim());
        int end = source.indexOf("\n    }\n", from);
        return source.substring(from, end);
    }

    public static void main(String[] args) throws Exception {
        Activity.main = Thread.currentThread();
        theStandInIsThePagesOwn(new File(args[0]), new File(args[1]));
        aNewPlayer();
        anAccountThatWasThereBefore();
        aNameSomeoneElseHolds();
        namesAndAnswersThatAreNotUsable();
        whenTheWorldIsNotReady();
        pageClosedWhileWaiting();
        failedHandoff();
        changingTheAccount();
        importingAnotherWorld();
        importedAccountMissingAtPlay();
        whichVersionsThePhoneBuilds();
        passwordsAreNeverShown();
        System.out.println("my world on this phone: " + checks + " checks pass");
    }
}
