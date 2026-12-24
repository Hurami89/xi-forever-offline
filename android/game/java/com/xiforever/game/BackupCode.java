package com.xiforever.game;

import java.util.Arrays;

/*
 * A device's Hub key as letters and digits a person can copy, and back: the
 * same code the New 3DS client shows (3ds/game/fox_core.c fox_backup), so a
 * code made on one kind of device restores on the other. 32 key bytes and a
 * CRC-24, in base 32 without I, L, O or U: 14 groups of four.
 */
final class BackupCode {
    static final String QR_PREFIX = "XIFOHUB:";
    private static final String BASE32 = "0123456789ABCDEFGHJKMNPQRSTVWXYZ";
    private static final int KEY_BYTES = 32, CODE_BYTES = KEY_BYTES + 3, CODE_CHARS = CODE_BYTES * 8 / 5;

    private BackupCode() {
    }

    /* CRC-24: finds any one wrong letter, and any two swapped neighbours. */
    private static int crc24(byte[] p, int n) {
        int c = 0xB704CE;
        for (int k = 0; k < n; k++) {
            c ^= (p[k] & 0xff) << 16;
            for (int i = 0; i < 8; i++)
                c = (c & 0x800000) != 0 ? (c << 1 ^ 0x864CFB) & 0xFFFFFF : c << 1;
        }
        return c;
    }

    /* The code for a key of 64 hex digits, or null. */
    static String show(String token) {
        if (!HubHttp.hex(token, 2 * KEY_BYTES))
            return null;
        byte[] key = new byte[CODE_BYTES];
        for (int i = 0; i < KEY_BYTES; i++)
            key[i] = (byte) Integer.parseInt(token.substring(2 * i, 2 * i + 2), 16);
        int crc = crc24(key, KEY_BYTES);
        for (int i = 0; i < 3; i++)
            key[KEY_BYTES + i] = (byte) (crc >> (16 - 8 * i));
        StringBuilder out = new StringBuilder();
        int bits = 0, have = 0, made = 0;
        for (int i = 0; i < CODE_BYTES; i++) {
            bits = (bits << 8 | (key[i] & 0xff)) & 0xFFFF;
            for (have += 8; have >= 5; have -= 5) {
                if (made > 0 && made % 4 == 0)
                    out.append('-');
                out.append(BASE32.charAt(bits >> (have - 5) & 31));
                made++;
            }
        }
        Arrays.fill(key, (byte) 0);
        return out.toString();
    }

    /*
     * The key in a typed or scanned code, or null. Spaces, dashes, small
     * letters and the QR code's prefix are fine; a code with a typing
     * mistake in it is refused.
     */
    static String read(String text) {
        if (text == null)
            return null;
        String s = text.trim();
        if (s.regionMatches(true, 0, QR_PREFIX, 0, QR_PREFIX.length()))
            s = s.substring(QR_PREFIX.length());
        byte[] key = new byte[CODE_BYTES];
        int bits = 0, have = 0, chars = 0, at = 0;
        try {
            for (int k = 0; k < s.length(); k++) {
                char c = Character.toUpperCase(s.charAt(k));
                if (c == ' ' || c == '-' || c == '\r' || c == '\n')
                    continue;
                if (c == 'O')
                    c = '0';
                if (c == 'I' || c == 'L')
                    c = '1';
                int digit = BASE32.indexOf(c);
                if (digit < 0 || chars++ == CODE_CHARS)
                    return null;
                bits = (bits << 5 | digit) & 0xFFFF;
                have += 5;
                if (have >= 8) {
                    have -= 8;
                    key[at++] = (byte) (bits >> have);
                }
            }
            int crc = (key[KEY_BYTES] & 0xff) << 16 | (key[KEY_BYTES + 1] & 0xff) << 8 | (key[KEY_BYTES + 2] & 0xff);
            if (chars != CODE_CHARS || crc24(key, KEY_BYTES) != crc)
                return null;
            StringBuilder token = new StringBuilder(2 * KEY_BYTES);
            for (int i = 0; i < KEY_BYTES; i++)
                token.append(String.format("%02x", key[i] & 0xff));
            return token.toString();
        } finally {
            Arrays.fill(key, (byte) 0);
        }
    }
}
