package com.xiforever.game;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.Reader;
import java.io.StringReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/*
 * The app's own logic, run on a PC against the stand-ins in fake_hub.py.
 * run_tests.py starts them and passes where they are:
 *   Tests <work folder> <door port> <door pin> <other door port> <files port> <the app's add-ons>
 *         <a later app's add-ons> <the stand-in Ashita archive's commit> <what its files add up to>
 *         [the project's real list of game files]
 * Nothing here needs Android, a phone or the game.
 */
public final class Tests {
    private static int checks;

    private static void ok(boolean condition, String what) {
        checks++;
        if (!condition)
            throw new AssertionError(what);
    }

    private static void same(Object want, Object got, String what) {
        ok(want == null ? got == null : want.equals(got), what + ": wanted " + want + ", got " + got);
    }

    private interface Risky {
        void run() throws Exception;
    }

    private static void refused(String code, Risky r, String what) throws Exception {
        try {
            r.run();
        } catch (HubException e) {
            same(code, e.code, what);
            ok(!e.say().isEmpty(), what + " has a line to show");
            return;
        }
        throw new AssertionError(what + ": went through");
    }

    private static void fails(Risky r, String what) throws Exception {
        try {
            r.run();
        } catch (IOException | RuntimeException e) {
            checks++;
            return;
        }
        throw new AssertionError(what + ": went through");
    }

    private static List<String> lines(File f) throws IOException {
        return Files.readAllLines(f.toPath(), StandardCharsets.UTF_8);
    }

    // ----- Json -----
    private static void json() throws Exception {
        Map<String, Object> o = Json.object("{\"ok\":true,\"n\":-12,\"s\":\"a\\\"b\\u0041\\n\",\"l\":[1,2,{\"x\":null}],\"f\":1.5}");
        ok(Json.yes(o, "ok"), "true");
        same(-12L, o.get("n"), "whole number");
        same("a\"bA\n", Json.text(o, "s"), "escapes");
        same(3, Json.list(o.get("l")).size(), "array");
        ok(Json.map(Json.list(o.get("l")).get(2)).get("x") == Json.NULL, "null");
        same(1.5, o.get("f"), "fraction");
        same(-1L, Json.number(o, "f", 0, 9), "a fraction is not a whole number");
        same(-1L, Json.number(o, "n", 0, 9), "out of range");
        same(-1L, Json.number(o, "missing", 0, 9), "missing");
        same(null, Json.text(o, "n"), "not text");
        ok(!Json.yes(o, "n"), "not true");
        same(15047367995L, Json.object("{\"size\":15047367995}").get("size"), "a size past 32 bits");
        for (final String bad : new String[] {"", "{", "{\"a\":1,}", "{\"a\":1}x", "[1 2]", "{\"a\":01}", "{\"a\":\"\\q\"}",
                "{\"a\":\"\n\"}", "{a:1}", "{\"a\":1,\"a\":2}", "tru", "{\"a\":-}", "{\"a\":1.}", "\"open", "[1,2",
                "[[[[[[[[[[[[[[[[[[[[[[[[[[[[[[1]]]]]]]]]]]]]]]]]]]]]]]]]]]]]]"})
            fails(new Risky() {
                @Override
                public void run() throws Exception {
                    Json.parse(bad);
                }
            }, "malformed JSON " + bad);
        fails(new Risky() {
            @Override
            public void run() throws Exception {
                Json.object("[1]");
            }
        }, "an array where an object is expected");
        same("\"a\\\"b\\\\c\\u000a\"", Json.quote("a\"b\\c\n"), "quote");
    }

    // ----- Pin -----
    private static void pins(File work) throws Exception {
        int n = 0;
        for (String line : lines(new File(work, "pins.txt"))) {
            String[] part = line.split(" ");
            byte[] der = Files.readAllBytes(new File(work, part[0]).toPath());
            same(part[1], Pin.of(der), "pin of " + part[0]);
            ok(Pin.valid(part[1]), "valid pin");
            same(64, Pin.hex(part[1]).length(), "pin as hex");
            same(part[2], Pin.hex(part[1]), "pin hex of " + part[0]);
            final byte[] cut = java.util.Arrays.copyOf(der, der.length / 2);
            fails(new Risky() {
                @Override
                public void run() throws Exception {
                    Pin.of(cut);
                }
            }, "half a certificate");
            n++;
        }
        ok(n >= 2, "two kinds of key were checked");
        ok(!Pin.valid("SHA256:short") && !Pin.valid(null) && !Pin.valid("MD5:" + new String(new char[43]).replace('\0', 'A')),
                "malformed pins");
        fails(new Risky() {
            @Override
            public void run() throws Exception {
                Pin.of(new byte[0]);
            }
        }, "no certificate");
    }

    // ----- BackupCode -----
    private static void backup(File work) throws Exception {
        int n = 0;
        for (String line : lines(new File(work, "backup.txt"))) {
            String[] part = line.split(" ");
            String token = part[0], code = part[1];
            same(code, BackupCode.show(token), "code as the 3DS client makes it");
            same(token, BackupCode.read(code), "code read back");
            same(token, BackupCode.read(code.toLowerCase().replace("-", " ")), "typed in small letters with spaces");
            same(token, BackupCode.read("  " + BackupCode.QR_PREFIX + code.replace("-", "") + "\n"), "the QR text");
            same(token, BackupCode.read("xifohub:" + code), "the QR prefix in small letters");
            // one wrong letter anywhere is caught
            for (int i = 0; i < code.length(); i++) {
                char c = code.charAt(i);
                if (c == '-')
                    continue;
                char other = c == '7' ? '8' : '7';
                same(null, BackupCode.read(code.substring(0, i) + other + code.substring(i + 1)), "typing mistake at " + i);
            }
            same(null, BackupCode.read(code + "0"), "one character too many");
            same(null, BackupCode.read(code.substring(0, code.length() - 1)), "one character short");
            same(14, code.split("-").length, "14 groups");
            n++;
        }
        ok(n >= 20, "codes from the 3DS client's own code were compared");
        same(null, BackupCode.show("xyz"), "not a key");
        same(null, BackupCode.read(""), "empty");
        same(null, BackupCode.read(null), "nothing");
        same(null, BackupCode.read("!!!!"), "not a code");
    }

    // ----- HubApi against canned replies -----
    private static HubApi canned(final String reply) {
        return new HubApi(new HubApi.Transport() {
            @Override
            public String post(String path, String token, String body) {
                return reply;
            }
        }, "10.0.0.5", PIN);
    }

    private static final String PIN = "SHA256:AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";
    private static final String KEY = new String(new char[64]).replace('\0', 'a');
    private static final String CHAR = "{\"charid\":7,\"name\":\"Kupo\",\"mode\":0,\"dead\":false,\"job\":3,\"race\":5,\"face\":7,\"size\":1,\"nation\":2}";

    private static void api() throws Exception {
        same(1, canned("{\"ok\":true,\"characters\":[" + CHAR + "]}").list(KEY).size(), "a roster of one");
        same(0, canned("{\"ok\":true,\"characters\":[]}").list(KEY).size(), "an empty roster");
        String[] bad = {"", "{}", "{\"ok\":false}", "{\"ok\":true}", "{\"ok\":true,\"characters\":{}}",
                "{\"ok\":true,\"characters\":[1]}", "{\"ok\":true,\"characters\":[" + CHAR.replace("\"Kupo\"", "\"K\"") + "]}",
                "{\"ok\":true,\"characters\":[" + CHAR.replace("\"mode\":0", "\"mode\":5") + "]}",
                "{\"ok\":true,\"characters\":[" + CHAR.replace("\"charid\":7", "\"charid\":0") + "]}",
                "{\"ok\":true,\"characters\":[" + CHAR.replace("\"race\":5", "\"race\":9") + "]}",
                "{\"ok\":true,\"characters\":[" + CHAR.replace("\"name\":\"Kupo\",", "") + "]}",
                "{\"ok\":true,\"characters\":[" + CHAR + "]} trailing"};
        for (final String reply : bad)
            refused(reply.equals("{\"ok\":false}") || reply.equals("{}") ? HubException.REFUSED : HubException.REPLY, new Risky() {
                @Override
                public void run() throws Exception {
                    canned(reply).list(KEY);
                }
            }, "roster reply " + reply);
        StringBuilder many = new StringBuilder("{\"ok\":true,\"characters\":[");
        for (int i = 0; i < 17; i++)
            many.append(i > 0 ? "," : "").append(CHAR);
        final String seventeen = many.append("]}").toString();
        refused(HubException.REPLY, new Risky() {
            @Override
            public void run() throws Exception {
                canned(seventeen).list(KEY);
            }
        }, "a roster of 17");

        // registration
        same(KEY, canned("{\"ok\":true,\"token\":\"" + KEY + "\"}").register(), "a key");
        for (final String reply : new String[] {"{\"ok\":true,\"token\":\"abc\"}", "{\"ok\":true}",
                "{\"ok\":true,\"token\":\"" + KEY.toUpperCase() + "\"}"})
            refused(HubException.REPLY, new Risky() {
                @Override
                public void run() throws Exception {
                    canned(reply).register();
                }
            }, "registration reply " + reply);

        // a ticket must name this Hub and its key, and look like a ticket
        final String game = "{\"ok\":true,\"game\":{\"address\":\"10.0.0.5\",\"fingerprint\":\"" + PIN
                + "\",\"login\":\"abcdefgh12345678\",\"password\":\"ABCDEFGH12345678\"}}";
        HubApi.Ticket t = canned(game).play(KEY, 7);
        same("abcdefgh12345678", t.login, "login");
        same("ABCDEFGH12345678", t.password, "password");
        for (final String reply : new String[] {game.replace("10.0.0.5", "10.0.0.6"), game.replace("AAAA", "AAAB"),
                game.replace("abcdefgh12345678", "abcdefgh1234567"), game.replace("ABCDEFGH12345678", "ABCDEFGH1234567!"),
                game.replace("\"game\":", "\"gane\":"), "{\"ok\":true,\"game\":[]}"})
            refused(HubException.REPLY, new Risky() {
                @Override
                public void run() throws Exception {
                    canned(reply).play(KEY, 7);
                }
            }, "ticket reply " + reply);
        refused(HubException.REQUEST, new Risky() {
            @Override
            public void run() throws Exception {
                canned(game).play(KEY, 0);
            }
        }, "no character picked");

        // visits
        final String visit = "{\"ok\":true,\"visitId\":\"0123456789abcdef01234567\",\"state\":\"active\",\"charid\":9,\"name\":\"Hurami\",\"online\":false";
        HubApi.Visit v = canned(visit + "}").claim(KEY, "0123456789AB");
        same("active", v.state, "visit state");
        same(9L, v.charid, "visiting character");
        refused(HubException.REQUEST, new Risky() {
            @Override
            public void run() throws Exception {
                canned(visit + "}").claim(KEY, "0123456789ab");
            }
        }, "a code in small letters is cleaned before it is sent");
        same("0123456789AB", HubApi.cleanCode(" 0123-4567 89ab\n"), "a typed code cleaned");
        refused(HubException.REPLY, new Risky() {
            @Override
            public void run() throws Exception {
                canned(visit + "}").status(KEY, "ffffffffffffffffffffffff");
            }
        }, "another visit's answer");
        refused(HubException.REPLY, new Risky() {
            @Override
            public void run() throws Exception {
                canned(visit.replace("active", "asleep") + "}").status(KEY, "0123456789abcdef01234567");
            }
        }, "an unknown state");
        refused(HubException.REPLY, new Risky() {
            @Override
            public void run() throws Exception {
                canned(visit.replace("\"charid\":9", "\"charid\":0") + "}").status(KEY, "0123456789abcdef01234567");
            }
        }, "an active visit without a character");
        same("gone", canned(visit.replace("active", "gone").replace("Hurami", "") + "}").status(KEY,
                "0123456789abcdef01234567").state, "a finished visit may have no name");
        final HubApi.Visit known = v;
        final String guestGame = visit + ",\"game\":{\"address\":\"10.0.0.5\",\"fingerprint\":\"" + PIN
                + "\",\"login\":\"abcdefgh1234\",\"password\":\"ABCDEFGH12345678\"}}";
        same("abcdefgh1234", canned(guestGame).playVisit(KEY, known).login, "a visitor's login is 12 long");
        refused(HubException.REFUSED, new Risky() {
            @Override
            public void run() throws Exception {
                canned(guestGame.replace("\"online\":false", "\"online\":true")).playVisit(KEY, known);
            }
        }, "a visitor already in the game");
        refused(HubException.REFUSED, new Risky() {
            @Override
            public void run() throws Exception {
                canned(guestGame.replace("\"charid\":9", "\"charid\":10")).playVisit(KEY, known);
            }
        }, "another character than the one linked");
        refused(HubException.REPLY, new Risky() {
            @Override
            public void run() throws Exception {
                canned(guestGame.replace("abcdefgh1234", "abcdefgh12345678")).playVisit(KEY, known);
            }
        }, "a resident's login for a visitor");

        // what is sent for a new character
        HubApi.Character c = new HubApi.Character();
        c.name = "Kupo";
        c.mode = 0;
        c.job = 3;
        c.race = 5;
        c.face = 7;
        c.size = 1;
        c.nation = 2;
        String request = "0123456789abcdef0123456789abcdef";
        same("{\"requestId\":\"" + request + "\",\"name\":\"Kupo\",\"mode\":0,\"race\":5,\"face\":7,\"size\":1,\"job\":3,\"nation\":2}",
                HubApi.createBody(c, request), "a Normal character, as the 3DS client asks");
        c.mode = 6;
        c.option = true;
        ok(HubApi.createBody(c, request).endsWith("\"nation\":2,\"plus\":true}"), "Era+");
        c.mode = 4;
        same("{\"requestId\":\"" + request + "\",\"name\":\"Kupo\",\"mode\":4,\"perma\":true}", HubApi.createBody(c, request),
                "Randomized with permadeath");
        c.option = false;
        ok(HubApi.createBody(c, request).endsWith("\"perma\":false}"), "Randomized");
        c.mode = 1;
        c.option = true;
        same(null, HubApi.createBody(c, request), "an option on a mode that has none");
        c.option = false;
        c.mode = 5;
        same(null, HubApi.createBody(c, request), "no mode 5");
        c.mode = 0;
        c.name = "Ku";
        same(null, HubApi.createBody(c, request), "a short name");
        c.name = "Kupo1";
        same(null, HubApi.createBody(c, request), "a digit in the name");
        c.name = "Kupo";
        c.job = 7;
        same(null, HubApi.createBody(c, request), "a job that cannot start");
        c.job = 1;
        same(null, HubApi.createBody(c, "short"), "a malformed request id");

        // release numbers
        ok(HubApi.newer("v0.5.8", "v0.5.7") && HubApi.newer("v0.6.0", "v0.5.9") && HubApi.newer("v1.0.0", "v0.9.9"), "newer");
        ok(!HubApi.newer("v0.5.7", "v0.5.7") && !HubApi.newer("v0.5.6", "v0.5.7") && !HubApi.newer("v0.5.8", "test-12")
                && !HubApi.newer(null, "v0.5.7") && !HubApi.newer("v0.5.8-rc1", "v0.5.7"), "not newer");
        same("Era+", modeOf(6, true), "Era+ name");
        same("Randomized - Perma", modeOf(4, true), "Randomized perma name");
        same("Silver", modeOf(3, false), "Silver name");
        for (int mode : HubApi.MODES)
            ok(!HubApi.modeName(mode).isEmpty() && !HubApi.modeRules(mode, false).isEmpty(), "mode " + mode + " has a name and rules");
        same(null, HubHttp.refusal("{\"ok\":false,\"code\":\"bad code\"}"), "a refusal with a space");
        same("invalid_code", HubHttp.refusal("{\"ok\":false,\"code\":\"invalid_code\"}"), "the Hub's refusal");
        same(null, HubHttp.refusal("{\"ok\":false, \"code\":\"x\"}"), "only the compact form");
    }

    private static String modeOf(int mode, boolean option) {
        HubApi.Character c = new HubApi.Character();
        c.mode = mode;
        c.option = option;
        return c.modeName();
    }

    // ----- HubHttp and HubApi against the stand-in door -----
    private static void door(int port, final String pin, int otherPort) throws Exception {
        final HubHttp http = new HubHttp("127.0.0.1", port, pin);
        final HubApi hub = new HubApi(http);
        same("v0.5.7", hub.latest(), "the Hub's release");
        final String key = hub.register();
        ok(HubHttp.hex(key, 64), "a device key");
        same(0, hub.list(key).size(), "an empty roster");
        HubApi.Character draft = new HubApi.Character();
        draft.name = "kupo";
        draft.mode = 1;
        draft.job = 4;
        draft.race = 6;
        draft.face = 15;
        draft.size = 2;
        draft.nation = 2;
        final String request = "00112233445566778899aabbccddeeff";
        HubApi.Character made = hub.create(key, draft, request);
        same("Kupo", made.name, "the name as the Hub wrote it");
        same(1, made.mode, "Iron");
        same(made.id, hub.create(key, draft, request).id, "the same request makes the character once");
        same(1, hub.list(key).size(), "a roster of one");
        final HubApi.Character again = new HubApi.Character();
        again.name = "Kupo";
        again.mode = 0;
        refused("name_taken", new Risky() {
            @Override
            public void run() throws Exception {
                hub.create(key, again, "ffffffffffffffffffffffffffffffff");
            }
        }, "a name in use");
        HubApi.Character roll = new HubApi.Character();
        roll.name = "Mogmog";
        roll.mode = 4;
        roll.option = true;
        ok(hub.create(key, roll, "11111111111111111111111111111111").option, "Randomized with permadeath");
        HubApi.Character era = new HubApi.Character();
        era.name = "Shantotto";
        era.mode = 6;
        era.option = true;
        same("Era+", hub.create(key, era, "22222222222222222222222222222222").modeName(), "Era+");
        same(3, hub.list(key).size(), "a roster of three");
        HubApi.Ticket t = hub.play(key, made.id);
        same(16, t.login.length(), "a resident's login");
        refused("not_yours", new Risky() {
            @Override
            public void run() throws Exception {
                hub.play(key, 5);
            }
        }, "a character of someone else");
        refused("unknown_device", new Risky() {
            @Override
            public void run() throws Exception {
                hub.list(KEY);
            }
        }, "a key the Hub does not know");
        refused("invalid_code", new Risky() {
            @Override
            public void run() throws Exception {
                hub.claim(key, "FFFFFFFFFFFF");
            }
        }, "a wrong visit code");
        final HubApi.Visit visit = hub.claim(key, "0123456789AB");
        same("Hurami", visit.name, "the visiting character");
        refused("invalid_code", new Risky() {
            @Override
            public void run() throws Exception {
                hub.claim(key, "0123456789AB");
            }
        }, "a code used twice");
        same("active", hub.status(key, visit.id).state, "an active visit");
        same(12, hub.playVisit(key, visit).login.length(), "a visitor's login");
        same("left", hub.sendHome(key, visit.id).state, "sent home");
        refused(HubException.REFUSED, new Risky() {
            @Override
            public void run() throws Exception {
                hub.playVisit(key, visit);
            }
        }, "no ticket once it left");

        // requests this app must not send at all
        refused(HubException.REQUEST, new Risky() {
            @Override
            public void run() throws Exception {
                http.post("/3ds/v1/resident/list", "nope", "{}");
            }
        }, "a malformed key");
        refused(HubException.REQUEST, new Risky() {
            @Override
            public void run() throws Exception {
                http.post("/other/route", key, "{}");
            }
        }, "a route outside the door");
        refused(HubException.REQUEST, new Risky() {
            @Override
            public void run() throws Exception {
                http.post("/3ds/v1/device/register", key, "{}");
            }
        }, "a key where none belongs");
        refused(HubException.REQUEST, new Risky() {
            @Override
            public void run() throws Exception {
                http.post("/3ds/v1/resident/list", key, "");
            }
        }, "an empty body");
        refused("no_route", new Risky() {
            @Override
            public void run() throws Exception {
                http.post("/3ds/v1/nothing-here", key, "{\"visitId\":\"" + visit.id + "\"}");
            }
        }, "a route the door does not have");

        // another server on the Hub's address: nothing is sent to it
        refused(HubException.PIN, new Risky() {
            @Override
            public void run() throws Exception {
                new HubApi(new HubHttp("127.0.0.1", otherPort, pin)).register();
            }
        }, "a server with another key");
        refused(HubException.PIN, new Risky() {
            @Override
            public void run() throws Exception {
                new HubHttp("127.0.0.1", otherPort, pin).post("/3ds/v1/resident/list", key, "{}");
            }
        }, "a key is not shown to a server with another key");
        // nothing listening
        refused(HubException.UNREACHABLE, new Risky() {
            @Override
            public void run() throws Exception {
                new HubApi(new HubHttp("127.0.0.1", 9, pin)).register();
            }
        }, "nothing listening");
        fails(new Risky() {
            @Override
            public void run() {
                new HubHttp("bad host!", 1, pin);
            }
        }, "a malformed address");
        fails(new Risky() {
            @Override
            public void run() {
                new HubHttp("127.0.0.1", 1, "SHA256:short");
            }
        }, "a malformed pin");
    }

    // ----- GameFiles -----
    private static final class Watch implements GameFiles.Watcher {
        final List<String> said = new ArrayList<>();
        long done, total, calls, stopAfter = -1;

        @Override
        public void say(String line) {
            said.add(line);
        }

        @Override
        public void progress(long d, long t) {
            done = d;
            total = t;
            calls++;
        }

        @Override
        public boolean stop() {
            return stopAfter >= 0 && calls >= stopAfter;
        }
    }

    private static Map<String, String> expected(File work) throws IOException {
        Map<String, String> out = new HashMap<>();
        for (String line : lines(new File(work, "release-files.txt"))) {
            int cut = line.indexOf(' ');
            out.put(line.substring(cut + 1), line.substring(0, cut));
        }
        return out;
    }

    private static String sha(File f) throws Exception {
        java.security.MessageDigest d = java.security.MessageDigest.getInstance("SHA-256");
        StringBuilder b = new StringBuilder();
        for (byte x : d.digest(Files.readAllBytes(f.toPath())))
            b.append(String.format("%02x", x & 0xff));
        return b.toString();
    }

    private static void whole(File base, Map<String, String> want) throws Exception {
        for (Map.Entry<String, String> e : want.entrySet()) {
            File f = GameFiles.place(base, e.getKey());
            ok(f != null && f.isFile(), e.getKey() + " is in place");
            same(e.getValue(), sha(f), "contents of " + e.getKey());
        }
    }

    private static void files(File work, int port) throws Exception {
        final String origin = "http://127.0.0.1:" + port;
        Map<String, String> want = expected(work);
        ok(want.size() >= 40, "a release with files to fetch");

        // 1. a first install on a bad line: one bundle arrives damaged once, one connection drops twice
        File base = new File(work, "phone");
        ok(base.mkdirs(), "a phone folder");
        Watch w = new Watch();
        GameFiles.Manifest m = new GameFiles("http://127.0.0.1:" + port, "Hurami89/xi-forever-gamefiles", base, w).install();
        same("game-test", m.tag, "the release's tag");
        same("2026-12-03", m.build, "the game build in the list");
        whole(base, want);
        same("game-test", GameFiles.installedTag(base), "the marker");
        same("2026-12-03", GameFiles.installedBuild(new File(base, GameFiles.GAME_DIR)), "the build read from FFXiMain.dll");
        ok(w.total > 0 && w.done == w.total, "progress reached the end");
        ok(w.said.contains("Connection lost. Trying again...") && w.said.contains("That part did not arrive whole. Downloading it again..."),
                "the player was told about the bad line");
        ok(!new File(base, "downloads").exists(), "no downloads are left behind");
        ok(new File(base, GameFiles.VIEWER_DIR).isDirectory(), "the viewer folder is beside the game");
        same(0, GameFiles.wanted(m, base).size(), "nothing is wanted afterwards");

        // 2. again: the list only
        Watch again = new Watch();
        new GameFiles(origin, "Hurami89/xi-forever-gamefiles", base, again).install();
        same(0L, again.calls, "a complete game downloads nothing");

        // 3. one file lost: only its bundle comes down again
        String lost = null;
        for (GameFiles.Entry e : m.files)
            if (e.path.endsWith("/9.DAT"))
                lost = e.path;
        ok(lost != null && GameFiles.place(base, lost).delete(), "a file to lose");
        same(1, GameFiles.wanted(m, base).size(), "one bundle is wanted");
        new GameFiles(origin, "Hurami89/xi-forever-gamefiles", base, new Watch()).install();
        whole(base, want);

        // 4. stopped half way, then carried on
        File second = new File(work, "phone2");
        ok(second.mkdirs(), "a second phone folder");
        final Watch stopper = new Watch();
        stopper.stopAfter = 3;
        try {
            new GameFiles(origin, "Hurami89/xi-forever-gamefiles", second, stopper).install();
            throw new AssertionError("a stopped install went through");
        } catch (GameFiles.Stopped expectedStop) {
            checks++;
        }
        same(null, GameFiles.installedTag(second), "no marker for a stopped install");
        File part = null;
        File[] left = new File(second, "downloads").listFiles();
        for (File f : left == null ? new File[0] : left)
            if (f.getName().endsWith(".part"))
                part = f;
        ok(part != null && part.length() > 0, "the finished part of the download is kept");
        // run_tests.py checks that the next request for this bundle starts at this byte
        Files.write(new File(work, "resume.txt").toPath(),
                (part.getName().replace(".part", "") + " " + part.length()).getBytes(StandardCharsets.UTF_8));
        new GameFiles(origin, "Hurami89/xi-forever-gamefiles", second, new Watch()).install();
        whole(second, want);

        // 5. places and lists
        same(null, GameFiles.place(base, "other/file.dat"), "a part of the release the phone does not use");
        same(null, GameFiles.place(base, "ffxi/../escape"), "a path that climbs out");
        same(new File(new File(base, GameFiles.GAME_DIR), "ROM/0/0.DAT"), GameFiles.place(base, "ffxi/ROM/0/0.DAT"), "a game file's place");
        same(new File(new File(base, GameFiles.VIEWER_DIR), "viewer/com/app.dll"), GameFiles.place(base, "viewer/viewer/com/app.dll"), "a viewer file's place");
        String head = "{\"format\":1,\"tag\":\"t\",\"game_build\":[2026,12,3],\"bundles\":[{\"name\":\"gamefiles-01.zip\",\"size\":10,\"sha256\":\""
                + KEY + "\"}],\"files\":[";
        final String entry = "{\"path\":\"ffxi/a.dat\",\"size\":1,\"sha256\":\"" + KEY + "\",\"bundle\":\"gamefiles-01.zip\"}";
        same(1, GameFiles.read(new StringReader(head + entry + "]}")).files.size(), "a small list");
        String[] damaged = {head + "]}", head + entry + "," + entry + "]}", head + entry.replace("ffxi/a.dat", "ffxi/../a.dat") + "]}",
                head + entry.replace("ffxi/a.dat", "/etc/passwd") + "]}", head + entry.replace("ffxi/a.dat", "ffxi\\\\a.dat") + "]}",
                head + entry.replace("ffxi/a.dat", "ffxi/c:/a.dat") + "]}", head + entry.replace("gamefiles-01.zip\"}", "gamefiles-02.zip\"}") + "]}",
                head + entry.replace("\"size\":1", "\"size\":-1") + "]}", head.replace("\"format\":1", "\"format\":2") + entry + "]}",
                head.replace("\"tag\":\"t\"", "\"tag\":\"../t\"") + entry + "]}", head.replace("gamefiles-01.zip\",\"size\"", "../x.zip\",\"size\"") + entry + "]}",
                head + entry + "," + entry.replace("ffxi/a.dat", "ffxi/A.DAT") + "]}"};
        for (final String text : damaged)
            fails(new Risky() {
                @Override
                public void run() throws Exception {
                    GameFiles.read(new StringReader(text));
                }
            }, "a damaged list");
        same(null, GameFiles.installedBuild(new File(work, "nowhere")), "no game, no build");
        fails(new Risky() {
            @Override
            public void run() throws Exception {
                new GameFiles("https://github.com", "not a repo", new File("."), new Watch());
            }
        }, "a malformed repository");
    }

    /* The project's real list, when run_tests.py was given one: every path has a place on the phone. */
    // ----- Addons -----
    private static final String ZEROS = new String(new char[64]).replace('\0', '0');
    private static final String REPO = "AshitaXI/Ashita-v4beta";

    private static Addons.Source from(final File folder) {
        return new Addons.Source() {
            @Override
            public InputStream open(String name) throws IOException {
                return new FileInputStream(new File(folder, name));
            }
        };
    }

    private static String text(File f) throws IOException {
        return new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8);
    }

    private static void put(File f, String text) throws IOException {
        f.getParentFile().mkdirs();
        Files.write(f.toPath(), text.getBytes(StandardCharsets.UTF_8));
    }

    private static String sha(byte[] data) throws Exception {
        StringBuilder b = new StringBuilder();
        for (byte x : java.security.MessageDigest.getInstance("SHA-256").digest(data))
            b.append(String.format("%02x", x & 0xff));
        return b.toString();
    }

    /* The app's list of one add-on named `name`, with these files as path, size, SHA-256. */
    private static String listOf(String name, String... files) {
        StringBuilder all = new StringBuilder("{\"format\":1,\"addons\":[{\"name\":" + Json.quote(name)
                + ",\"start\":true,\"files\":[");
        for (int i = 0; i < files.length; i += 3)
            all.append(i > 0 ? "," : "").append("{\"path\":").append(Json.quote(files[i])).append(",\"size\":")
                    .append(files[i + 1]).append(",\"sha256\":\"").append(files[i + 2]).append("\"}");
        return all.append("]}]}").toString();
    }

    /*
     * An archive as GitHub would never send one, put where the stand-in host serves it as <repository> at
     * <commit>. Each entry is its whole name and its text. Returns what the files the app takes add up to, so
     * a refusal is the path's doing and not the count's.
     */
    private static String archive(File release, String repository, String commit, String... entries) throws Exception {
        Map<String, String> sums = new HashMap<>();
        File file = new File(release, repository + "-" + commit + ".zip");
        try (ZipOutputStream zip = new ZipOutputStream(new FileOutputStream(file))) {
            for (int i = 0; i < entries.length; i += 2) {
                byte[] data = entries[i + 1].getBytes(StandardCharsets.UTF_8);
                zip.putNextEntry(new ZipEntry(entries[i]));
                zip.write(data);
                zip.closeEntry();
                int cut = entries[i].indexOf('/');
                String rel = cut < 0 ? entries[i] : entries[i].substring(cut + 1);
                if (!rel.isEmpty() && Addons.taken(rel))
                    sums.put(rel, sha(data));
            }
        }
        return Addons.total(sums);
    }

    /* Whether anything under a folder is named so. */
    private static boolean holds(File folder, String name) {
        File[] inside = folder.listFiles();
        if (inside != null)
            for (File f : inside)
                if (f.getName().equals(name) || (f.isDirectory() && holds(f, name)))
                    return true;
        return false;
    }

    private static void said(String part, Risky r, String what) throws Exception {
        try {
            r.run();
        } catch (IOException e) {
            ok(String.valueOf(e.getMessage()).contains(part), what + ": said " + e.getMessage());
            return;
        }
        throw new AssertionError(what + ": went through");
    }

    private static void addons(final File work, int port, File packed, File later, final String ref,
            final String digest) throws Exception {
        final String origin = "http://127.0.0.1:" + port;
        Addons.retryPause = 20;

        // 1. the app's own list of add-ons, as apply.py packs them from the kit
        List<Addons.Pack> packs;
        try (Reader r = new BufferedReader(new InputStreamReader(new FileInputStream(new File(packed, Addons.INDEX)),
                StandardCharsets.UTF_8))) {
            packs = Addons.read(r);
        }
        List<String> starting = new ArrayList<>(), waiting = new ArrayList<>();
        int files = 0;
        for (Addons.Pack p : packs) {
            (p.start ? starting : waiting).add(p.name);
            ok(Addons.name(p.name) && HubHttp.hex(p.digest, 64), p.name + " is an add-on the game's host can list");
            boolean main = false;
            for (Addons.Entry e : p.files) {
                File f = new File(packed, p.name + "/" + e.path);
                ok(f.isFile() && f.length() == e.size, p.name + "/" + e.path + " is packed");
                main |= e.path.equalsIgnoreCase(p.name + ".lua");
                files++;
            }
            ok(main, p.name + " has its main file");
        }
        same(Arrays.asList("Gambits", "servermenu", "XITrove", "squadpass", "hcicons"), starting,
                "the add-ons that start with the game, in the order they load");
        same(Arrays.asList("squadexp", "squadtrade", "squadpanel", "autobox", "autora", "weather", "craftzilla"), waiting,
                "the add-ons that are there, switched off");
        ok(files >= 80, "their files: " + files);
        // a list that is not in order is not used
        same(1, Addons.read(new StringReader(listOf("a", "a.lua", "1", ZEROS))).size(), "a list in order");
        same(1, Addons.read(new StringReader(listOf("a", "icons/x.png", "0", ZEROS, "A.LUA", "1", ZEROS))).size(),
                "a main file in other capitals, and an empty file");
        String[] bad = {listOf("a", "b.lua", "1", ZEROS), listOf("libs", "libs.lua", "1", ZEROS),
                listOf("a b", "a b.lua", "1", ZEROS), listOf("../a", "a.lua", "1", ZEROS), listOf("", ".lua", "1", ZEROS),
                listOf("a", "a.lua", "1", ZEROS, "../b.lua", "1", ZEROS), listOf("a", "a.lua", "1", ZEROS, "x/../b.lua", "1", ZEROS),
                listOf("a", "a.lua", "1", ZEROS, ".hidden/b.lua", "1", ZEROS), listOf("a", "a.lua", "1", ZEROS, "/b.lua", "1", ZEROS),
                listOf("a", "a.lua", "1", ZEROS, "C:/b.lua", "1", ZEROS), listOf("a", "a.lua", "1", ZEROS, "x\\b.lua", "1", ZEROS),
                listOf("a", "a.lua", "1", ZEROS, "b.dll", "1", ZEROS), listOf("a", "a.lua", "1", ZEROS, "b.EXE", "1", ZEROS),
                listOf("a", "a.lua", "1", ZEROS, "A.lua", "1", ZEROS), listOf("a", "a.lua", "1", ZEROS, "xifo-packed.txt", "1", ZEROS),
                listOf("a", "a.lua", "-1", ZEROS), listOf("a", "a.lua", "99999999999", ZEROS), listOf("a", "a.lua", "1.5", ZEROS),
                listOf("a", "a.lua", "1", ZEROS.substring(1)), listOf("a", "a.lua", "1", ZEROS.replace('0', 'g')),
                listOf("a"), "[]", "{\"format\":2,\"addons\":[]}", "{\"format\":1}", "not a list",
                "{\"format\":1,\"addons\":[" + listOf("a", "a.lua", "1", ZEROS).substring(22, listOf("a", "a.lua", "1", ZEROS).length() - 2)
                        + "," + listOf("A", "A.lua", "1", ZEROS).substring(22)};
        for (final String list : bad)
            fails(new Risky() {
                @Override
                public void run() throws Exception {
                    Addons.read(new StringReader(list));
                }
            }, "a list out of order is refused: " + list);
        // an app without add-ons, or with a list it cannot read, has none
        ok(!new Addons(work, from(new File(work, "no-such-folder")), origin, REPO, ref, digest, 1).packed(), "no add-ons");
        put(new File(work, "addons-odd/index.json"), bad[0]);
        ok(!new Addons(work, from(new File(work, "addons-odd")), origin, REPO, ref, digest, 1).packed(), "none it can use");
        // what the app is told about Ashita's archive must be a repository, a commit and a count
        for (final String[] odd : new String[][] {{"AshitaXI", ref, digest}, {"AshitaXI/a b", ref, digest},
                {REPO, "main", digest}, {REPO, ref.substring(1), digest}, {REPO, ref, digest.substring(2)}, {REPO, ref, ""}})
            fails(new Risky() {
                @Override
                public void run() {
                    new Addons(work, from(work), origin, odd[0], odd[1], odd[2], 1);
                }
            }, "not a pinned archive: " + Arrays.toString(odd));

        // 2. a fresh phone: nothing is switched on, and the app's add-ons wait for Ashita's files
        final File base = new File(work, "addons-phone"), data = new File(base, "data"), ashita = new File(data, "ashita");
        final File cfg = new File(data, "addons.cfg"), modern = new File(data, "modern.cfg");
        final Addons a = new Addons(base, from(packed), origin, REPO, ref, digest, 1000);
        same("http://127.0.0.1:" + port + "/AshitaXI/Ashita-v4beta/zip/" + ref, a.archiveUrl(), "where Ashita's archive is");
        ok(a.packed() && !a.ready() && !a.playing(), "a fresh phone has no add-ons in play");
        same("not set up", a.state(), "and says so");
        said("Ashita's files are not on this phone yet.", new Risky() {
            @Override
            public void run() throws Exception {
                a.sync(2f);
            }
        }, "the app's add-ons are not put in before Ashita's files");
        ok(!data.exists() && a.list().isEmpty() && a.switches().names().isEmpty(), "and nothing is written");

        // 3. Ashita's files, over a line that drops once
        Watch w = new Watch();
        a.fetch(w);
        ok(a.ready() && a.playing(), "Ashita's files are in place");
        same("on", a.state(), "and add-ons are on");
        ok(w.said.contains("Connection lost. Trying again..."), "the player was told about the bad line: " + w.said);
        same(Arrays.asList("Downloading Ashita's files...", "Checking Ashita's files...", "Putting Ashita's files in place..."),
                Arrays.asList(w.said.get(0), w.said.get(w.said.size() - 2), w.said.get(w.said.size() - 1)), "what the player is told");
        ok(w.done > 1000 && w.total == w.done, "progress reached the end: " + w.done + " of " + w.total);
        for (String there : new String[] {"addons/libs/common.lua", "addons/libs/socket/http.lua", "addons/fps/fps.lua",
                "addons/tParty/tparty.lua", "addons/blucheck/data/spells.json", "addons/broken/readme.txt",
                "config/ashita/ashita.offsets.ini", "config/boot/example.ini", "LICENSE.md", "LICENSE - GPLv3.md",
                "LICENSE - LGPLv3.md"})
            ok(new File(ashita, there).isFile(), there + " is on the phone");
        for (String left : new String[] {"ssl.dll", "Ashita.dll", "Ashita-cli.exe", "Addons.dll", ".vscode", "plugins",
                "scripts", "README.md", "ashita.zip", "downloads"})
            ok(!holds(base, left), left + " is not put on the phone");
        ok(!cfg.exists(), "fetching Ashita's files alone switches nothing on");
        same(ref + " " + digest, lines(new File(ashita, "xifo-ashita.txt")).get(0), "what was fetched is written down");

        // 4. before the game starts: the app's own add-ons beside them, and every add-on in the game's own file
        a.sync(2f);
        for (Addons.Pack p : packs)
            for (Addons.Entry e : p.files)
                same(e.sha256, sha(new File(ashita, "addons/" + p.name + "/" + e.path)), p.name + "/" + e.path + " on the phone");
        List<String> kept = lines(cfg);
        ok(kept.get(0).startsWith("# Config > Addons:"), "the file starts as the game writes it");
        same(Arrays.asList("Gambits = on", "servermenu = on", "XITrove = on", "squadpass = on", "hcicons = on",
                "squadexp = off", "squadtrade = off", "squadpanel = off", "autobox = off", "autora = off", "weather = off",
                "craftzilla = off", "blucheck = off", "chatfix = off", "distance = off", "fps = off", "tParty = off"),
                kept.subList(1, kept.size()), "the app's own in the order they load, then Ashita's, all off");
        same("addon_scale=2\n", text(modern), "add-on windows start at a size for a phone");
        // a second time nothing is written again
        ok(cfg.setLastModified(1700000000000L) && new File(ashita, "addons/Gambits/xifo-packed.txt").setLastModified(1700000000000L)
                && modern.setLastModified(1700000000000L), "old dates");
        a.sync(3f);
        ok(cfg.lastModified() == 1700000000000L && modern.lastModified() == 1700000000000L
                && new File(ashita, "addons/Gambits/xifo-packed.txt").lastModified() == 1700000000000L,
                "nothing is written when everything is in place");
        same("addon_scale=2\n", text(modern), "and a size once set is the player's");
        // the game's own settings beside it stay as they are
        put(modern, "fps_divisor=1\nui_aspect=0\n");
        a.sync(1.75f);
        same("fps_divisor=1\nui_aspect=0\naddon_scale=1.75\n", text(modern), "the size is added to the game's own settings");
        put(modern, "fps_divisor=1\naddon_scale=3\nhide=0");
        a.sync(1f);
        same("fps_divisor=1\naddon_scale=3\nhide=0", text(modern), "and never changed once it is there");

        // 5. the player's choices stay
        Addons.Switches s = a.switches();
        ok(s.on("gambits") && s.on("GAMBITS") && !s.on("fps") && s.knows("FPS") && !s.knows("nothing"), "names in any capitals");
        s.set("Gambits", false);
        s.set("fps", true);
        a.keep(s);
        a.sync(2f);
        s = a.switches();
        ok(!s.on("Gambits") && s.on("fps") && s.on("servermenu"), "a later start keeps what the player switched");
        same("Gambits", s.names().get(0), "and the order they load in");
        // the file as a player or the game may leave it: other spacing and capitals, 1 for on, notes, lines that are none
        put(cfg, "# a note\r\nGambits = OFF\r\nservermenu=1\r\n  XITrove  =  On  \r\nnot a line\r\n = on\r\nhcicons = maybe\r\n#fps = on\r\n");
        s = a.switches();
        ok(!s.on("Gambits") && s.on("servermenu") && s.on("xitrove") && !s.on("hcicons") && s.knows("hcicons")
                && !s.knows("fps") && !s.knows("not a line"), "the game's own file is read as the game reads it");
        same(Arrays.asList("Gambits", "servermenu", "XITrove", "hcicons"), s.names(), "in its order");
        a.sync(2f);
        s = a.switches();
        ok(s.knows("squadpass") && !s.on("squadpass") && s.knows("fps") && !s.on("fps") && s.on("servermenu"),
                "an add-on whose line was taken out is known again, and off: it is switched on only once");

        // 6. a later app: its add-ons take the older ones' place, and what an add-on keeps in its folder stays
        put(new File(ashita, "addons/Gambits/kept-by-the-add-on.txt"), "its own");
        new Addons(base, from(later), origin, REPO, ref, digest, 1000).sync(2f);
        ok(text(new File(ashita, "addons/squadpass/squadpass.lua")).endsWith("-- a later version\n"), "a changed add-on is the new one");
        ok(new File(ashita, "addons/Gambits/later.lua").isFile() && !new File(ashita, "addons/Gambits/README.md").exists(),
                "a new file is there and one the later app dropped is gone");
        ok(new File(ashita, "addons/Gambits/kept-by-the-add-on.txt").isFile(), "the add-on's own file stays");
        ok(!a.switches().on("Gambits") && a.switches().on("servermenu"), "and the switches are the player's");
        a.sync(2f);                                        // and back
        ok(!new File(ashita, "addons/Gambits/later.lua").exists() && new File(ashita, "addons/Gambits/README.md").isFile()
                && !text(new File(ashita, "addons/squadpass/squadpass.lua")).contains("a later version"), "this app's again");
        // a file changed on the phone is put right; a damaged copy inside the app is not put on the phone
        File pass = new File(ashita, "addons/squadpass/squadpass.lua");
        final String good = sha(pass);
        put(pass, "broken");
        a.sync(2f);
        same(good, sha(pass), "a file that is not the packed one is replaced");
        final File hurt = new File(work, "addon-assets-hurt");
        for (Addons.Pack p : packs)
            for (Addons.Entry e : p.files) {
                File to = new File(hurt, p.name + "/" + e.path);
                to.getParentFile().mkdirs();
                Files.copy(new File(packed, p.name + "/" + e.path).toPath(), to.toPath());
            }
        Files.copy(new File(packed, Addons.INDEX).toPath(), new File(hurt, Addons.INDEX).toPath());
        byte[] changed = Files.readAllBytes(new File(hurt, "squadpass/squadpass.lua").toPath());
        changed[changed.length / 2] ^= 1;
        Files.write(new File(hurt, "squadpass/squadpass.lua").toPath(), changed);
        ok(new File(ashita, "addons/squadpass/xifo-packed.txt").delete(), "as if it had never been put in");
        said("damaged", new Risky() {
            @Override
            public void run() throws Exception {
                new Addons(base, from(hurt), origin, REPO, ref, digest, 1000).sync(2f);
            }
        }, "a damaged add-on inside the app is not used");
        same(good, sha(pass), "and the one on the phone is left as it was");
        ok(!holds(base, "squadpass.lua.xifo-part"), "with nothing half written beside it");
        a.sync(2f);

        // 7. what the page lists
        put(new File(ashita, "addons/mine/Mine.lua"), "addon.name = 'mine'\naddon.version = \"0.1\"\naddon.desc = 'It\\'s mine, \"all\" of it.'\n");
        put(new File(ashita, "addons/bad name/bad name.lua"), "addon.desc = 'never listed'\n");
        put(new File(ashita, "addons/empty/readme.txt"), "no main file");
        List<Addons.Info> all = a.list();
        Map<String, Addons.Info> by = new HashMap<>();
        List<String> order = new ArrayList<>();
        for (Addons.Info i : all) {
            ok(by.put(i.name, i) == null, i.name + " is listed once");
            order.add(i.name);
        }
        same(Arrays.asList("Gambits", "servermenu", "XITrove", "squadpass", "hcicons", "squadexp", "squadtrade", "squadpanel",
                "autobox", "autora", "weather", "craftzilla", "blucheck", "chatfix", "distance", "fps", "mine", "tParty"), order,
                "the app's own first, then the rest by name");
        for (int i = 0; i < 12; i++) {
            same(Addons.OWN, all.get(i).origin, order.get(i) + " is XI: Forever Offline's");
            ok(!all.get(i).version.isEmpty() && all.get(i).about.length() > 20 && all.get(i).warning == null,
                    order.get(i) + " says what it is: " + all.get(i).version + ", " + all.get(i).about);
        }
        ok(by.get("servermenu").about.startsWith("The XI: Forever Offline menu"), "the Squads menu's own words, far into its file");
        same("Squad mates' names, jobs and EXP bars in a small movable, resizable box.", by.get("squadexp").about,
                "a description with a quoted mark in it");
        same(Addons.ASHITA, by.get("fps").origin, "fps is Ashita's");
        same("1.1", by.get("fps").version, "its version");
        same("atom0s", by.get("fps").author, "its author");
        same("Displays the current game FPS on screen.", by.get("fps").about, "what it does");
        same(Addons.ASHITA, by.get("tParty").origin, "an add-on whose main file is in other capitals");
        ok(by.get("chatfix").warning != null && by.get("chatfix").warning.startsWith("Do not use here."), "chatfix is warned about");
        same(Addons.YOURS, by.get("mine").origin, "one the player put there");
        same("It's mine, \"all\" of it.", by.get("mine").about, "its own words");
        same("", Addons.field("addon.desc = 'never closed\nnext line'", "desc"), "a description that does not end");
        same("", Addons.field("addon.name = 'x'", "desc"), "none at all");
        same("a b", Addons.field("addon.desc=\"a\\tb\"", "desc"), "no tabs or line ends in a line of the page");

        // 8. the one switch for all of them
        ok(a.off(true) && a.off() && !a.playing() && a.ready(), "all off");
        same("off", a.state(), "and says so");
        ok(a.off(true) && a.off(false) && !a.off() && a.playing() && a.off(false), "and on again");

        // 9. the size of add-on windows for a screen
        same(2f, Addons.scaleFor(1080, 2400, 2.625f), "a Pixel 8");
        same(2f, Addons.scaleFor(2400, 1080, 2.625f), "held either way");
        same(1.5f, Addons.scaleFor(720, 1600, 2f), "a smaller phone");
        same(1.5f, Addons.scaleFor(1600, 2560, 2f), "a tablet");
        same(2f, Addons.scaleFor(1440, 3200, 3.5f), "a phone with more pixels than the game draws");
        same(1f, Addons.scaleFor(412, 915, 1f), "never under 1");
        same(3f, Addons.scaleFor(4000, 2000, 8f), "never over 3");
        same(1f, Addons.scaleFor(0, 0, 0f), "a screen that says nothing");

        // 10. Ashita's files a second time: the player's own settings stay, an add-on is put right
        put(new File(ashita, "config/ashita/ashita.offsets.ini"), "the player's own");
        put(new File(ashita, "addons/fps/fps.lua"), "changed");
        ok(new File(ashita, "xifo-ashita.txt").delete() && !a.ready(), "as if they had to be fetched again");
        a.fetch(new Watch());
        same("the player's own", text(new File(ashita, "config/ashita/ashita.offsets.ini")), "a settings file that is there stays");
        ok(text(new File(ashita, "addons/fps/fps.lua")).contains("Displays the current game FPS"), "an add-on is Ashita's again");
        ok(a.ready() && !a.switches().on("Gambits") && a.switches().on("servermenu"), "and the switches are untouched");

        // 11. archives that are not what the app expects: nothing of them reaches the phone
        final File release = new File(work, "release");
        final File other = new File(work, "addons-phone-2");
        final Addons wrong = new Addons(other, from(packed), origin, REPO, ref, ZEROS, 1000);
        said("not the ones this app was made for", new Risky() {
            @Override
            public void run() throws Exception {
                wrong.fetch(new Watch());
            }
        }, "files that add up to something else are not used");
        ok(!wrong.ready() && !new File(other, "data").exists() && !new File(other, "downloads").exists(),
                "and nothing of them is kept");
        String[][] evil = {
                {"Back", "T/addons/a/a.lua", "x", "T/addons/b\\..\\..\\c.lua", "x"},
                {"Tops", "T/addons/a/a.lua", "x", "U/addons/b/b.lua", "x"},
                {"Loose", "loose.lua", "x", "T/addons/a/a.lua", "x"},
                {"Root", "/T/addons/a/a.lua", "x"},
                {"Drive", "T/addons/C:/a.lua", "x"},
                {"Dots", "T/addons/a /a.lua", "x"},
                {"None", "T/plugins/x.dll", "x", "T/README.md", "x"}};
        for (final String[] e : evil) {
            final String commit = ref.substring(0, 39) + "f";
            final String sum = archive(release, e[0], commit, Arrays.copyOfRange(e, 1, e.length));
            said("did not arrive as expected", new Risky() {
                @Override
                public void run() throws Exception {
                    new Addons(other, from(packed), origin, "AshitaXI/" + e[0], commit, sum, 1000).fetch(new Watch());
                }
            }, "an archive that is not laid out as GitHub's: " + e[0]);
            ok(!new File(other, "data").exists() && !new File(other, "downloads").exists(), e[0] + " leaves nothing behind");
        }
        // names that would climb out of the folder are simply not taken
        final String climb = archive(release, "Climb", ref, "T/", "", "T/addons/a/a.lua", "addon.desc = 'fine'",
                "T/addons/../../../../escaped.lua", "x", "T/addons/a/../../../escaped2.lua", "x", "T/config/.ssh/id", "x");
        Addons climbed = new Addons(other, from(packed), origin, "AshitaXI/Climb", ref, climb, 1000);
        climbed.fetch(new Watch());
        ok(new File(other, "data/ashita/addons/a/a.lua").isFile() && !holds(work, "escaped.lua") && !holds(work, "escaped2.lua")
                && !holds(work, ".ssh"), "only what sits in the archive's own add-on and settings folders is written");
        ok(!climbed.ready(), "and without Ashita's libraries the add-ons are not ready");
        // an add-on in Ashita's archive by the name of one the app carries: the app's own is the one on the phone
        final File third = new File(work, "addons-phone-3");
        final String same = archive(release, "Same", ref, "T/addons/libs/common.lua", "return {}", "T/addons/fps/fps.lua",
                "addon.desc = 'fps'", "T/addons/gambits/gambits.lua", "addon.desc = 'another Gambits'", "T/addons/Gambits/extra.lua", "x",
                "T/addons/XITROVE/XITrove.lua", "addon.desc = 'another Trove'");
        Addons mixed = new Addons(third, from(packed), origin, "AshitaXI/Same", ref, same, 1000);
        mixed.fetch(new Watch());
        ok(mixed.ready() && new File(third, "data/ashita/addons/fps/fps.lua").isFile() && !holds(third, "gambits.lua")
                && !holds(third, "extra.lua") && !holds(third, "XITROVE"), "Ashita's add-on of the same name is not put on the phone");
        mixed.sync(2f);
        for (Addons.Info i : mixed.list())
            if (i.name.equalsIgnoreCase("Gambits") || i.name.equalsIgnoreCase("XITrove")) {
                same(Addons.OWN, i.origin, i.name + " on the phone is the app's own");
                ok(!i.about.startsWith("another"), "with its own words: " + i.about);
            }
        ok(mixed.switches().on("Gambits") && mixed.switches().on("XITrove") && !mixed.switches().on("fps"), "and it starts with the game");
        // something that is no archive at all, after a few tries
        Files.write(new File(release, "Page-" + ref + ".zip").toPath(), "<html>Not found</html>".getBytes(StandardCharsets.UTF_8));
        final Watch tries = new Watch();
        said("could not be downloaded", new Risky() {
            @Override
            public void run() throws Exception {
                new Addons(other, from(packed), origin, "AshitaXI/Page", ref, digest, 1000).fetch(tries);
            }
        }, "a web page in the archive's place");
        same(3, java.util.Collections.frequency(tries.said, "Connection lost. Trying again..."), "tried four times");
        said("could not be downloaded", new Risky() {
            @Override
            public void run() throws Exception {
                new Addons(other, from(packed), origin, "AshitaXI/Missing", ref, digest, 1000).fetch(new Watch());
            }
        }, "an archive that is not there");
        said("Not a secure address", new Risky() {
            @Override
            public void run() throws Exception {
                new Addons(other, from(packed), "http://codeload.example.com", REPO, ref, digest, 1000).fetch(new Watch());
            }
        }, "an address that is not secure is not asked");
        final Watch halted = new Watch();
        halted.stopAfter = 0;
        try {
            new Addons(other, from(packed), origin, REPO, ref, digest, 1000).fetch(halted);
            throw new AssertionError("a stopped fetch went through");
        } catch (GameFiles.Stopped e) {
            checks++;
        }
        ok(!new File(other, "downloads").exists(), "a stopped fetch leaves no download behind");
    }

    private static void real(File list) throws Exception {
        GameFiles.Manifest m;
        try (Reader r = new BufferedReader(new InputStreamReader(Files.newInputStream(list.toPath()), StandardCharsets.UTF_8))) {
            m = GameFiles.read(r);
        }
        File base = new File("/phone");
        long bytes = 0;
        int game = 0, viewer = 0;
        for (GameFiles.Entry e : m.files) {
            File f = GameFiles.place(base, e.path);
            ok(f != null, e.path + " has a place");
            if (f.getPath().contains(GameFiles.GAME_DIR))
                game++;
            else
                viewer++;
            bytes += e.size;
        }
        ok(m.build != null && game > 1000 && viewer > 10, "the real list has a game and a viewer");
        System.out.println("real list: " + m.tag + ", game build " + m.build + ", " + m.files.size() + " files, "
                + m.bundles.size() + " bundles, " + bytes / (1 << 20) + " MiB");
    }

    public static void main(String[] args) throws Exception {
        File work = new File(args[0]);
        json();
        pins(work);
        backup(work);
        api();
        door(Integer.parseInt(args[1]), args[2], Integer.parseInt(args[3]));
        files(work, Integer.parseInt(args[4]));
        addons(work, Integer.parseInt(args[4]), new File(args[5]), new File(args[6]), args[7], args[8]);
        if (args.length > 9)
            real(new File(args[9]));
        System.out.println("android logic: " + checks + " checks pass");
    }
}
