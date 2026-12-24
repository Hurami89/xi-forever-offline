package android.view.inputmethod;

import android.os.IBinder;

public final class InputMethodManager {
    /* how often a page put the keyboard away */
    public static int hidden;

    public boolean hideSoftInputFromWindow(IBinder window, int flags) {
        if (window == null)
            return false;
        hidden++;
        return true;
    }
}
