package com.xiforever.game;

import java.io.IOException;
import java.util.ArrayList;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/*
 * What a handheld asks the Hub, as the New 3DS client does (3ds/game/
 * fox_core.c): link this device, list and make its characters, bring a PC
 * character over with a code, and get a one-time game sign-in. Every reply
 * is checked field by field, so a damaged or unexpected answer is refused
 * and never half-used.
 */
final class HubApi {
    static final int[] MODES = {0, 1, 2, 3, 4, 6};
    private static final String[] MODE_NAMES = {"Normal", "Iron", "Steel", "Silver", "Randomized", "", "Era"};
    private static final String[] MODE_RULES = {"Standard Hub rules and progression.",
            "Hardcore. No auction house or trade.", "Hardcore. A knock-out resets your current job to level 1.",
            "Hardcore. Permadeath: deleted 7 days after a knock-out.", "The Hub rolls your look, home and job.", "",
            "Era rules. Normal deaths, limited trade."};
    static final String[] JOBS = {"Warrior", "Monk", "White Mage", "Black Mage", "Red Mage", "Thief"};
    static final String[] RACES = {"Hume (male)", "Hume (female)", "Elvaan (male)", "Elvaan (female)",
            "Tarutaru (male)", "Tarutaru (female)", "Mithra", "Galka"};
    static final String[] NATIONS = {"San d'Oria", "Bastok", "Windurst"};
    static final String[] SIZES = {"Small", "Medium", "Large"};
    private static final String[] ALL_JOBS = {"", "WAR", "MNK", "WHM", "BLM", "RDM", "THF", "PLD", "DRK", "BST",
            "BRD", "RNG", "SAM", "NIN", "DRG", "SMN", "BLU", "COR", "PUP", "DNC", "SCH", "GEO", "RUN"};

    static final class Character {
        long id;
        String name = "";
        int mode, job = 1, race = 1, face, size, nation;
        boolean option, dead;

        String modeName() {
            if (mode == 4 && option)
                return "Randomized - Perma";
            if (mode == 6 && option)
                return "Era+";
            return mode >= 0 && mode < MODE_NAMES.length ? MODE_NAMES[mode] : "";
        }

        String jobName() {
            return job > 0 && job < ALL_JOBS.length ? ALL_JOBS[job] : "";
        }
    }

    static final class Visit {
        String id, state, name;
        long charid;
        boolean online;
    }

    static final class Ticket {
        String login, password;
    }

    interface Transport {
        String post(String path, String token, String body) throws HubException;
    }

    private static final String ROUTE = "/3ds/v1/";
    private final Transport http;
    private final String host, pin;

    HubApi(final HubHttp http) {
        this(new Transport() {
            @Override
            public String post(String path, String token, String body) throws HubException {
                return http.post(path, token, body);
            }
        }, http.host(), http.pin());
    }

    HubApi(Transport http, String host, String pin) {
        this.http = http;
        this.host = host;
        this.pin = pin;
    }

    static String modeName(int mode) {
        return mode >= 0 && mode < MODE_NAMES.length ? MODE_NAMES[mode] : "";
    }

    static String modeRules(int mode, boolean option) {
        if (mode == 4 && option)
            return MODE_RULES[3].substring("Hardcore. ".length());
        return mode >= 0 && mode < MODE_RULES.length ? MODE_RULES[mode] : "";
    }

    static boolean validName(String name) {
        return name != null && name.matches("[A-Za-z]{3,15}");
    }

    static boolean validMode(int mode) {
        return mode >= 0 && mode <= 6 && mode != 5;
    }

    static boolean validCode(String code) {
        return code != null && code.matches("[0-9A-F]{12}");
    }

    /* A visit code as people type it: spaces, dashes and small letters are fine. */
    static String cleanCode(String typed) {
        return typed == null ? "" : typed.replaceAll("[\\s-]", "").toUpperCase(Locale.ROOT);
    }

    private static boolean choices(Character c) {
        return c.job >= 1 && c.job <= 6 && c.race >= 1 && c.race <= 8 && c.face >= 0 && c.face <= 15 && c.size >= 0
                && c.size <= 2 && c.nation >= 0 && c.nation <= 2;
    }

    private Map<String, Object> ask(String route, String token, String body) throws HubException {
        String reply = http.post(ROUTE + route, token, body);
        Map<String, Object> o;
        try {
            o = Json.object(reply);
        } catch (IOException e) {
            throw new HubException(HubException.REPLY, e);
        }
        if (!Json.yes(o, "ok"))
            throw new HubException(HubException.REFUSED);
        return o;
    }

    private static Character character(Map<String, Object> o) throws HubException {
        Character c = new Character();
        c.id = Json.number(o, "charid", 1, 2147483647L);
        c.name = Json.text(o, "name");
        c.mode = (int) Json.number(o, "mode", 0, 6);
        c.option = (c.mode == 4 && Json.yes(o, "perma")) || (c.mode == 6 && Json.yes(o, "plus"));
        c.dead = Json.yes(o, "dead");
        c.job = (int) Json.number(o, "job", 1, 255);
        c.race = (int) Json.number(o, "race", 1, 8);
        c.face = (int) Json.number(o, "face", 0, 15);
        c.size = (int) Json.number(o, "size", 0, 2);
        c.nation = (int) Json.number(o, "nation", 0, 2);
        if (c.id < 1 || !validName(c.name) || !validMode(c.mode) || c.job < 1 || c.race < 1 || c.face < 0
                || c.size < 0 || c.nation < 0)
            throw new HubException(HubException.REPLY);
        return c;
    }

    /* Links this device. Returns its private key: 64 hex digits. */
    String register() throws HubException {
        String token = Json.text(ask("device/register", null, "{}"), "token");
        if (!HubHttp.hex(token, 64))
            throw new HubException(HubException.REPLY);
        return token;
    }

    List<Character> list(String token) throws HubException {
        List<Object> rows = Json.list(ask("resident/list", token, "{}").get("characters"));
        if (rows == null || rows.size() > 16)
            throw new HubException(HubException.REPLY);
        List<Character> out = new ArrayList<>();
        for (Object row : rows) {
            Map<String, Object> o = Json.map(row);
            if (o == null)
                throw new HubException(HubException.REPLY);
            out.add(character(o));
        }
        return out;
    }

    /* The body of a create request, or null when the draft is not one the Hub takes. */
    static String createBody(Character c, String requestId) {
        if (!HubHttp.hex(requestId, 32) || !validName(c.name) || !validMode(c.mode)
                || (c.mode != 4 && !choices(c)) || (c.option && c.mode != 4 && c.mode != 6))
            return null;
        String fields = c.mode == 4 ? "\"perma\":" + c.option
                : "\"race\":" + c.race + ",\"face\":" + c.face + ",\"size\":" + c.size + ",\"job\":" + c.job
                        + ",\"nation\":" + c.nation + (c.option ? ",\"plus\":true" : "");
        return "{\"requestId\":\"" + requestId + "\",\"name\":\"" + c.name + "\",\"mode\":" + c.mode + "," + fields
                + "}";
    }

    /*
     * Makes a character on the Hub. The same requestId may be sent again
     * after a lost answer: the Hub makes the character once.
     */
    Character create(String token, Character draft, String requestId) throws HubException {
        String body = createBody(draft, requestId);
        if (body == null)
            throw new HubException(HubException.REQUEST);
        Map<String, Object> o = Json.map(ask("resident/create", token, body).get("character"));
        if (o == null)
            throw new HubException(HubException.REPLY);
        Character made = character(o);
        if (made.mode != draft.mode || made.option != draft.option || !made.name.equalsIgnoreCase(draft.name))
            throw new HubException(HubException.REPLY);
        return made;
    }

    private static Visit visit(Map<String, Object> o, String expect) throws HubException {
        Visit v = new Visit();
        v.id = Json.text(o, "visitId");
        v.state = Json.text(o, "state");
        v.name = Json.text(o, "name");
        v.charid = Json.number(o, "charid", 0, 2147483647L);
        v.online = Json.yes(o, "online");
        if (!HubHttp.hex(v.id, 24) || (expect != null && !expect.equals(v.id)) || v.state == null
                || !(v.state.equals("active") || v.state.equals("gone") || v.state.equals("left")) || v.charid < 0
                || v.name == null)
            throw new HubException(HubException.REPLY);
        if (v.state.equals("active") && (v.charid == 0 || !validName(v.name)))
            throw new HubException(HubException.REPLY);
        return v;
    }

    /* Takes the 12-character code the PC launcher shows for a character visiting the Hub. */
    Visit claim(String token, String code) throws HubException {
        if (!validCode(code))
            throw new HubException(HubException.REQUEST);
        return visit(ask("visit/claim", token, "{\"code\":\"" + code + "\"}"), null);
    }

    private Map<String, Object> trip(String token, String route, String visitId) throws HubException {
        if (!HubHttp.hex(visitId, 24))
            throw new HubException(HubException.REQUEST);
        return ask(route, token, "{\"visitId\":\"" + visitId + "\"}");
    }

    Visit status(String token, String visitId) throws HubException {
        return visit(trip(token, "visit/status", visitId), visitId);
    }

    Visit sendHome(String token, String visitId) throws HubException {
        return visit(trip(token, "visit/return", visitId), visitId);
    }

    private Ticket ticket(Map<String, Object> reply, boolean guest) throws HubException {
        Map<String, Object> game = Json.map(reply.get("game"));
        Ticket t = new Ticket();
        t.login = Json.text(game, "login");
        t.password = Json.text(game, "password");
        if (game == null || !host.equals(Json.text(game, "address")) || !pin.equals(Json.text(game, "fingerprint"))
                || t.login == null || !t.login.matches(guest ? "[A-Za-z0-9]{12}" : "[A-Za-z0-9]{16}")
                || t.password == null || !t.password.matches("[A-Za-z0-9]{16}"))
            throw new HubException(HubException.REPLY);
        return t;
    }

    /* A one-time game sign-in for one of this device's own characters. */
    Ticket play(String token, long charid) throws HubException {
        if (charid < 1)
            throw new HubException(HubException.REQUEST);
        return ticket(ask("resident/play", token, "{\"charid\":" + charid + "}"), false);
    }

    /* A one-time game sign-in for the visiting PC character. */
    Ticket playVisit(String token, Visit known) throws HubException {
        Map<String, Object> reply = trip(token, "visit/play", known.id);
        Visit now = visit(reply, known.id);
        if (now.charid != known.charid || !now.state.equals("active") || now.online)
            throw new HubException(HubException.REFUSED);
        return ticket(reply, true);
    }

    /* The release the Hub runs ("v0.5.7"), or null when it does not say. */
    String latest() {
        try {
            String kit = Json.text(ask("version", null, "{}"), "kit");
            return kit != null && kit.matches("[A-Za-z0-9.\\-]{1,23}") ? kit : null;
        } catch (HubException e) {
            return null;
        }
    }

    /* Only between release numbers such as v0.5.6: a test build has none. */
    static boolean newer(String theirs, String mine) {
        int[] a = release(theirs), b = release(mine);
        if (a == null || b == null)
            return false;
        for (int i = 0; i < 3; i++)
            if (a[i] != b[i])
                return a[i] > b[i];
        return false;
    }

    private static int[] release(String v) {
        if (v == null || !v.matches("v[0-9]{1,4}\\.[0-9]{1,4}\\.[0-9]{1,4}"))
            return null;
        String[] parts = v.substring(1).split("\\.");
        return new int[] {Integer.parseInt(parts[0]), Integer.parseInt(parts[1]), Integer.parseInt(parts[2])};
    }
}
