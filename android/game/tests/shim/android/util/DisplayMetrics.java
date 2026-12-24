package android.util;

public class DisplayMetrics {
    /* the phone's screen as the test sets it: one dp is one pixel, so a page picture is drawn in dp */
    public static final DisplayMetrics current = new DisplayMetrics();
    public float density = 1f, scaledDensity = 1f;
    public int widthPixels = 412, heightPixels = 915;
}
