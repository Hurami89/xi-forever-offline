package com.xiforever.game;

import android.security.keystore.KeyGenParameterSpec;
import android.security.keystore.KeyProperties;

import java.io.InputStream;
import java.io.OutputStream;
import java.security.InvalidAlgorithmParameterException;
import java.security.Key;
import java.security.KeyStore;
import java.security.KeyStoreSpi;
import java.security.Provider;
import java.security.SecureRandom;
import java.security.cert.Certificate;
import java.security.spec.AlgorithmParameterSpec;
import java.util.Arrays;
import java.util.Collections;
import java.util.Date;
import java.util.Enumeration;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;

import javax.crypto.KeyGeneratorSpi;
import javax.crypto.SecretKey;
import javax.crypto.spec.SecretKeySpec;

/*
 * A stand-in for the phone's key store, for the tests: it answers to the name the app asks for
 * ("AndroidKeyStore") and keeps its keys in memory. A test empties it to play a profile that was moved to
 * another phone. It asks of a key what the app's own use needs: AES, 256 bits, GCM without padding.
 */
public final class FakeKeystore extends Provider {
    private static final long serialVersionUID = 1L;
    static final Map<String, SecretKey> KEYS = new ConcurrentHashMap<>();

    @SuppressWarnings("deprecation")
    public FakeKeystore() {
        super("AndroidKeyStore", 1.0, "a stand-in for the tests");
        put("KeyStore.AndroidKeyStore", Store.class.getName());
        put("KeyGenerator.AES", Maker.class.getName());
    }

    public static final class Maker extends KeyGeneratorSpi {
        private String alias;

        @Override
        protected void engineInit(SecureRandom random) {
            throw new UnsupportedOperationException("the key store needs a KeyGenParameterSpec");
        }

        @Override
        protected void engineInit(int size, SecureRandom random) {
            throw new UnsupportedOperationException("the key store needs a KeyGenParameterSpec");
        }

        @Override
        protected void engineInit(AlgorithmParameterSpec spec, SecureRandom random)
                throws InvalidAlgorithmParameterException {
            if (!(spec instanceof KeyGenParameterSpec))
                throw new InvalidAlgorithmParameterException("not a KeyGenParameterSpec");
            KeyGenParameterSpec s = (KeyGenParameterSpec) spec;
            if (s.getKeySize() != 256 || !Arrays.equals(s.getBlockModes(), new String[] {"GCM"})
                    || !Arrays.equals(s.getEncryptionPaddings(), new String[] {"NoPadding"})
                    || s.getPurposes() != (KeyProperties.PURPOSE_ENCRYPT | KeyProperties.PURPOSE_DECRYPT))
                throw new InvalidAlgorithmParameterException("not the key the app's sealing needs");
            alias = s.getKeystoreAlias();
        }

        @Override
        protected SecretKey engineGenerateKey() {
            if (alias == null)
                throw new IllegalStateException("not initialised");
            byte[] raw = new byte[32];
            new SecureRandom().nextBytes(raw);
            SecretKey key = new SecretKeySpec(raw, "AES");
            KEYS.put(alias, key);
            return key;
        }
    }

    public static final class Store extends KeyStoreSpi {
        @Override
        public Key engineGetKey(String alias, char[] password) {
            return KEYS.get(alias);
        }

        @Override
        public KeyStore.Entry engineGetEntry(String alias, KeyStore.ProtectionParameter protection) {
            SecretKey key = KEYS.get(alias);
            return key == null ? null : new KeyStore.SecretKeyEntry(key);
        }

        @Override
        public boolean engineContainsAlias(String alias) {
            return KEYS.containsKey(alias);
        }

        @Override
        public boolean engineIsKeyEntry(String alias) {
            return KEYS.containsKey(alias);
        }

        @Override
        public Enumeration<String> engineAliases() {
            return Collections.enumeration(KEYS.keySet());
        }

        @Override
        public int engineSize() {
            return KEYS.size();
        }

        @Override
        public void engineDeleteEntry(String alias) {
            KEYS.remove(alias);
        }

        @Override
        public void engineLoad(InputStream stream, char[] password) {
        }

        @Override
        public void engineStore(OutputStream stream, char[] password) {
            throw new UnsupportedOperationException();
        }

        @Override
        public Certificate[] engineGetCertificateChain(String alias) {
            return null;
        }

        @Override
        public Certificate engineGetCertificate(String alias) {
            return null;
        }

        @Override
        public Date engineGetCreationDate(String alias) {
            return null;
        }

        @Override
        public void engineSetKeyEntry(String alias, Key key, char[] password, Certificate[] chain) {
            throw new UnsupportedOperationException();
        }

        @Override
        public void engineSetKeyEntry(String alias, byte[] key, Certificate[] chain) {
            throw new UnsupportedOperationException();
        }

        @Override
        public void engineSetCertificateEntry(String alias, Certificate cert) {
            throw new UnsupportedOperationException();
        }

        @Override
        public boolean engineIsCertificateEntry(String alias) {
            return false;
        }

        @Override
        public String engineGetCertificateAlias(Certificate cert) {
            return null;
        }
    }
}
