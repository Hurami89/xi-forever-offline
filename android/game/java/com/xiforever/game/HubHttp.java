package com.xiforever.game;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.Proxy;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.security.cert.CertificateException;
import java.security.cert.X509Certificate;

import javax.net.ssl.HostnameVerifier;
import javax.net.ssl.HttpsURLConnection;
import javax.net.ssl.SSLContext;
import javax.net.ssl.SSLSession;
import javax.net.ssl.SSLSocketFactory;
import javax.net.ssl.TrustManager;
import javax.net.ssl.X509TrustManager;

/*
 * One request to the Hub's handheld door: the same bounded JSON POST the
 * New 3DS client sends (3ds/game/fox_http.c), over TLS. The Hub's
 * certificate is its own, so it is checked against the key in the Hub's
 * link before any byte of the request is sent. Nothing is retried or
 * redirected here.
 */
final class HubHttp {
    static final int MAX_BODY = 4096, MAX_REPLY = 16384;
    private static final int CONNECT_MS = 8000, READ_MS = 15000;
    private static final String ROUTE = "/3ds/v1/";

    private final String host, pin;
    private final int port;
    private final SSLSocketFactory sockets;
    private final HostnameVerifier names;

    HubHttp(String host, int port, String pin) {
        if (host == null || !host.matches("[A-Za-z0-9][A-Za-z0-9.\\-]{0,252}") || port < 1 || port > 65535
                || !Pin.valid(pin))
            throw new IllegalArgumentException("Invalid Hub configuration");
        this.host = host;
        this.port = port;
        this.pin = pin;
        try {
            SSLContext context = SSLContext.getInstance("TLS");
            context.init(null, new TrustManager[] {new Pinned(pin)}, new SecureRandom());
            sockets = context.getSocketFactory();
        } catch (GeneralSecurityException e) {
            throw new IllegalStateException(e);
        }
        final String only = host;
        names = new HostnameVerifier() {
            @Override
            public boolean verify(String name, SSLSession session) {
                return only.equals(name);
            }
        };
    }

    String host() {
        return host;
    }

    String pin() {
        return pin;
    }

    /* Accepts exactly one key, whoever signed the certificate. */
    private static final class Pinned implements X509TrustManager {
        private final byte[] want;

        Pinned(String pin) {
            want = pin.getBytes(StandardCharsets.US_ASCII);
        }

        @Override
        public void checkClientTrusted(X509Certificate[] chain, String type) throws CertificateException {
            throw new CertificateException("xifo-pin");
        }

        @Override
        public void checkServerTrusted(X509Certificate[] chain, String type) throws CertificateException {
            if (chain == null || chain.length == 0)
                throw new CertificateException("xifo-pin");
            String seen;
            try {
                seen = Pin.of(chain[0].getEncoded());
            } catch (IOException e) {
                throw new CertificateException("xifo-pin");
            }
            if (!MessageDigest.isEqual(want, seen.getBytes(StandardCharsets.US_ASCII)))
                throw new CertificateException("xifo-pin");
        }

        @Override
        public X509Certificate[] getAcceptedIssuers() {
            return new X509Certificate[0];
        }
    }

    static boolean hex(String s, int length) {
        return s != null && s.length() == length && s.matches("[0-9a-f]*");
    }

    private static boolean open(String path) {
        return path.equals(ROUTE + "device/register") || path.equals(ROUTE + "version");
    }

    private static boolean pinFailure(Throwable e) {
        for (int depth = 0; e != null && depth < 8; e = e.getCause(), depth++)
            if (e instanceof CertificateException)
                return true;
        return false;
    }

    /*
     * The reply's text for a complete 2xx answer. A 4xx or 5xx with the Hub's
     * compact refusal gives a HubException with the Hub's word; anything else
     * gives one of this app's.
     */
    String post(String path, String token, String body) throws HubException {
        byte[] out = body == null ? new byte[0] : body.getBytes(StandardCharsets.UTF_8);
        if (path == null || path.length() <= ROUTE.length() || path.length() > 160 || !path.startsWith(ROUTE)
                || path.contains("//") || !path.matches("[A-Za-z0-9/_\\-]+") || out.length < 1
                || out.length > MAX_BODY)
            throw new HubException(HubException.REQUEST);
        if (open(path) ? token != null && !token.isEmpty() : !hex(token, 64))
            throw new HubException(HubException.REQUEST);
        HttpsURLConnection c = null;
        try {
            c = (HttpsURLConnection) new URL("https", host, port, path).openConnection(Proxy.NO_PROXY);
            c.setSSLSocketFactory(sockets);
            c.setHostnameVerifier(names);
            c.setConnectTimeout(CONNECT_MS);
            c.setReadTimeout(READ_MS);
            c.setInstanceFollowRedirects(false);
            c.setUseCaches(false);
            c.setRequestMethod("POST");
            c.setDoOutput(true);
            c.setRequestProperty("Content-Type", "application/json");
            c.setRequestProperty("Accept", "application/json");
            c.setRequestProperty("Accept-Encoding", "identity");
            c.setRequestProperty("Connection", "close");
            if (!open(path))
                c.setRequestProperty("Authorization", "Bearer " + token);
            try (OutputStream o = c.getOutputStream()) {
                o.write(out);
            }
            int status = c.getResponseCode();
            if (status < 200 || status > 599)
                throw new HubException(HubException.REPLY);
            if (status >= 300 && status < 400)
                throw new HubException("HTTP " + status);
            String reply = read(status >= 400 ? c.getErrorStream() : c.getInputStream());
            if (status >= 400) {
                String code = refusal(reply);
                throw new HubException(code != null ? code : "HTTP " + status);
            }
            return reply;
        } catch (SocketTimeoutException e) {
            throw new HubException(HubException.TIMEOUT, e);
        } catch (IOException e) {
            throw new HubException(pinFailure(e) ? HubException.PIN : HubException.UNREACHABLE, e);
        } finally {
            if (c != null)
                c.disconnect();
        }
    }

    private static String read(InputStream in) throws IOException, HubException {
        if (in == null)
            return "";
        ByteArrayOutputStream all = new ByteArrayOutputStream();
        byte[] buf = new byte[4096];
        try (InputStream body = in) {
            for (int n; (n = body.read(buf)) > 0;) {
                if (all.size() + n > MAX_REPLY)
                    throw new HubException(HubException.REPLY);
                all.write(buf, 0, n);
            }
        }
        byte[] raw = all.toByteArray();
        for (byte b : raw)
            if (b == 0)
                throw new HubException(HubException.REPLY);
        return new String(raw, StandardCharsets.UTF_8);
    }

    /* The word in the Hub's exact refusal, {"ok":false,"code":"word"}, or null. */
    static String refusal(String body) {
        String head = "{\"ok\":false,\"code\":\"", tail = "\"}";
        if (body == null || !body.startsWith(head) || !body.endsWith(tail))
            return null;
        String code = body.substring(head.length(), body.length() - tail.length());
        return code.matches("[A-Za-z0-9_]{1,42}") ? code : null;
    }
}
