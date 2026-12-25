package com.xifo.servercontrol;

import android.app.PendingIntent;
import android.app.job.JobInfo;
import android.app.job.JobParameters;
import android.app.job.JobScheduler;
import android.app.job.JobService;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;

/** Every few hours: ask Termux whether GitHub has a newer server (and let it install one if that is switched on). */
public class UpdateJob extends JobService {
    static final int JOB_ID = 4242;
    static final long EVERY = 4L * 60 * 60 * 1000;
    static final String RESULT = "com.xifo.servercontrol.UPDATE_RESULT";

    @Override
    public boolean onStartJob(JobParameters params) {
        if (!getSharedPreferences("xifo", MODE_PRIVATE).getBoolean("notify", true)) {
            return false;
        }
        try {
            Intent back = new Intent(this, UpdateReceiver.class).setAction(RESULT);
            PendingIntent reply = PendingIntent.getBroadcast(this, 7, back, PendingIntent.FLAG_UPDATE_CURRENT | Termux.mutable());
            Termux.send(this, new String[] { "update-check", "--auto" }, reply, true);
        } catch (Throwable notReachable) {
            // Termux isn't running and Android won't let it be started from here: the next run tries again
        }
        return false; // Termux does the rest; the answer goes to UpdateReceiver
    }

    @Override
    public boolean onStopJob(JobParameters params) {
        return false;
    }

    static void schedule(Context c, boolean on) {
        JobScheduler js = (JobScheduler) c.getSystemService(Context.JOB_SCHEDULER_SERVICE);
        if (js == null) {
            return;
        }
        if (!on) {
            js.cancel(JOB_ID);
            return;
        }
        for (JobInfo existing : js.getAllPendingJobs()) {
            if (existing.getId() == JOB_ID) {
                return; // already planned
            }
        }
        try {
            js.schedule(new JobInfo.Builder(JOB_ID, new ComponentName(c, UpdateJob.class))
                    .setPeriodic(EVERY)
                    .setRequiredNetworkType(JobInfo.NETWORK_TYPE_ANY)
                    .setPersisted(true)
                    .build());
        } catch (RuntimeException refused) {
            // Android said no to waiting for a network (or to keeping the job after a reboot): plan the check
            // without those; the check itself just finds no network if there is none. Never worth a crash.
            try {
                js.schedule(new JobInfo.Builder(JOB_ID, new ComponentName(c, UpdateJob.class))
                        .setPeriodic(EVERY)
                        .build());
            } catch (RuntimeException stillRefused) {
                // no background check then; the Updates card still checks when opened
            }
        }
    }
}
