package android.content.res;

import android.util.DisplayMetrics;

public class Resources {
    public DisplayMetrics getDisplayMetrics() {
        return DisplayMetrics.current;
    }

    public Configuration getConfiguration() {
        return Configuration.current;
    }
}
