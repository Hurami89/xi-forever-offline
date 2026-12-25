package com.xifo.servercontrol;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.Bundle;

import org.json.JSONObject;

/** Termux's answer to the background update check: tells the user once per new version. */
public class UpdateReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context c, Intent intent) {
        Bundle b = intent.getBundleExtra("result");
        if (b == null) {
            return;
        }
        String out = b.getString("stdout");
        if (out == null || out.contains("XIFO_UPDATING")) {
            return;
        }
        JSONObject o = null;
        String[] lines = out.split("\n");
        for (int i = lines.length - 1; i >= 0 && o == null; i--) {
            String l = lines[i].trim();
            if (l.startsWith("{")) {
                try {
                    o = new JSONObject(l);
                } catch (Exception ignored) {
                    return;
                }
            }
        }
        if (o == null || !o.optBoolean("ok")) {
            return;
        }
        SharedPreferences sp = c.getSharedPreferences("xifo", Context.MODE_PRIVATE);
        String current = o.optString("current");
        String latest = o.optString("latest");
        String message = o.optString("message", "");
        String about = message.isEmpty() ? "" : " (" + message + ")";

        // an update that started by itself earlier has finished
        String installing = sp.getString("installing", "");
        if (!installing.isEmpty() && installing.equals(current)) {
            Notifier.show(c, Notifier.INSTALLED, "Server updated",
                    "The phone server now runs version " + current + ". Friends who join need the same XI: Forever Offline version.");
            sp.edit().remove("installing").apply();
        }
        if (!o.optBoolean("available")) {
            return;
        }
        if (out.contains("XIFO_AUTO_UPDATE_STARTED")) {
            Notifier.show(c, Notifier.AVAILABLE, "Updating the server",
                    "Installing version " + latest + about + ". A backup was saved first.");
            sp.edit().putString("installing", latest).putString("notified", latest).apply();
        } else if (!latest.equals(sp.getString("notified", ""))) {
            Notifier.show(c, Notifier.AVAILABLE, "Server update available",
                    "Version " + latest + about + " is on GitHub. Tap to open XIFO Server and update.");
            sp.edit().putString("notified", latest).apply();
        }
    }
}
