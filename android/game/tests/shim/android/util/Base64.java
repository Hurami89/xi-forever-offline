package android.util;

public class Base64 {
    public static final int DEFAULT = 0, NO_WRAP = 2;

    public static byte[] decode(String text, int flags) {
        return java.util.Base64.getDecoder().decode(text);
    }

    public static String encodeToString(byte[] data, int flags) {
        if (flags != NO_WRAP)
            throw new IllegalArgumentException("the stand-in only does NO_WRAP");
        return java.util.Base64.getEncoder().encodeToString(data);
    }
}
