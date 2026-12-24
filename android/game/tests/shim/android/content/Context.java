package android.content;

public abstract class Context {
    public static final int MODE_PRIVATE = 0;
    public static final String CONNECTIVITY_SERVICE = "connectivity";

    public abstract SharedPreferences getSharedPreferences(String name, int mode);
}
