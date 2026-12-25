package com.xifo.servercontrol;

import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

/** Sends one xifo-ctl command to Termux's RUN_COMMAND service. The answer comes back through `reply`. */
final class Termux {
    static final String PACKAGE = "com.termux";
    static final String CTL = "/data/data/com.termux/files/usr/bin/xifo-ctl";
    static final String HOME = "/data/data/com.termux/files/home";
    static final int FLAG_MUTABLE = 0x02000000;   // PendingIntent.FLAG_MUTABLE (Android 12)
    static final int FLAG_IMMUTABLE = 0x04000000; // PendingIntent.FLAG_IMMUTABLE (Android 6)

    private Termux() {
    }

    static int mutable() {
        return Build.VERSION.SDK_INT >= 31 ? FLAG_MUTABLE : 0;
    }

    /**
     * fromBackground: try a plain service start first (allowed while Termux itself runs, which it does when its
     * notification shows), then the foreground form. From the app's own screen the foreground form comes first.
     */
    static void send(Context context, String[] args, PendingIntent reply, boolean fromBackground) throws Throwable {
        send(context, CTL, args, reply, fromBackground, "XIFO Server: " + args[0]);
    }

    static final String BASH = "/data/data/com.termux/files/usr/bin/bash";

    /** (1.15) Any program in Termux (bash for the setup's progress and the phone tools update). */
    static void send(Context context, String path, String[] args, PendingIntent reply, boolean fromBackground,
            String label) throws Throwable {
        Intent i = new Intent("com.termux.RUN_COMMAND");
        i.setClassName(PACKAGE, "com.termux.app.RunCommandService");
        i.putExtra("com.termux.RUN_COMMAND_PATH", path);
        i.putExtra("com.termux.RUN_COMMAND_ARGUMENTS", args);
        i.putExtra("com.termux.RUN_COMMAND_WORKDIR", HOME);
        i.putExtra("com.termux.RUN_COMMAND_BACKGROUND", true);
        i.putExtra("com.termux.RUN_COMMAND_COMMAND_LABEL", label);
        i.putExtra("com.termux.RUN_COMMAND_PENDING_INTENT", reply);
        if (fromBackground) {
            try {
                context.startService(i);
                return;
            } catch (IllegalStateException notNow) {
                // Termux isn't running: fall through to the foreground form
            }
        }
        if (Build.VERSION.SDK_INT >= 26) {
            try {
                Context.class.getMethod("startForegroundService", Intent.class).invoke(context, i);
            } catch (java.lang.reflect.InvocationTargetException e) {
                throw e.getCause() != null ? e.getCause() : e;
            }
        } else {
            context.startService(i);
        }
    }
}
