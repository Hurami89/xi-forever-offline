package android.content.res;

public final class Configuration {
    public static final int ORIENTATION_PORTRAIT = 1, ORIENTATION_LANDSCAPE = 2;
    /* the phone as the test holds it */
    public static final Configuration current = new Configuration();
    public int orientation = ORIENTATION_PORTRAIT;
}
