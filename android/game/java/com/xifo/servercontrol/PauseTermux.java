package com.xifo.servercontrol;

import android.content.Context;

/** Launch the phone tools' pause bridge through the same Termux service as Status. */
public final class PauseTermux {
    private PauseTermux() {}

    public static void open(Context context, int port, String bridgeKey, String appKey, String login)
            throws Exception {
        try {
            // Probe from the resumed game, using the same service start as the phone-world page.
            Termux.send(context, new String[] {"pause-bridge", Integer.toString(port), bridgeKey, appKey, login},
                    null, false);
        } catch (Throwable e) {
            if (e instanceof Error)
                throw (Error) e;
            throw new java.io.IOException("Termux pause bridge could not start", e);
        }
    }
}
