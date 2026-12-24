package com.xiforever.game;

import java.io.BufferedReader;
import java.io.File;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.Reader;
import java.io.StringReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;

/*
 * The app's own logic, run on a PC against the stand-ins in fake_hub.py.
 * run_tests.py starts them and passes where they are:
 *   Tests <work folder> <door port> <door pin> <other door port> <files port>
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
        if (args.length > 5)
            real(new File(args[5]));
        System.out.println("android logic: " + checks + " checks pass");
    }
}
