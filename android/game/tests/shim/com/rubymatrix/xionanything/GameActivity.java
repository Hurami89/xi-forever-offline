package com.rubymatrix.xionanything;

import android.app.Activity;

/* A stand-in for the tests: only the names the Hub page hands the game its sign-in with. apply.py checks that
 * the real GameActivity still has them. */
public class GameActivity extends Activity {
    public boolean backgroundGameplay;

    public void setBackgroundGameplay(boolean enabled) {
        backgroundGameplay = enabled;
    }

    public static final String EXTRA_BUILD = "com.rubymatrix.xionanything.BUILD";
    public static final String EXTRA_ARGS = "com.rubymatrix.xionanything.ARGS";
    public static final String EXTRA_ENV = "com.rubymatrix.xionanything.ENV";
}
