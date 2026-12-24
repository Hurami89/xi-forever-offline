package android.content;

import android.content.res.AssetManager;
import android.content.res.Resources;

public abstract class Context {
    public static final int MODE_PRIVATE = 0;
    public static final String CONNECTIVITY_SERVICE = "connectivity";
    public static final String INPUT_METHOD_SERVICE = "input_method";

    public abstract SharedPreferences getSharedPreferences(String name, int mode);

    public abstract AssetManager getAssets();

    public abstract Resources getResources();
}
