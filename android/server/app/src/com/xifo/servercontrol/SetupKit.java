package com.xifo.servercontrol;

import android.content.ContentResolver;
import android.content.ContentValues;
import android.content.Context;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;

/**
 * (1.15) What lets this app be the only download: it fetches Termux from Termux's own GitHub releases, and it carries
 * the phone setup script (assets/xifo-phone-setup.sh), which it puts in Download/XIFO for Termux to run.
 */
final class SetupKit {
    static final String TERMUX_RELEASES = "https://api.github.com/repos/termux/termux-app/releases/latest";
    static final String TERMUX_PAGE = "https://github.com/termux/termux-app/releases/latest";
    static final String SCRIPT = "xifo-phone-setup.sh";
    static final String FOLDER = "XIFO";

    interface Progress {
        void at(long done, long total);
    }

    private SetupKit() {
    }

    // ------------------------------------------------------------ Termux

    /** The newest Termux release's APK for this phone: [name, url, version]. */
    static String[] termuxAsset() throws Exception {
        JSONObject release = new JSONObject(new String(get(TERMUX_RELEASES), "UTF-8"));
        JSONArray assets = release.getJSONArray("assets");
        String[] abis = Build.SUPPORTED_ABIS;
        for (String want : new String[] { abis.length > 0 ? abis[0] : "arm64-v8a", "universal" }) {
            for (int i = 0; i < assets.length(); i++) {
                JSONObject a = assets.getJSONObject(i);
                String name = a.optString("name");
                if (name.endsWith(".apk") && name.contains("_" + want + ".apk")) {
                    return new String[] { name, a.getString("browser_download_url"), release.optString("tag_name") };
                }
            }
        }
        throw new IOException("the newest Termux release has no APK for this phone (" + (abis.length > 0 ? abis[0] : "?") + ")");
    }

    /** Downloads Termux into cache/share; the file's name in ApkProvider. */
    static String downloadTermux(Context c, String url, Progress progress) throws IOException {
        File dir = ApkProvider.dir(c);
        File[] old = dir.listFiles();
        if (old != null) {
            for (File f : old) {
                f.delete();
            }
        }
        File part = new File(dir, "termux.part");
        File done = new File(dir, "termux.apk");
        HttpURLConnection h = open(url);
        try {
            long total = h.getContentLength();
            InputStream in = h.getInputStream();
            OutputStream out = new FileOutputStream(part);
            try {
                byte[] buf = new byte[64 * 1024];
                long got = 0;
                long shown = 0;
                int n;
                while ((n = in.read(buf)) > 0) {
                    out.write(buf, 0, n);
                    got += n;
                    if (got - shown > 256 * 1024) {
                        shown = got;
                        progress.at(got, total);
                    }
                }
                if (total > 0 && got != total) {
                    throw new IOException("the download stopped early");
                }
            } finally {
                out.close();
                in.close();
            }
        } finally {
            h.disconnect();
        }
        if (!part.renameTo(done)) {
            throw new IOException("couldn't save the download");
        }
        return done.getName();
    }

    static byte[] get(String url) throws IOException {
        HttpURLConnection h = open(url);
        try {
            InputStream in = h.getInputStream();
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[16 * 1024];
            int n;
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
            }
            return out.toByteArray();
        } finally {
            h.disconnect();
        }
    }

    static HttpURLConnection open(String url) throws IOException {
        HttpURLConnection h = (HttpURLConnection) new URL(url).openConnection();
        h.setConnectTimeout(20000);
        h.setReadTimeout(60000);
        h.setInstanceFollowRedirects(true);
        h.setRequestProperty("User-Agent", "XIFO-Server-app");
        h.setRequestProperty("Accept", "application/vnd.github+json, application/octet-stream");
        int code = h.getResponseCode();
        if (code != 200) {
            h.disconnect();
            throw new IOException("GitHub answered " + code);
        }
        return h;
    }

    // ------------------------------------------------------------ the setup script

    /** Puts the carried setup script in Download/XIFO and returns the path Termux reads it from. */
    static String writeScript(Context c) throws IOException {
        byte[] data = readAsset(c);
        if (Build.VERSION.SDK_INT >= 29) {
            return writeMediaStore(c, data);
        }
        File dir = new File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS), FOLDER);
        if (!dir.isDirectory() && !dir.mkdirs()) {
            throw new IOException("couldn't make " + dir);
        }
        File f = new File(dir, SCRIPT);
        OutputStream out = new FileOutputStream(f);
        try {
            out.write(data);
        } finally {
            out.close();
        }
        return f.getAbsolutePath();
    }

    static byte[] readAsset(Context c) throws IOException {
        InputStream in = c.getAssets().open(SCRIPT);
        try {
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] buf = new byte[64 * 1024];
            int n;
            while ((n = in.read(buf)) > 0) {
                out.write(buf, 0, n);
            }
            return out.toByteArray();
        } finally {
            in.close();
        }
    }

    /** Android 10+: the Downloads collection (no storage permission for the app's own files). Reuses its own copy. */
    static String writeMediaStore(Context c, byte[] data) throws IOException {
        ContentResolver cr = c.getContentResolver();
        Uri downloads = Uri.parse("content://media/external/downloads");
        String rel = Environment.DIRECTORY_DOWNLOADS + "/" + FOLDER + "/";
        Uri item = null;
        String name = SCRIPT;
        Cursor q = cr.query(downloads, new String[] { "_id", "_display_name" }, "relative_path=? AND _display_name=?",
                new String[] { rel, SCRIPT }, null);
        if (q != null) {
            try {
                if (q.moveToFirst()) {
                    item = Uri.withAppendedPath(downloads, String.valueOf(q.getLong(0)));
                }
            } finally {
                q.close();
            }
        }
        if (item == null) {
            ContentValues v = new ContentValues();
            v.put("_display_name", SCRIPT);
            v.put("mime_type", "application/octet-stream");
            v.put("relative_path", rel);
            item = cr.insert(downloads, v);
            if (item == null) {
                throw new IOException("Android refused a new file in Download/" + FOLDER);
            }
        }
        OutputStream out = cr.openOutputStream(item, "wt");
        if (out == null) {
            throw new IOException("couldn't write Download/" + FOLDER + "/" + SCRIPT);
        }
        try {
            out.write(data);
        } finally {
            out.close();
        }
        // Android may have named it differently (a file of that name it didn't make was already there)
        Cursor n = cr.query(item, new String[] { "_display_name" }, null, null, null);
        if (n != null) {
            try {
                if (n.moveToFirst() && n.getString(0) != null) {
                    name = n.getString(0);
                }
            } finally {
                n.close();
            }
        }
        return "/storage/emulated/0/" + rel + name;
    }

    /** The one line pasted into Termux the first time: storage access, wait for the script, run it. */
    static String firstCommand(String path) {
        String q = "'" + path.replace("'", "'\\''") + "'";
        return "[ -d ~/storage ] || termux-setup-storage; f=" + q + "; "
                + "until [ -r \"$f\" ]; do echo 'Waiting for storage access (allow it for Termux)...'; sleep 3; done; "
                + "bash \"$f\"";
    }
}
