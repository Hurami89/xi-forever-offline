package com.xiforever.game;

import java.io.IOException;
import java.net.HttpURLConnection;
import java.net.URL;

/*
 * One GET for a download (the game's files, Ashita's add-on files). It
 * follows redirects itself, so a Range header reaches the file's real
 * address, and it takes only secure addresses. The tests name a stand-in on
 * this machine (http://127.0.0.1:port). It uses nothing from Android.
 */
final class Fetch {
    private static final String AGENT = "XI-Forever-Offline-Android";

    private Fetch() {
    }

    /* Whether downloads start at the tests' stand-in on this machine: only then is plain http taken. */
    static boolean local(String origin) {
        return origin.startsWith("http://127.0.0.1:");
    }

    /* The answer to a GET of address, from byte `from` on. The caller reads it and disconnects. */
    static HttpURLConnection get(String address, long from, boolean local) throws IOException {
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
}
