package android.app;

import android.content.ActivityNotFoundException;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.res.AssetManager;
import android.content.res.Resources;
import android.net.ConnectivityManager;
import android.os.Bundle;
import android.view.View;
import android.view.Window;

import java.io.File;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.LinkedBlockingQueue;

/*
 * A stand-in for the tests (run_tests.py walks the Hub page through with it): it keeps what the page does so a
 * test can look at it. It is not Android: it shows nothing and knows no layout. Everything in tests/shim is such
 * a stand-in and none of it goes into the app. The fields below are the test's handles.
 */
public class Activity extends Context {
    /* the phone, as the test sets it up */
    public static File filesRoot, assetsRoot;
    public static boolean storagePermission, noSettingsScreen, noNotificationManager;
    public static final Map<String, Map<String, String>> preferences = new HashMap<>();
    public static final Set<String> failingPreferences = new HashSet<>();
    /* what a page posted to the main thread from another one */
    public static final LinkedBlockingQueue<Runnable> posted = new LinkedBlockingQueue<>();
    public static Thread main;
    public static final int RESULT_OK = -1, RESULT_CANCELED = 0;
    /* the files a picker can hand over, by their uri: a name and the bytes */
    public static final Map<String, Object[]> documents = new HashMap<>();
    public final List<Intent> picked = new ArrayList<>();

    /* what this page did */
    public final List<Intent> started = new ArrayList<>();
    public final List<Intent> servicesStarted = new ArrayList<>(), servicesStopped = new ArrayList<>();
    public int taskRemovals;
    public final List<String[]> permissionRequests = new ArrayList<>();
    public final Window window = new Window();
    public View content;
    public boolean finished, destroyed;
    private Intent intent = new Intent();

    protected void onCreate(Bundle state) {
    }

    protected void onResume() {
    }

    protected void onPause() {
    }

    protected void onNewIntent(Intent intent) {
    }

    public Intent getIntent() {
        return intent;
    }

    public void setIntent(Intent intent) {
        this.intent = intent;
    }

    protected void onDestroy() {
        destroyed = true;
    }

    public void onConfigurationChanged(android.content.res.Configuration config) {
    }

    public void onBackPressed() {
        finished = true;
    }

    public void setContentView(View view) {
        content = view;
    }

    public void runOnUiThread(Runnable action) {
        if (Thread.currentThread() == main)
            action.run();
        else
            posted.add(action);
    }

    public boolean isFinishing() {
        return finished;
    }

    public boolean isDestroyed() {
        return destroyed;
    }

    public Window getWindow() {
        return window;
    }

    @Override
    public Resources getResources() {
        return new Resources();
    }

    @Override
    public AssetManager getAssets() {
        return new AssetManager(assetsRoot);
    }

    public File getExternalFilesDir(String type) {
        return filesRoot;
    }

    @Override
    public File getNoBackupFilesDir() {
        return filesRoot;
    }

    public String getPackageName() {
        return "com.xiforever.game";
    }

    public Object getSystemService(String name) {
        return Context.CONNECTIVITY_SERVICE.equals(name) ? new ConnectivityManager()
                : Context.INPUT_METHOD_SERVICE.equals(name) ? new android.view.inputmethod.InputMethodManager() : null;
    }

    @Override
    public <T> T getSystemService(Class<T> type) {
        if (type == NotificationManager.class && !noNotificationManager)
            return type.cast(new NotificationManager());
        return null;
    }

    public int checkSelfPermission(String permission) {
        return storagePermission ? 0 : -1;
    }

    public void requestPermissions(String[] permissions, int request) {
        permissionRequests.add(permissions);
    }

    public void startActivityForResult(Intent intent, int request) {
        intent.request = request;
        picked.add(intent);
    }

    protected void onActivityResult(int request, int result, Intent data) {
    }

    public android.content.ContentResolver getContentResolver() {
        return new android.content.ContentResolver();
    }

    public void startActivity(Intent intent) {
        if (noSettingsScreen && (intent.data != null
                || android.provider.Settings.ACTION_APP_NOTIFICATION_SETTINGS.equals(intent.action)))
            throw new ActivityNotFoundException();
        started.add(intent);
    }

    public void finish() {
        finished = true;
    }

    public void finishAndRemoveTask() {
        taskRemovals++;
        finish();
    }

    public android.content.ComponentName startService(Intent intent) {
        servicesStarted.add(intent);
        return intent.getComponent();
    }

    public android.content.ComponentName startForegroundService(Intent intent) {
        return startService(intent);
    }

    public boolean stopService(Intent intent) {
        servicesStopped.add(intent);
        return true;
    }

    @Override
    public SharedPreferences getSharedPreferences(final String name, int mode) {
        Map<String, String> held = preferences.get(name);
        if (held == null)
            preferences.put(name, held = new HashMap<>());
        final Map<String, String> values = held;
        return new SharedPreferences() {
            @Override
            public String getString(String key, String otherwise) {
                String v = values.get(key);
                return v == null ? otherwise : v;
            }

            @Override
            public Editor edit() {
                final Map<String, String> next = new HashMap<>(values);
                return new Editor() {
                    @Override
                    public Editor putString(String key, String value) {
                        next.put(key, value);
                        return this;
                    }

                    @Override
                    public Editor remove(String key) {
                        next.remove(key);
                        return this;
                    }

                    @Override
                    public boolean commit() {
                        if (failingPreferences.contains(name))
                            return false;
                        values.clear();
                        values.putAll(next);
                        return true;
                    }

                    @Override
                    public void apply() {
                        commit();
                    }
                };
            }
        };
    }
}
