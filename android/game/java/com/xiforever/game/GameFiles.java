package com.xiforever.game;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.FilterInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.io.RandomAccessFile;
import java.io.Reader;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/*
 * The game's files on the phone, from XI: Forever Offline's own release
 * (launcher_gamefiles.py makes it): gamefiles.json lists every file with
 * its size and SHA-256 and the bundle that holds it, and each bundle is a
 * ZIP under 2 GiB. Only bundles holding a missing file are downloaded. A
 * download carries on where it stopped, a bundle is unpacked only when its
 * SHA-256 is the listed one, and every file is checked as it is written.
 * It uses nothing from Android, so the tests run it on a PC.
 */
final class GameFiles {
    static final String GAME_DIR = "FINAL FANTASY XI", VIEWER_DIR = "PlayOnlineViewer";
    /* in the folder holding both: the release that was put in, written last */
    static final String MARKER = "xifo-gamefiles.txt";
    private static final String AGENT = "XI-Forever-Offline-Android";
    private static final long MANIFEST_MOST = 64L << 20, SPARE = 256L << 20;
    private static final int TRIES = 6;

    interface Watcher {
        /* what is happening, in a line */
        void say(String line);

        /* bytes handled so far of the whole job */
        void progress(long done, long total);

        /* true to stop: the job ends with Stopped, and the next one carries on */
        boolean stop();
    }

    static final class Stopped extends IOException {
        private static final long serialVersionUID = 1L;

        Stopped() {
            super("Stopped");
        }
    }

    static final class Bundle {
        String name, sha256;
        long size;
    }

    static final class Entry {
        String path, sha256;
        long size;
        Bundle bundle;
    }

    static final class Manifest {
        String tag, build;
        final List<Bundle> bundles = new ArrayList<>();
        final List<Entry> files = new ArrayList<>();
    }

    private final String origin, repo;
    private final File base;
    private final Watcher watcher;

    GameFiles(String repo, File base, Watcher watcher) {
        this("https://github.com", repo, base, watcher);
    }

    /* origin: where the releases are. The tests name a stand-in on this machine (http://127.0.0.1:port). */
    GameFiles(String origin, String repo, File base, Watcher watcher) {
        if (!repo.matches("[A-Za-z0-9._\\-]{1,64}/[A-Za-z0-9._\\-]{1,64}"))
            throw new IllegalArgumentException("Not a repository");
        this.origin = origin;
        this.repo = repo;
        this.base = base;
        this.watcher = watcher;
    }

    String manifestUrl() {
        return origin + "/" + repo + "/releases/latest/download/gamefiles.json";
    }

    String bundleUrl(Manifest m, Bundle b) {
        return origin + "/" + repo + "/releases/download/" + m.tag + "/" + b.name;
    }

    /* "2026-12-03" for a game build listed as [2026, 12, 3]. */
    private static String label(List<Object> build) {
        if (build == null || build.size() != 3)
            return null;
        long[] n = new long[3];
        for (int i = 0; i < 3; i++) {
            if (!(build.get(i) instanceof Long))
                return null;
            n[i] = (Long) build.get(i);
        }
        if (n[0] < 2000 || n[0] > 2999 || n[1] < 1 || n[1] > 12 || n[2] < 1 || n[2] > 31)
            return null;
        return String.format(Locale.ROOT, "%04d-%02d-%02d", n[0], n[1], n[2]);
    }

    /* The list, read and checked: no unsafe path, no file in an unknown bundle, nothing listed twice. */
    static Manifest read(Reader json) throws IOException {
        Map<String, Object> top = Json.map(Json.parse(json));
        Manifest m = new Manifest();
        m.tag = Json.text(top, "tag");
        List<Object> bundles = top == null ? null : Json.list(top.get("bundles"));
        List<Object> files = top == null ? null : Json.list(top.get("files"));
        if (Json.number(top, "format", 1, 1) != 1 || m.tag == null || !m.tag.matches("[A-Za-z0-9._\\-]{1,64}")
                || bundles == null || files == null || files.isEmpty())
            throw new IOException("This app does not understand the game files list. Look for a newer version.");
        m.build = label(Json.list(top.get("game_build")));
        Map<String, Bundle> named = new LinkedHashMap<>();
        for (Object row : bundles) {
            Map<String, Object> o = Json.map(row);
            Bundle b = new Bundle();
            b.name = Json.text(o, "name");
            b.sha256 = Json.text(o, "sha256");
            b.size = Json.number(o, "size", 1, 2L << 30);
            if (b.name == null || !b.name.matches("[A-Za-z0-9._\\-]{1,60}\\.zip") || !HubHttp.hex(b.sha256, 64)
                    || b.size < 1 || named.put(b.name, b) != null)
                throw new IOException("The game files list is damaged.");
            m.bundles.add(b);
        }
        Set<String> seen = new HashSet<>();
        for (Object row : files) {
            Map<String, Object> o = Json.map(row);
            Entry e = new Entry();
            e.path = Json.text(o, "path");
            e.sha256 = Json.text(o, "sha256");
            e.size = Json.number(o, "size", 0, 1L << 40);
            e.bundle = named.get(Json.text(o, "bundle"));
            if (e.path == null || !safe(e.path) || !HubHttp.hex(e.sha256, 64) || e.size < 0 || e.bundle == null
                    || !seen.add(e.path.toLowerCase(Locale.ROOT)))
                throw new IOException("The game files list is damaged.");
            m.files.add(e);
        }
        return m;
    }

    private static boolean safe(String path) {
        if (path.isEmpty() || path.length() > 512 || path.startsWith("/") || path.indexOf('\\') >= 0
                || path.indexOf(':') >= 0 || path.indexOf('\0') >= 0)
            return false;
        for (String part : path.split("/", -1))
            if (part.isEmpty() || part.equals(".") || part.equals("..") || part.endsWith(" ") || part.endsWith("."))
                return false;
        return true;
    }

    /* Where a listed file goes under base, or null for a part of the release the phone does not use. */
    static File place(File base, String path) {
        int cut = path.indexOf('/');
        if (cut < 1 || !safe(path))
            return null;
        String root = path.substring(0, cut), rest = path.substring(cut + 1);
        String folder = root.equals("ffxi") ? GAME_DIR : root.equals("viewer") ? VIEWER_DIR : null;
        return folder == null ? null : new File(new File(base, folder), rest);
    }

    private static boolean present(File base, Entry e) {
        File f = place(base, e.path);
        return f == null || (f.isFile() && f.length() == e.size);
    }

    /* The bundles that hold a file this phone lacks, in the list's order. */
    static List<Bundle> wanted(Manifest m, File base) {
        Set<Bundle> need = new HashSet<>();
        for (Entry e : m.files)
            if (!present(base, e))
                need.add(e.bundle);
        List<Bundle> out = new ArrayList<>();
        for (Bundle b : m.bundles)
            if (need.contains(b))
                out.add(b);
        return out;
    }

    /* The build of the game in a folder ("2026-12-03", the UTC date FFXiMain.dll was made), or null. */
    static String installedBuild(File gameDir) {
        byte[] head = new byte[4096];
        try (RandomAccessFile f = new RandomAccessFile(new File(gameDir, "FFXiMain.dll"), "r")) {
            int n = f.read(head);
            if (n < 0x40)
                return null;
            int pe = le32(head, 0x3C);
            if (pe < 0 || pe + 12 > n || head[pe] != 'P' || head[pe + 1] != 'E' || head[pe + 2] != 0
                    || head[pe + 3] != 0)
                return null;
            long stamp = le32(head, pe + 8) & 0xFFFFFFFFL;
            return Instant.ofEpochSecond(stamp).atZone(ZoneOffset.UTC).toLocalDate().toString();
        } catch (IOException | RuntimeException e) {
            return null;
        }
    }

    private static int le32(byte[] b, int at) {
        return (b[at] & 0xff) | (b[at + 1] & 0xff) << 8 | (b[at + 2] & 0xff) << 16 | (b[at + 3] & 0xff) << 24;
    }

    /* The release named in base's marker, or null when no install finished there. */
    static String installedTag(File base) {
        File marker = new File(base, MARKER);
        if (!marker.isFile() || marker.length() > 256)
            return null;
        try (BufferedReader r = new BufferedReader(
                new InputStreamReader(new FileInputStream(marker), StandardCharsets.UTF_8))) {
            String line = r.readLine();
            return line == null || !line.matches("[A-Za-z0-9._\\-]{1,64}") ? null : line;
        } catch (IOException e) {
            return null;
        }
    }

    /* One GET that follows redirects itself, so a Range header reaches the file's real address. */
    private HttpURLConnection open(String address, long from) throws IOException {
        boolean local = origin.startsWith("http://127.0.0.1:");
        for (int hop = 0; hop < 6; hop++) {
            URL url = new URL(address);
            if (!"https".equals(url.getProtocol()) && !(local && "127.0.0.1".equals(url.getHost())))
                throw new IOException("Not a secure address");
            HttpURLConnection c = (HttpURLConnection) url.openConnection();
            c.setInstanceFollowRedirects(false);
            c.setConnectTimeout(20000);
            c.setReadTimeout(60000);
            c.setUseCaches(false);
            c.setRequestProperty("User-Agent", AGENT);
            c.setRequestProperty("Accept-Encoding", "identity");
            if (from > 0)
                c.setRequestProperty("Range", "bytes=" + from + "-");
            int status = c.getResponseCode();
            if (status == 301 || status == 302 || status == 303 || status == 307 || status == 308) {
                String next = c.getHeaderField("Location");
                c.disconnect();
                if (next == null)
                    throw new IOException("Redirect without an address");
                address = new URL(url, next).toString();
                continue;
            }
            return c;
        }
        throw new IOException("Too many redirects");
    }

    /* The current list from the project's release. */
    Manifest fetch() throws IOException {
        HttpURLConnection c = open(manifestUrl(), 0);
        try {
            if (c.getResponseCode() != 200)
                throw new IOException("The game files list is not available right now (HTTP " + c.getResponseCode()
                        + ").");
            final long[] read = {0};
            InputStream counted = new FilterInputStream(c.getInputStream()) {
                private void count(int n) throws IOException {
                    if (n > 0 && (read[0] += n) > MANIFEST_MOST)
                        throw new IOException("The game files list is too large.");
                }

                @Override
                public int read() throws IOException {
                    int b = super.read();
                    count(b < 0 ? 0 : 1);
                    return b;
                }

                @Override
                public int read(byte[] b, int off, int len) throws IOException {
                    int n = super.read(b, off, len);
                    count(n);
                    return n;
                }
            };
            try (Reader r = new BufferedReader(new InputStreamReader(counted, StandardCharsets.UTF_8), 1 << 16)) {
                return read(r);
            }
        } finally {
            c.disconnect();
        }
    }

    private void check() throws Stopped {
        if (watcher.stop())
            throw new Stopped();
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

    private String hash(File file) throws IOException {
        MessageDigest d = sha256();
        byte[] buf = new byte[1 << 16];
        try (InputStream in = new FileInputStream(file)) {
            for (int n; (n = in.read(buf)) > 0;) {
                check();
                d.update(buf, 0, n);
            }
        }
        return hex(d.digest());
    }

    /*
     * Brings `part` up to `size` bytes from `address`, carrying on from what
     * is there. A dropped connection is tried again a few times; each try
     * that moved forward starts the count over.
     */
    private void download(String address, File part, long size, long before, long total) throws IOException {
        int failures = 0;
        for (;;) {
            check();
            long have = part.isFile() ? part.length() : 0;
            if (have > size) {
                if (!part.delete())
                    throw new IOException("Cannot write to " + part.getParent());
                have = 0;
            }
            if (have == size)
                return;
            HttpURLConnection c = null;
            long start = have;
            try {
                c = open(address, have);
                int status = c.getResponseCode();
                if (status == 416) { // the range starts past the end: the file changed, start over
                    if (!part.delete())
                        throw new IOException("Cannot write to " + part.getParent());
                    continue;
                }
                if (status != 200 && status != 206)
                    throw new IOException("HTTP " + status);
                boolean append = status == 206 && have > 0;
                String range = c.getHeaderField("Content-Range");
                if (append && (range == null || !range.startsWith("bytes " + have + "-")))
                    throw new IOException("The server sent another part of the file.");
                if (!append)
                    have = 0;
                byte[] buf = new byte[1 << 16];
                try (InputStream in = c.getInputStream(); OutputStream out = new FileOutputStream(part, append)) {
                    for (int n; (n = in.read(buf)) > 0;) {
                        check();
                        if (have + n > size)
                            throw new IOException("The download is larger than listed.");
                        out.write(buf, 0, n);
                        have += n;
                        watcher.progress(before + have, total);
                    }
                }
                if (have < size)
                    throw new IOException("The connection closed early.");
            } catch (Stopped stopped) {
                throw stopped;
            } catch (IOException e) {
                long now = part.isFile() ? part.length() : 0;
                if (now > start)
                    failures = 0;
                if (++failures >= TRIES)
                    throw new IOException("The download keeps stopping (" + e.getMessage() + "). Check your "
                            + "connection and press Download again: it carries on from here.", e);
                watcher.say("Connection lost. Trying again...");
                try {
                    Thread.sleep(1500L * failures);
                } catch (InterruptedException interrupted) {
                    Thread.currentThread().interrupt();
                    throw new Stopped();
                }
            } finally {
                if (c != null)
                    c.disconnect();
            }
        }
    }

    private void unpack(Manifest m, Bundle bundle, File zipFile) throws IOException {
        byte[] buf = new byte[1 << 16];
        try (ZipFile zip = new ZipFile(zipFile)) {
            for (Entry e : m.files) {
                if (e.bundle != bundle || present(base, e))
                    continue;
                check();
                File dest = place(base, e.path);
                ZipEntry inside = zip.getEntry(e.path);
                if (inside == null || inside.isDirectory())
                    throw new IOException(bundle.name + " does not hold " + e.path + ".");
                File folder = dest.getParentFile();
                if (!folder.isDirectory() && !folder.mkdirs() && !folder.isDirectory())
                    throw new IOException("Cannot make the folder " + folder + ".");
                File temp = new File(dest.getPath() + ".xifo-part");
                MessageDigest d = sha256();
                long wrote = 0;
                try (InputStream in = zip.getInputStream(inside); OutputStream out = new FileOutputStream(temp)) {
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
                    throw new IOException(e.path + " in " + bundle.name + " is not the listed file.");
                }
                if (dest.exists() && !dest.delete()) {
                    temp.delete();
                    throw new IOException("Cannot replace " + dest + ".");
                }
                if (!temp.renameTo(dest)) {
                    temp.delete();
                    throw new IOException("Cannot write " + dest + ".");
                }
            }
        }
    }

    /*
     * Puts in every listed file this phone lacks. Returns the list, with the
     * job's marker written. Safe to run again at any point: finished files
     * and the finished part of a download are kept.
     */
    Manifest install() throws IOException {
        watcher.say("Reading the game files list...");
        Manifest m = fetch();
        List<Bundle> need = wanted(m, base);
        long download = 0, write = 0, largest = 0;
        for (Bundle b : need) {
            download += b.size;
            largest = Math.max(largest, b.size);
        }
        for (Entry e : m.files)
            if (!present(base, e))
                write += e.size;
        File downloads = new File(base, "downloads");
        if (!downloads.isDirectory() && !downloads.mkdirs() && !downloads.isDirectory())
            throw new IOException("Cannot make the folder " + downloads + ".");
        long free = base.getUsableSpace();
        if (!need.isEmpty() && free > 0 && free < write + largest + SPARE)
            throw new IOException(String.format(Locale.ROOT,
                    "Not enough free space: about %.1f GB is needed and %.1f GB is free.",
                    (write + largest + SPARE) / 1e9, free / 1e9));
        long before = 0;
        for (int i = 0; i < need.size(); i++) {
            Bundle b = need.get(i);
            File zip = new File(downloads, b.name), part = new File(downloads, b.name + ".part");
            for (int attempt = 0;; attempt++) {
                if (!zip.isFile()) {
                    watcher.say("Downloading part " + (i + 1) + " of " + need.size() + "...");
                    download(bundleUrl(m, b), part, b.size, before, download);
                    watcher.say("Checking part " + (i + 1) + " of " + need.size() + "...");
                    if (hash(part).equals(b.sha256)) {
                        if (!part.renameTo(zip))
                            throw new IOException("Cannot write to " + downloads + ".");
                    } else {
                        part.delete();
                        if (attempt > 0)
                            throw new IOException(b.name + " did not arrive whole twice. Try again later.");
                        watcher.say("That part did not arrive whole. Downloading it again...");
                        continue;
                    }
                } else if (zip.length() != b.size || !hash(zip).equals(b.sha256)) {
                    zip.delete(); // left by an older release
                    continue;
                }
                break;
            }
            watcher.progress(before + b.size, download);
            watcher.say("Unpacking part " + (i + 1) + " of " + need.size() + "...");
            unpack(m, b, zip);
            zip.delete();
            before += b.size;
        }
        for (Entry e : m.files)
            if (!present(base, e))
                throw new IOException(e.path + " is still missing. Press Download again.");
        File marker = new File(base, MARKER);
        try (OutputStream out = new FileOutputStream(marker)) {
            out.write((m.tag + "\n" + (m.build == null ? "" : m.build) + "\n").getBytes(StandardCharsets.UTF_8));
        }
        downloads.delete();
        watcher.say("The game files are ready.");
        return m;
    }
}
