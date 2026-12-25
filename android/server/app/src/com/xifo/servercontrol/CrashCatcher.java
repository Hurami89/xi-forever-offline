package com.xifo.servercontrol;

import android.content.Context;
import android.os.Build;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.PrintWriter;
import java.io.StringWriter;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** Keeps the report of a crash in the app's own files, so the next start can show it (and it can be copied). */
final class CrashCatcher implements Thread.UncaughtExceptionHandler {
    static final String FILE = "last-crash.txt";

    private final Context app;
    private final Thread.UncaughtExceptionHandler previous;

    private CrashCatcher(Context app, Thread.UncaughtExceptionHandler previous) {
        this.app = app;
        this.previous = previous;
    }

    static void install(Context c) {
        Thread.UncaughtExceptionHandler now = Thread.getDefaultUncaughtExceptionHandler();
        if (now instanceof CrashCatcher) {
            return;
        }
        Thread.setDefaultUncaughtExceptionHandler(new CrashCatcher(c.getApplicationContext(), now));
    }

    public void uncaughtException(Thread t, Throwable e) {
        try {
            save(app, "crashed", e);
        } catch (Throwable ignored) {
            // nothing more can be done here
        }
        if (previous != null) {
            previous.uncaughtException(t, e);
        } else {
            System.exit(2);
        }
    }

    /** The report: when, which app and Android, and the error with where it happened. */
    static String report(Context c, String what, Throwable e) {
        StringWriter sw = new StringWriter();
        PrintWriter pw = new PrintWriter(sw);
        String version = "?";
        try {
            version = c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionName;
        } catch (Exception ignored) {
            // keep "?"
        }
        pw.println("XIFO Server " + version + " " + what + " "
                + new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(new Date()));
        pw.println("Android " + Build.VERSION.RELEASE + " (API " + Build.VERSION.SDK_INT + "), "
                + Build.MANUFACTURER + " " + Build.MODEL);
        e.printStackTrace(pw);
        pw.flush();
        return sw.toString();
    }

    static void save(Context c, String what, Throwable e) {
        try {
            FileOutputStream out = new FileOutputStream(new File(c.getFilesDir(), FILE));
            out.write(report(c, what, e).getBytes("UTF-8"));
            out.getFD().sync();
            out.close();
        } catch (Exception ignored) {
            // the report is a help, never a reason to fail
        }
    }

    static String load(Context c) {
        File f = new File(c.getFilesDir(), FILE);
        if (!f.isFile()) {
            return null;
        }
        try {
            FileInputStream in = new FileInputStream(f);
            byte[] buf = new byte[(int) Math.min(f.length(), 64 * 1024)];
            int n = 0;
            while (n < buf.length) {
                int k = in.read(buf, n, buf.length - n);
                if (k < 0) {
                    break;
                }
                n += k;
            }
            in.close();
            return new String(buf, 0, n, "UTF-8");
        } catch (Exception e) {
            return null;
        }
    }

    static void clear(Context c) {
        new File(c.getFilesDir(), FILE).delete();
    }
}
