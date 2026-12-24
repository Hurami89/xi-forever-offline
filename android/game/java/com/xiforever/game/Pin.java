package com.xiforever.game;

import java.io.IOException;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Base64;

/*
 * A world's key, as the launcher writes it in a world link: "SHA256:" and the
 * unpadded base64 of the SHA-256 of the public key in the server's
 * certificate (its SubjectPublicKeyInfo, bytes as they are in the
 * certificate). launcher_coop.certificate_fingerprint makes the same value.
 */
final class Pin {
    private Pin() {
    }

    static boolean valid(String pin) {
        return pin != null && pin.matches("SHA256:[A-Za-z0-9+/]{43}");
    }

    /* The pin of a certificate given as DER bytes. */
    static String of(byte[] der) throws IOException {
        int[] cert = item(der, 0, der.length);
        if (der[0] != 0x30)
            throw new IOException("Not a certificate");
        int[] tbs = item(der, cert[0], cert[1]);
        if (der[cert[0]] != 0x30)
            throw new IOException("Not a certificate");
        // version (optional), serial, algorithm, issuer, validity, subject, then the key
        int pos = tbs[0], seen = 0;
        while (pos < tbs[1]) {
            int[] part = item(der, pos, tbs[1]);
            boolean version = seen == 0 && (der[pos] & 0xff) == 0xa0;
            if (!version && ++seen == 6)
                return "SHA256:" + Base64.getEncoder().withoutPadding().encodeToString(sha256(der, pos, part[1] - pos));
            pos = part[1];
        }
        throw new IOException("Certificate without a public key");
    }

    /* The pin's 32 bytes as 64 hex digits, for the game's own check (XIFO_LOGIN_PIN). */
    static String hex(String pin) {
        if (!valid(pin))
            throw new IllegalArgumentException("Not a pin");
        byte[] raw = Base64.getDecoder().decode(pin.substring(7));
        if (raw.length != 32)
            throw new IllegalArgumentException("Not a pin");
        StringBuilder b = new StringBuilder(64);
        for (byte x : raw)
            b.append(String.format("%02x", x & 0xff));
        return b.toString();
    }

    /* {start of the value, end of the item} of the DER item at offset, which must end by limit. */
    private static int[] item(byte[] der, int offset, int limit) throws IOException {
        if (offset < 0 || offset + 2 > limit)
            throw new IOException("Certificate cut short");
        int length = der[offset + 1] & 0xff, pos = offset + 2;
        if ((length & 0x80) != 0) {
            int count = length & 0x7f;
            if (count < 1 || count > 3 || pos + count > limit)
                throw new IOException("Certificate cut short");
            length = 0;
            for (int i = 0; i < count; i++)
                length = length << 8 | (der[pos++] & 0xff);
        }
        if (length > limit - pos)
            throw new IOException("Certificate cut short");
        return new int[] {pos, pos + length};
    }

    private static byte[] sha256(byte[] data, int offset, int count) {
        try {
            MessageDigest d = MessageDigest.getInstance("SHA-256");
            d.update(data, offset, count);
            return d.digest();
        } catch (NoSuchAlgorithmException e) {
            throw new IllegalStateException(e);
        }
    }
}
