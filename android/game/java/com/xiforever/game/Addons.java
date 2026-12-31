package com.xiforever.game;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.io.Reader;
import java.net.HttpURLConnection;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.Enumeration;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.TreeSet;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.ZipEntry;
import java.util.zip.ZipException;
import java.util.zip.ZipFile;

/*
 * Add-ons on the phone. The game (XI on Anything) has an add-on host of its
 * own that runs Ashita v4 Lua add-ons as they are; it stays off unless the
 * game is started with --android-addons 1. This class puts the files where
 * that host looks, under the game's data folder, laid out as Ashita's own
 * install is:
 *   data/ashita/addons/<name>/<name>.lua   an add-on
 *   data/ashita/addons/libs                Ashita's libraries, which every add-on needs
 *   data/addons.cfg                        which add-ons start with the game ("name = on")
 * XI: Forever Offline's own add-ons travel in the app (its assets, listed in
 * index.json). Ashita's libraries and add-ons are Ashita's, so the app does
 * not carry them: it downloads Ashita's archive from Ashita's own page at
 * one reviewed version, and uses it only when every file in it is the
 * expected one (one SHA-256 over all of them, however the archive was
 * packed). Each packed add-on is switched on or off once, the first time;
 * after that the choice is the player's, here or in the game's own
 * Config > Addons, which reads and writes the same addons.cfg. It uses
 * nothing from Android, so the tests run it on a PC.
 */
final class Addons {
    /* where an add-on comes from */
    static final int OWN = 0, ASHITA = 1, YOURS = 2;
    static final String INDEX = "index.json";
    private static final String PACKED = "xifo-packed.txt", FETCHED = "xifo-ashita.txt", STARTED = "xifo-started.txt";
    private static final String[] NOTICES = {"LICENSE.md", "LICENSE - GPLv3.md", "LICENSE - LGPLv3.md"};
    private static final long ARCHIVE_MOST = 64L << 20, FILE_MOST = 16L << 20, UNPACKED_MOST = 128L << 20;
    /* HEAD: how much of an add-on's main file is read for its description (the Squads menu's is 43,000 letters in) */
    private static final int FILES_MOST = 4000, TRIES = 4, HEAD = 100000;
    private static final String ODD = "Ashita's files did not arrive as expected. Try again.";
    /* how long a download that failed waits before its next try, times the try's number (the tests shorten it) */
    static long retryPause = 1200L;
    /* The launcher's own warning (launcher_core.ADDON_WARNINGS): this one does harm on this server. */
    private static final String CHATFIX = "Do not use here. It is for servers with the old chat layout: on XI: "
            + "Forever Offline it cuts the first letter off every chat line, and the Squads menu and Gambits stop working.";

    /* The app's own files: the add-ons it carries, each by "<add-on>/<path>", and their list by INDEX. */
    interface Source {
        InputStream open(String name) throws IOException;
    }

    static final class Entry {
        String path, sha256;
        long size;
    }

    /* One add-on the app carries. */
    static final class Pack {
        String name, digest;
        boolean start;                     // starts with the game the first time
        final List<Entry> files = new ArrayList<>();
    }

    /* One add-on on the phone, as its own file describes it. */
    static final class Info {
        String name, version = "", author = "", about = "", warning;
        int origin;
    }

    /* addons.cfg: the add-ons the game knows, in the order they load, each on or off. */
    static final class Switches {
        private final List<String> names = new ArrayList<>();
        private final Map<String, Boolean> on = new HashMap<>();
        private boolean changed;

        static Switches read(File cfg) {
            Switches s = new Switches();
            for (String line : lines(cfg)) {
                int eq = line.indexOf('=');
                String name = eq < 0 ? "" : line.substring(0, eq).trim();
                if (line.trim().startsWith("#") || name.isEmpty())
                    continue;
                String value = line.substring(eq + 1).trim();
                s.set(name, value.equalsIgnoreCase("on") || value.equals("1"));
            }
            s.changed = false;
            return s;
        }

        boolean knows(String name) {
            return on.containsKey(lower(name));
        }

        boolean on(String name) {
            return Boolean.TRUE.equals(on.get(lower(name)));
        }

        /* The names in the file's order, which is the order the game loads them in. */
        List<String> names() {
            return Collections.unmodifiableList(names);
        }

        void set(String name, boolean value) {
            Boolean had = on.put(lower(name), value);
            if (had == null)
                names.add(name);
            changed |= had == null || had != value;
        }

        /* As the game writes it (host/addons/manage.c), so either may write it. */
        void write(File cfg) throws IOException {
            StringBuilder all = new StringBuilder(
                    "# Config > Addons: the addons that load with the game (on) and the ones known but left off.\n");
            for (String name : names)
                all.append(name).append(" = ").append(on(name) ? "on" : "off").append('\n');
            save(cfg, all.toString());
            changed = false;
        }
    }

    private final File base, data, ashita, folder, cfg;
    private final Source source;
    private final String origin, repo, ref, digest;
    private final long about;
    private final List<Pack> packs;

    /*
     * base: the app's own folder on the phone. origin, repo, ref: where Ashita's archive is. digest: what its
     * files must add up to. about: its size, roughly, for a line of progress.
     */
    Addons(File base, Source source, String origin, String repo, String ref, String digest, long about) {
        if (!repo.matches("[A-Za-z0-9._\\-]{1,64}/[A-Za-z0-9._\\-]{1,64}") || !HubHttp.hex(ref, 40)
                || !HubHttp.hex(digest, 64))
            throw new IllegalArgumentException("Not a pinned archive");
        this.base = base;
        this.source = source;
        this.origin = origin;
        this.repo = repo;
        this.ref = ref;
        this.digest = digest;
        this.about = about;
        data = new File(base, "data");
        ashita = new File(data, "ashita");
        folder = new File(ashita, "addons");
        cfg = new File(data, "addons.cfg");
        List<Pack> found;
        try (Reader r = new BufferedReader(new InputStreamReader(source.open(INDEX), StandardCharsets.UTF_8))) {
            found = read(r);
        } catch (IOException | RuntimeException e) { // a build without add-ons
            found = new ArrayList<>();
        }
        packs = Collections.unmodifiableList(found);
    }

    // ----- small things -----
    private static String lower(String s) {
        return s.toLowerCase(Locale.ROOT);
    }

    /* A name the game's add-on host lists (it keeps 63 letters), and that fits a line of addons.cfg. */
    static boolean name(String s) {
        return s != null && s.matches("[A-Za-z0-9_\\-]{1,63}") && !s.equalsIgnoreCase("libs");
    }

    private static boolean safe(String path) {
        if (path.isEmpty() || path.length() > 512 || path.startsWith("/") || path.indexOf('\\') >= 0
                || path.indexOf(':') >= 0 || path.indexOf('\0') >= 0)
            return false;
        for (int i = 0; i < path.length(); i++)
            if (path.charAt(i) < 0x20 || path.charAt(i) > 0x7e)
                return false;
        for (String part : path.split("/", -1))
            if (part.isEmpty() || part.startsWith(".") || part.endsWith(" ") || part.endsWith("."))
                return false;
        return true;
    }

    /* A program for Windows: of no use on a phone, and never unpacked onto one. */
    private static boolean windows(String path) {
        String low = lower(path);
        return low.endsWith(".dll") || low.endsWith(".exe");
    }

    private static MessageDigest sha256() {
        try {
            return MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }

    private static String hex(byte[] digest) {
        StringBuilder b = new StringBuilder(digest.length * 2);
        for (byte x : digest)
            b.append(String.format("%02x", x & 0xff));
        return b.toString();
    }

    /* A small text file's lines, or none when it is not there. */
    private static List<String> lines(File file) {
        List<String> out = new ArrayList<>();
        if (!file.isFile() || file.length() > (1 << 20))
            return out;
        try (BufferedReader r = new BufferedReader(
                new InputStreamReader(new FileInputStream(file), StandardCharsets.UTF_8))) {
            for (String line; (line = r.readLine()) != null;)
                out.add(line);
        } catch (IOException e) {
            out.clear();
        }
        return out;
    }

    private static void folderFor(File file) throws IOException {
        File parent = file.getParentFile();
        if (!parent.isDirectory() && !parent.mkdirs() && !parent.isDirectory())
            throw new IOException("Cannot make the folder " + parent + ".");
    }

    /* Puts a finished file in a file's place. */
    private static void replace(File temp, File dest) throws IOException {
        if (dest.exists() && !dest.delete()) {
            temp.delete();
            throw new IOException("Cannot replace " + dest + ".");
        }
        if (!temp.renameTo(dest)) {
            temp.delete();
            throw new IOException("Cannot write " + dest + ".");
        }
    }

    private static void save(File file, String text) throws IOException {
        folderFor(file);
        File temp = new File(file.getPath() + ".xifo-part");
        try (OutputStream out = new FileOutputStream(temp)) {
            out.write(text.getBytes(StandardCharsets.UTF_8));
        }
        replace(temp, file);
    }

    // ----- the add-ons the app carries -----
    /* The app's list of its add-ons, checked: no unsafe path, nothing twice, each with its own main file. */
    static List<Pack> read(Reader json) throws IOException {
        Map<String, Object> top = Json.map(Json.parse(json));
        List<Object> rows = top == null ? null : Json.list(top.get("addons"));
        if (Json.number(top, "format", 1, 1) != 1 || rows == null)
            throw new IOException("This app does not understand its own list of add-ons.");
        List<Pack> out = new ArrayList<>();
        Set<String> names = new HashSet<>();
        for (Object row : rows) {
            Map<String, Object> o = Json.map(row);
            Pack p = new Pack();
            p.name = Json.text(o, "name");
            p.start = Json.yes(o, "start");
            List<Object> files = o == null ? null : Json.list(o.get("files"));
            if (!name(p.name) || files == null || files.isEmpty() || !names.add(lower(p.name)))
                throw new IOException("The app's list of add-ons is damaged.");
            Set<String> seen = new HashSet<>();
            StringBuilder sum = new StringBuilder();
            boolean main = false;
            for (Object file : files) {
                Map<String, Object> f = Json.map(file);
                Entry e = new Entry();
                e.path = Json.text(f, "path");
                e.sha256 = Json.text(f, "sha256");
                e.size = Json.number(f, "size", 0, FILE_MOST);
                if (e.path == null || !safe(e.path) || windows(e.path) || !HubHttp.hex(e.sha256, 64) || e.size < 0
                        || e.path.equals(PACKED) || !seen.add(lower(e.path)))
                    throw new IOException("The app's list of add-ons is damaged.");
                main |= e.path.equalsIgnoreCase(p.name + ".lua");
                p.files.add(e);
                sum.append(e.path).append('\t').append(e.sha256).append('\n');
            }
            if (!main)
                throw new IOException("The app's list of add-ons is damaged.");
            p.digest = hex(sha256().digest(sum.toString().getBytes(StandardCharsets.UTF_8)));
            out.add(p);
        }
        return out;
    }

    List<Pack> packs() {
        return packs;
    }

    /* Whether this app carries add-ons at all. */
    boolean packed() {
        return !packs.isEmpty();
    }

    /* Whether an add-on of this name, in any capitals, is one the app carries. */
    private boolean own(String name) {
        for (Pack p : packs)
            if (p.name.equalsIgnoreCase(name))
                return true;
        return false;
    }

    /*
     * Puts one of the app's add-ons in place, unless it is there as packed. A newer app's files take the older
     * one's place, and what the older one had that the newer has not is taken away. Anything else in the
     * folder (what the add-on itself keeps there) stays. Returns whether it wrote anything.
     */
    private boolean install(Pack p) throws IOException {
        File home = new File(folder, p.name), marker = new File(home, PACKED);
        List<String> had = lines(marker);
        boolean whole = !had.isEmpty() && had.get(0).equals(p.digest);
        for (Entry e : p.files) {
            File f = new File(home, e.path);
            whole &= f.isFile() && f.length() == e.size;
        }
        if (whole)
            return false;
        byte[] buf = new byte[1 << 16];
        Set<String> now = new HashSet<>();
        StringBuilder list = new StringBuilder(p.digest).append('\n');
        for (Entry e : p.files) {
            File dest = new File(home, e.path), temp = new File(dest.getPath() + ".xifo-part");
            folderFor(dest);
            MessageDigest d = sha256();
            long wrote = 0;
            try (InputStream in = source.open(p.name + "/" + e.path); OutputStream out = new FileOutputStream(temp)) {
                for (int n; (n = in.read(buf)) > 0;) {
                    wrote += n;
                    if (wrote > e.size)
                        break;
                    d.update(buf, 0, n);
                    out.write(buf, 0, n);
                }
            }
            if (wrote != e.size || !hex(d.digest()).equals(e.sha256)) {
                temp.delete();
                throw new IOException("The app's own copy of the " + p.name + " add-on is damaged. Install the app again.");
            }
            replace(temp, dest);
            now.add(lower(e.path));
            list.append(e.path).append('\n');
        }
        for (int i = 1; i < had.size(); i++)
            if (safe(had.get(i)) && !now.contains(lower(had.get(i))))
                new File(home, had.get(i)).delete();
        save(marker, list.toString());
        return true;
    }

    // ----- Ashita's files -----
    String archiveUrl() {
        return origin + "/" + repo + "/zip/" + ref;
    }

    /* Whether Ashita's files are on the phone, as this app expects them. */
    boolean ready() {
        List<String> said = lines(new File(ashita, FETCHED));
        return !said.isEmpty() && said.get(0).equals(ref + " " + digest) && new File(folder, "libs").isDirectory();
    }

    /* Whether the app takes this file of Ashita's archive: its add-ons and libraries, its settings, its licenses. */
    static boolean taken(String rel) {
        if (windows(rel))
            return false;
        for (String part : rel.split("/", -1))
            if (part.startsWith("."))
                return false;
        return rel.startsWith("addons/") || rel.startsWith("config/") || Arrays.asList(NOTICES).contains(rel);
    }

    /* The files of the archive that the app takes, by their path under the archive's one folder, in order. */
    private static TreeMap<String, ZipEntry> wanted(ZipFile zip) throws IOException {
        TreeMap<String, ZipEntry> out = new TreeMap<>();
        String top = null;
        int seen = 0;
        for (Enumeration<? extends ZipEntry> all = zip.entries(); all.hasMoreElements();) {
            ZipEntry e = all.nextElement();
            String name = e.getName();
            int cut = name.indexOf('/');
            if (++seen > FILES_MOST || cut < 1 || (top != null && !top.equals(name.substring(0, cut))))
                throw new IOException(ODD);
            top = name.substring(0, cut);
            String rel = name.substring(cut + 1);
            if (e.isDirectory() || rel.isEmpty() || !taken(rel))
                continue;
            if (!safe(rel) || out.put(rel, e) != null)
                throw new IOException(ODD);
        }
        if (out.isEmpty())
            throw new IOException(ODD);
        return out;
    }

    /* Each taken file's SHA-256, in the same order. Every byte is read, and no more than a set amount. */
    private Map<String, String> sums(ZipFile zip, TreeMap<String, ZipEntry> take, GameFiles.Watcher watcher)
            throws IOException {
        Map<String, String> out = new LinkedHashMap<>();
        byte[] buf = new byte[1 << 16];
        long all = 0;
        for (Map.Entry<String, ZipEntry> e : take.entrySet()) {
            if (watcher.stop())
                throw new GameFiles.Stopped();
            MessageDigest d = sha256();
            long size = 0;
            try (InputStream in = zip.getInputStream(e.getValue())) {
                for (int n; (n = in.read(buf)) > 0;) {
                    size += n;
                    all += n;
                    if (size > FILE_MOST || all > UNPACKED_MOST)
                        throw new IOException(ODD);
                    d.update(buf, 0, n);
                }
            }
            out.put(e.getKey(), hex(d.digest()));
        }
        return out;
    }

    /* What a set of files adds up to: one SHA-256 over "path<tab>its SHA-256<newline>", in the paths' order. */
    static String total(Map<String, String> sums) {
        StringBuilder all = new StringBuilder();
        for (Map.Entry<String, String> e : new TreeMap<>(sums).entrySet())
            all.append(e.getKey()).append('\t').append(e.getValue()).append('\n');
        return hex(sha256().digest(all.toString().getBytes(StandardCharsets.UTF_8)));
    }

    /* The whole archive into `to`. It is small, so a try that fails starts over. */
    private void download(File to, GameFiles.Watcher watcher) throws IOException {
        IOException last = null;
        for (int attempt = 0; attempt < TRIES; attempt++) {
            if (watcher.stop())
                throw new GameFiles.Stopped();
            HttpURLConnection c = null;
            try {
                c = Fetch.get(archiveUrl(), 0, Fetch.local(origin));
                if (c.getResponseCode() != 200)
                    throw new IOException("HTTP " + c.getResponseCode());
                byte[] buf = new byte[1 << 16];
                long done = 0;
                try (InputStream in = c.getInputStream(); OutputStream out = new FileOutputStream(to)) {
                    for (int n; (n = in.read(buf)) > 0;) {
                        if (watcher.stop())
                            throw new GameFiles.Stopped();
                        done += n;
                        if (done > ARCHIVE_MOST)
                            throw new IOException("larger than expected");
                        out.write(buf, 0, n);
                        watcher.progress(done, Math.max(about, done));
                    }
                }
                new ZipFile(to).close();   // whole: a download that stopped early has no list of its files at its end
                return;
            } catch (GameFiles.Stopped stopped) {
                to.delete();
                throw stopped;
            } catch (IOException e) {
                last = e;
                to.delete();
                if (attempt + 1 == TRIES)
                    break;
                watcher.say("Connection lost. Trying again...");
                try {
                    Thread.sleep(retryPause * (attempt + 1));
                } catch (InterruptedException interrupted) {
                    Thread.currentThread().interrupt();
                    throw new GameFiles.Stopped();
                }
            } finally {
                if (c != null)
                    c.disconnect();
            }
        }
        throw new IOException("Ashita's files could not be downloaded (" + last.getMessage()
                + "). Check your connection and try again.", last);
    }

    /*
     * Downloads Ashita's archive, checks that its files are the expected ones, and only then puts them in
     * place: its add-ons and libraries (replacing an older copy), its settings files where there is none yet
     * (the player's own stay), and its licenses.
     */
    synchronized void fetch(GameFiles.Watcher watcher) throws IOException {
        File downloads = new File(base, "downloads"), archive = new File(downloads, "ashita.zip");
        folderFor(archive);
        try {
            watcher.say("Downloading Ashita's files...");
            download(archive, watcher);
            watcher.say("Checking Ashita's files...");
            try (ZipFile zip = new ZipFile(archive)) {
                TreeMap<String, ZipEntry> take = wanted(zip);
                Map<String, String> sums = sums(zip, take, watcher);
                if (!total(sums).equals(digest))
                    throw new IOException("Ashita's files are not the ones this app was made for, so nothing was "
                            + "changed. Look for a newer app.");
                watcher.say("Putting Ashita's files in place...");
                unpack(zip, take, sums);
            } catch (ZipException e) {
                throw new IOException(ODD, e);
            }
        } finally {
            archive.delete();
            downloads.delete();
        }
    }

    private void unpack(ZipFile zip, TreeMap<String, ZipEntry> take, Map<String, String> sums) throws IOException {
        byte[] buf = new byte[1 << 16];
        StringBuilder note = new StringBuilder(ref + " " + digest + "\n");
        for (Map.Entry<String, ZipEntry> e : take.entrySet()) {
            String rel = e.getKey();
            File dest = new File(ashita, rel), temp = new File(dest.getPath() + ".xifo-part");
            String[] parts = rel.split("/");
            if (parts.length >= 3 && parts[0].equals("addons") && own(parts[1]))
                continue;                                   // a name one of the app's add-ons has: the app's stays
            if (parts.length == 3 && parts[0].equals("addons") && name(parts[1])
                    && parts[2].equalsIgnoreCase(parts[1] + ".lua"))
                note.append(parts[1]).append('\n');        // one of Ashita's own add-ons
            if (rel.startsWith("config/") && dest.exists())
                continue;
            folderFor(dest);
            MessageDigest d = sha256();
            try (InputStream in = zip.getInputStream(e.getValue()); OutputStream out = new FileOutputStream(temp)) {
                for (int n; (n = in.read(buf)) > 0;) {
                    d.update(buf, 0, n);
                    out.write(buf, 0, n);
                }
            }
            if (!hex(d.digest()).equals(sums.get(rel))) {
                temp.delete();
                throw new IOException(ODD);
            }
            replace(temp, dest);
        }
        save(new File(ashita, FETCHED), note.toString());   // last: with it the files count as whole
    }

    // ----- an add-on the player brings -----
    /* A file the player picked that cannot be installed; the message says why. */
    private static IOException refused(String why) {
        return new IOException(why);
    }

    /* Copies no more than `most` bytes. Returns how many it copied. */
    private static long copy(InputStream in, File to, long most) throws IOException {
        folderFor(to);
        byte[] buf = new byte[1 << 16];
        long done = 0;
        try (OutputStream out = new FileOutputStream(to)) {
            for (int n; (n = in.read(buf)) > 0;) {
                done += n;
                if (done > most)
                    throw refused("That add-on is too large.");
                out.write(buf, 0, n);
            }
        }
        return done;
    }

    private static void wipe(File file) {
        File[] inside = file.listFiles();
        if (inside != null)
            for (File f : inside)
                wipe(f);
        file.delete();
    }

    /* A dot file, or something in a dot folder. ".." is not one: safe() refuses it. */
    private static boolean hidden(String path) {
        for (String part : path.split("/"))
            if (part.startsWith(".") && !part.equals(".") && !part.equals(".."))
                return true;
        return false;
    }

    private static String stem(String path) {
        String file = path.substring(path.lastIndexOf('/') + 1);
        int dot = file.lastIndexOf('.');
        return dot < 0 ? file : file.substring(0, dot);
    }

    /*
     * The add-on's main file among a zip's paths: of the .lua files nearest the top, the one named as its folder
     * is (at the very top: as the zip is), else the only one there.
     */
    private static String main(Set<String> paths, String zipName) throws IOException {
        int nearest = Integer.MAX_VALUE;
        List<String> near = new ArrayList<>();
        for (String path : paths) {
            if (!lower(path).endsWith(".lua"))
                continue;
            int depth = path.split("/").length;
            if (depth < nearest) {
                nearest = depth;
                near.clear();
            }
            if (depth == nearest)
                near.add(path);
        }
        if (near.isEmpty())
            throw refused("There is no add-on in that file: it holds no .lua file.");
        List<String> named = new ArrayList<>();
        for (String path : near) {
            String[] parts = path.split("/");
            String folderName = parts.length > 1 ? parts[parts.length - 2] : zipName;
            if (stem(path).equalsIgnoreCase(folderName))
                named.add(path);
        }
        if (named.size() == 1)
            return named.get(0);
        if (named.isEmpty() && near.size() == 1)
            return near.get(0);
        throw refused("That zip holds more than one add-on, or it is not clear which file starts it. Zip one "
                + "add-on's folder, with <name>.lua inside.");
    }

    /* Puts the picked add-on's files, as they will lie in its folder, into `staged`. Returns its name. */
    private String stage(String fileName, File picked, File staged) throws IOException {
        if (lower(fileName).endsWith(".lua")) {
            String name = stem(fileName);
            checkName(name);
            try (InputStream in = new FileInputStream(picked)) {
                copy(in, new File(staged, name + ".lua"), FILE_MOST);
            }
            return name;
        }
        try (ZipFile zip = new ZipFile(picked)) {
            TreeMap<String, ZipEntry> files = new TreeMap<>();
            int seen = 0;
            for (Enumeration<? extends ZipEntry> all = zip.entries(); all.hasMoreElements();) {
                ZipEntry e = all.nextElement();
                if (++seen > FILES_MOST)
                    throw refused("That add-on is too large.");
                String path = e.getName();
                // left out: folders, hidden files and a Mac's extras, and programs for Windows
                if (e.isDirectory() || path.startsWith("__MACOSX/") || hidden(path) || windows(path))
                    continue;
                if (!safe(path))
                    throw refused("That zip has a file name this app cannot use: " + path);
                files.put(path, e);
            }
            String main = main(files.keySet(), stem(fileName));
            String name = stem(main);
            checkName(name);
            String top = main.substring(0, main.lastIndexOf('/') + 1);
            long left = UNPACKED_MOST;
            for (Map.Entry<String, ZipEntry> e : files.entrySet()) {
                if (!e.getKey().startsWith(top))
                    continue;                                   // beside the add-on's folder: not part of it
                String rel = e.getKey().equals(main) ? name + ".lua" : e.getKey().substring(top.length());
                try (InputStream in = zip.getInputStream(e.getValue())) {
                    left -= copy(in, new File(staged, rel), Math.min(FILE_MOST, left));
                }
            }
            return name;
        } catch (ZipException e) {
            throw refused("That file is not a .zip or a .lua file this app can read.");
        }
    }

    private void checkName(String name) throws IOException {
        if (!name(name))
            throw refused("An add-on's name can have only letters, numbers, _ and -, and \"" + name
                    + "\" does not fit. Rename the file and try again.");
        boolean taken = own(name);
        List<String> said = lines(new File(ashita, FETCHED));
        for (int i = 1; i < said.size(); i++)
            taken |= said.get(i).trim().equalsIgnoreCase(name);
        if (taken)
            throw refused("The app already has an add-on named " + name + ", so yours was not installed. Give it "
                    + "another name.");
    }

    /* Moves what is staged over `home`, file by file: what an installed copy keeps there of its own stays. */
    private static void settle(File from, File home) throws IOException {
        File[] inside = from.listFiles();
        if (inside == null)
            throw new IOException("This phone could not keep that. Free some space and try again.");
        for (File f : inside) {
            File dest = new File(home, f.getName());
            if (f.isDirectory()) {
                settle(f, dest);
            } else {
                folderFor(dest);
                replace(f, dest);
            }
        }
    }

    /*
     * Installs the player's own add-on from a .zip of its folder, or from a single .lua file. A new one starts
     * switched off; installing one again updates its files and keeps its switch. Returns its name.
     */
    synchronized String add(String fileName, InputStream in) throws IOException {
        if (!ready())
            throw refused("Get the add-on files first.");
        String low = lower(fileName);
        if (!low.endsWith(".lua") && !low.endsWith(".zip"))
            throw refused("Pick a .zip of the add-on's folder, or a single .lua file.");
        File work = new File(ashita, "xifo-adding"), picked = new File(work, "picked"), staged = new File(work, "files");
        wipe(work);                                             // what an interrupted try left
        try {
            copy(in, picked, ARCHIVE_MOST);
            String name = stage(fileName, picked, staged);
            String[] there = folder.list();
            if (there != null)
                for (String had : there)
                    if (had.equalsIgnoreCase(name))
                        name = had;                             // an update goes where the older copy is
            File home = new File(folder, name);
            settle(staged, home);
            Switches s = Switches.read(cfg);
            if (!s.knows(name)) {
                s.set(name, false);
                s.write(cfg);
            }
            return name;
        } finally {
            wipe(work);
        }
    }

    // ----- which add-ons start with the game -----
    /* The game's own file, as it stands. */
    Switches switches() {
        return Switches.read(cfg);
    }

    synchronized void keep(Switches switches) throws IOException {
        switches.write(cfg);
    }

    private File mainFile(String name) {
        File home = new File(folder, name), plain = new File(home, name + ".lua");
        if (plain.isFile())
            return plain;
        String[] inside = home.list();
        if (inside != null)
            for (String f : inside)
                if (f.equalsIgnoreCase(name + ".lua") && new File(home, f).isFile())
                    return new File(home, f);
        return null;
    }

    /* The add-ons on the phone that the game's host would list, by name. */
    private List<String> installed() {
        List<String> out = new ArrayList<>();
        String[] found = folder.list();
        if (found != null)
            for (String name : found)
                if (name(name) && mainFile(name) != null)
                    out.add(name);
        Collections.sort(out, String.CASE_INSENSITIVE_ORDER);
        return out;
    }

    /*
     * Before the game starts with add-ons: the app's own add-ons in place, and every add-on on the phone in
     * addons.cfg. One of the app's is put there on or off as the app carries it, once; from then on the line
     * is the player's. Anything else is put there off, so the game does not announce it as new on every
     * start. scale: see size().
     */
    synchronized void sync(float scale) throws IOException {
        if (!ready())
            throw new IOException("Ashita's files are not on this phone yet.");
        for (Pack p : packs)
            install(p);
        Switches s = Switches.read(cfg);
        File startedFile = new File(ashita, STARTED);
        Set<String> started = new HashSet<>();
        for (String line : lines(startedFile))
            started.add(lower(line.trim()));
        boolean fresh = false;
        for (Pack p : packs)
            if (started.add(lower(p.name))) {
                fresh = true;
                if (!s.knows(p.name))
                    s.set(p.name, p.start);
            }
        for (String name : installed())
            if (!s.knows(name))
                s.set(name, false);
        if (s.changed)
            s.write(cfg);
        if (fresh) {
            StringBuilder all = new StringBuilder();
            for (String name : new TreeSet<>(started))
                if (!name.isEmpty())
                    all.append(name).append('\n');
            save(startedFile, all.toString());
        }
        size(scale);
    }

    /*
     * How many of the game's pixels an add-on's pixel should be drawn with on this screen, for a first run:
     * about 0.8 dp, in quarters, between 1 and 3. Add-on windows are laid out for a PC's screen, and at the
     * game's own pixels their lettering is about a millimetre high on a phone. The game draws within a budget
     * of pixels (host/display_fit.c: 2.4 million on a phone, 4 million on a tablet), so its pixels per dp are
     * worked out the same way here.
     */
    static float scaleFor(int widthPixels, int heightPixels, float density) {
        if (widthPixels <= 0 || heightPixels <= 0 || !(density > 0))
            return 1;
        double w = widthPixels / density, h = heightPixels / density;
        double budget = Math.min(w, h) < 600 ? 2.4e6 : 4.0e6;
        double pixels = Math.min(density, Math.sqrt(budget / (w * h)));
        return (float) Math.max(1, Math.min(3, Math.round(pixels * 0.8 * 4) / 4.0));
    }

    /*
     * The size of add-on windows, once: a line "addon_scale=" in the game's modern.cfg when it has none. The
     * player's own choice (the game's Config > Interface > Addon Scale) is never changed.
     */
    private void size(float scale) throws IOException {
        File modern = new File(data, "modern.cfg");
        List<String> had = lines(modern);
        if (modern.isFile() && had.isEmpty() && modern.length() > 0)
            return;                         // not readable as lines: left alone
        StringBuilder all = new StringBuilder();
        for (String line : had) {
            if (line.startsWith("addon_scale="))
                return;
            all.append(line).append('\n');
        }
        String value = String.format(Locale.ROOT, "%.2f", Math.max(0.5f, Math.min(4f, scale)));
        value = value.replaceAll("0+$", "").replaceAll("\\.$", "");
        save(modern, all + "addon_scale=" + value + "\n");
    }

    // ----- what the page shows -----
    /* The text of addon.<field> = '...' in the start of an add-on's main file, or "". */
    static String field(String head, String field) {
        Matcher m = Pattern.compile("addon\\." + field + "\\s*=\\s*(['\"])").matcher(head);
        if (!m.find())
            return "";
        char quote = m.group(1).charAt(0);
        StringBuilder out = new StringBuilder();
        for (int i = m.end(); i < head.length() && out.length() < 400; i++) {
            char c = head.charAt(i);
            if (c == '\\' && i + 1 < head.length()) {
                char next = head.charAt(++i);
                out.append(next == 'n' || next == 't' || next == 'r' ? ' ' : next);
            } else if (c == quote) {
                return out.toString().trim();
            } else if (c == '\n' || c == '\r') {
                return "";
            } else {
                out.append(c < 0x20 ? ' ' : c);
            }
        }
        return "";
    }

    private Info info(String name, int origin) {
        Info i = new Info();
        i.name = name;
        i.origin = origin;
        if (lower(name).equals("chatfix"))
            i.warning = CHATFIX;
        File main = mainFile(name);
        if (main == null)
            return i;
        byte[] raw = new byte[HEAD];
        int have = 0;
        try (InputStream in = new FileInputStream(main)) {
            for (int n; have < raw.length && (n = in.read(raw, have, raw.length - have)) > 0;)
                have += n;
        } catch (IOException e) {
            return i;
        }
        String head = new String(raw, 0, have, StandardCharsets.UTF_8);
        i.version = field(head, "version");
        if (i.version.length() > 24)
            i.version = i.version.substring(0, 24);
        i.author = field(head, "author");
        i.about = field(head, "desc");
        return i;
    }

    /* Every add-on on the phone: the app's own first, in the order it carries them, then the rest by name. */
    List<Info> list() {
        List<Info> out = new ArrayList<>();
        Set<String> own = new HashSet<>(), theirs = new HashSet<>();
        List<String> said = lines(new File(ashita, FETCHED));
        for (int i = 1; i < said.size(); i++)
            theirs.add(lower(said.get(i).trim()));
        for (Pack p : packs) {
            own.add(lower(p.name));
            if (mainFile(p.name) != null)
                out.add(info(p.name, OWN));
        }
        for (String name : installed())
            if (!own.contains(lower(name)))
                out.add(info(name, theirs.contains(lower(name)) ? ASHITA : YOURS));
        return out;
    }

    // ----- the one switch for all of them -----
    private File offMark() {
        return new File(base, "addons-off.txt");
    }

    /* Whether the player has switched add-ons off altogether. */
    boolean off() {
        return offMark().isFile();
    }

    /* Switches them all off or on. Returns whether the phone kept that. */
    boolean off(boolean off) {
        File mark = offMark();
        if (!off)
            return !mark.exists() || mark.delete();
        try {
            save(mark, "The player switched add-ons off in the app.\n");
            return true;
        } catch (IOException e) {
            return false;
        }
    }

    /* Whether the game should be started with its add-on host on. */
    boolean playing() {
        return packed() && ready() && !off();
    }

    /* In a word, for the page. */
    String state() {
        return !ready() ? "not set up" : off() ? "off" : "on";
    }
}
