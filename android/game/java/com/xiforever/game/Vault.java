package com.xiforever.game;

import android.content.Context;
import android.content.SharedPreferences;
import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;
import android.util.Base64;
import android.util.Log;

import java.nio.charset.StandardCharsets;
import java.security.KeyStore;

import javax.crypto.Cipher;
import javax.crypto.KeyGenerator;
import javax.crypto.SecretKey;
import javax.crypto.spec.GCMParameterSpec;

/*
 * This phone's Hub key (whoever holds it can play its characters) and the
 * visit it is linked to. The key is kept as GameActivity keeps sign-in
 * passwords: sealed with an AES key the Android Keystore makes and holds,
 * the sealed bytes in the app's private preferences. Nothing is written in
 * the clear, and a profile that cannot be read is never replaced by a new
 * one: the player restores it with a backup code.
 */
final class Vault {
    static final int NONE = 0, READY = 1, UNREADABLE = -1;
    private static final String ALIAS = "xifo-hub", PREFS = "xifo-hub", DEVICE = "device", HOST = "host",
            VISIT = "visit", OLD = "device.old", TRIED = "tried";

    private final SharedPreferences prefs;
    private String token;
    private int state;

    Vault(Context context) {
        prefs = context.getSharedPreferences(PREFS, Context.MODE_PRIVATE);
        load();
    }

    private static SecretKey key() throws Exception {
        KeyStore ks = KeyStore.getInstance("AndroidKeyStore");
        ks.load(null);
        if (ks.containsAlias(ALIAS))
            return ((KeyStore.SecretKeyEntry) ks.getEntry(ALIAS, null)).getSecretKey();
        KeyGenerator gen = KeyGenerator.getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore");
        gen.init(new KeyGenParameterSpec.Builder(ALIAS, KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT)
                .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                .setKeySize(256)
                .build());
        return gen.generateKey();
    }

    private static boolean knownHost(String host) {
        if (Config.HUB_HOST.equals(host))
            return true;
        for (String old : Config.OLD_HOSTS)
            if (old.equals(host))
                return true;
        return false;
    }

    private void load() {
        token = null;
        String sealed = prefs.getString(DEVICE, null);
        if (sealed == null) {
            state = NONE;
            return;
        }
        state = UNREADABLE;
        try {
            byte[] blob = Base64.decode(sealed, Base64.NO_WRAP);
            int n = blob[0];
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.DECRYPT_MODE, key(), new GCMParameterSpec(128, blob, 1, n));
            String found = new String(c.doFinal(blob, 1 + n, blob.length - 1 - n), StandardCharsets.US_ASCII);
            // the Hub's address when this phone was linked: a build for a moved Hub lists the earlier ones
            if (HubHttp.hex(found, 64) && knownHost(prefs.getString(HOST, ""))) {
                token = found;
                state = READY;
            }
        } catch (Exception e) {
            Log.w("XIFO", "Hub profile unreadable: " + e);
        }
    }

    int state() {
        return state;
    }

    /* The key, or null when this phone is not linked or its profile cannot be read. */
    String token() {
        return token;
    }

    /* Whether this phone can keep a profile at all. Asked before the Hub is asked for a new one, so a phone
     * that cannot keep it does not leave a profile on the Hub that nobody holds the key to. */
    boolean canKeep() {
        try {
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.ENCRYPT_MODE, key());
            c.doFinal(new byte[64]);
            return prefs.edit().putString(TRIED, Long.toString(System.currentTimeMillis())).commit();
        } catch (Exception e) {
            Log.w("XIFO", "Hub profile cannot be kept: " + e);
            return false;
        }
    }

    /* Keeps a key, read back before it counts. An unreadable profile it replaces is kept aside. */
    boolean save(String fresh) {
        if (!HubHttp.hex(fresh, 64))
            return false;
        try {
            Cipher c = Cipher.getInstance("AES/GCM/NoPadding");
            c.init(Cipher.ENCRYPT_MODE, key());
            byte[] iv = c.getIV(), sealed = c.doFinal(fresh.getBytes(StandardCharsets.US_ASCII));
            byte[] blob = new byte[1 + iv.length + sealed.length];
            blob[0] = (byte) iv.length;
            System.arraycopy(iv, 0, blob, 1, iv.length);
            System.arraycopy(sealed, 0, blob, 1 + iv.length, sealed.length);
            SharedPreferences.Editor edit = prefs.edit();
            String before = prefs.getString(DEVICE, null);
            if (before != null && state == UNREADABLE)
                edit.putString(OLD, before);
            edit.putString(DEVICE, Base64.encodeToString(blob, Base64.NO_WRAP)).putString(HOST, Config.HUB_HOST)
                    .remove(VISIT);
            if (!edit.commit())
                return false;
        } catch (Exception e) {
            Log.w("XIFO", "Hub profile not saved: " + e);
            return false;
        }
        load();
        return state == READY && fresh.equals(token);
    }

    /* The visit this phone is linked to (24 hex digits), or null. */
    String visit() {
        String id = prefs.getString(VISIT, null);
        return HubHttp.hex(id, 24) ? id : null;
    }

    boolean visit(String id) {
        SharedPreferences.Editor edit = prefs.edit();
        if (id == null)
            edit.remove(VISIT);
        else
            edit.putString(VISIT, id);
        return edit.commit();
    }
}
