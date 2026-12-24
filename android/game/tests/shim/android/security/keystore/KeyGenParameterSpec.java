package android.security.keystore;

import java.security.spec.AlgorithmParameterSpec;

public final class KeyGenParameterSpec implements AlgorithmParameterSpec {
    private final String alias;
    private final int purposes;
    int size = -1;
    String[] modes = {}, paddings = {};

    private KeyGenParameterSpec(String alias, int purposes) {
        this.alias = alias;
        this.purposes = purposes;
    }

    public String getKeystoreAlias() {
        return alias;
    }

    public int getPurposes() {
        return purposes;
    }

    public int getKeySize() {
        return size;
    }

    public String[] getBlockModes() {
        return modes.clone();
    }

    public String[] getEncryptionPaddings() {
        return paddings.clone();
    }

    public static final class Builder {
        private final KeyGenParameterSpec made;

        public Builder(String alias, int purposes) {
            made = new KeyGenParameterSpec(alias, purposes);
        }

        public Builder setBlockModes(String... modes) {
            made.modes = modes;
            return this;
        }

        public Builder setEncryptionPaddings(String... paddings) {
            made.paddings = paddings;
            return this;
        }

        public Builder setKeySize(int bits) {
            made.size = bits;
            return this;
        }

        public KeyGenParameterSpec build() {
            return made;
        }
    }
}
