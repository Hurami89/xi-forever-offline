"""Exercise My World's generated lifecycle methods without a phone or Termux."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import xifoserver


def program():
    source = xifoserver.java()["MainActivity.java"]

    def method(name):
        start = source.index("    protected void " + name + "(")
        return source[start:source.index("\n    }", start) + 6]

    start = source.index("    private boolean worldBuilt;")
    dispatch = source[start:source.index("\n    }", start) + 6]
    assert source.count("postToWorld(new Runnable() {") == 6
    return """
class Activity {
    static class Bundle {}
    void onCreate(Bundle saved) {}
    void onResume() {}
    void onDestroy() {}
}
class MainActivity extends Activity {
    static class Handler {
        java.util.Set<Runnable> pending = new java.util.HashSet<>();
        Handler(int looper) {}
        void postDelayed(Runnable action, int delay) { pending.add(action); }
        void post(Runnable action) { pending.add(action); }
        void removeCallbacks(Runnable action) { pending.remove(action); }
    }
    static class Looper { static int getMainLooper() { return 1; } }
    static class CrashCatcher {
        static void install(MainActivity page) {}
        static String load(MainActivity page) { return page.previous ? "failed" : null; }
        static void save(MainActivity page, String what, RuntimeException cause) {}
    }
    static class ApkProvider { static String dir(MainActivity page) { throw new AssertionError(); } }
    final int MODE_PRIVATE = 0;
    final Handler ui = new Handler(1);
    final Runnable autoRefresh = () -> {}, setupPoll = () -> {}, updatePoll = () -> {};
    boolean previous, failed, safe, built, resumed, pendingInstall, ready, updating, finishing, destroyed;
    boolean isFinishing() { return finishing; }
    boolean isDestroyed() { return destroyed; }
    int checks, updates, replies;
    String termuxFile;
    MainActivity getSharedPreferences(String source, int mode) { return this; }
    boolean getBoolean(String key, boolean def) { return previous; }
    MainActivity edit() { return this; }
    MainActivity putBoolean(String key, boolean value) { return this; }
    void commit() {}
    void apply() {}
    void showSafeCrashScreen(String error) { safe = true; }
    void showCrashDialog(String error) {}
    void build(Bundle saved) {
        if (failed) throw new RuntimeException("fixture");
        built = true;
        for (Runnable task : new Runnable[]{setupPoll, updatePoll, autoRefresh}) ui.postDelayed(task, 1);
    }
    boolean termuxInstalled() { return false; }
    boolean canInstallApps() { return false; }
    void installTermux() { throw new AssertionError(); }
    void refreshStatus() { ++updates; }
    void checkReady() {
        if (!built) throw new AssertionError("the error page has no setup controls");
        ++checks;
    }
""" + dispatch + method("onCreate").replace("android.content.SharedPreferences", "MainActivity") + \
        method("onResume") + method("onDestroy") + """
    public static void main(String[] args) {
        MainActivity page = new MainActivity();
        page.previous = args[0].equals("previous");
        page.failed = args[0].equals("build");
        page.onCreate(new Bundle());
        page.onResume();
        if (page.previous || page.failed) {
            assert page.safe && !page.built && page.checks == 0 && page.updates == 0;
        } else {
            assert page.built && page.checks == 1;
            page.ready = true;
            page.onResume();
            assert page.updates == 1;
        }
        page.postToWorld(() -> ++page.replies);
        Runnable reply = null;
        for (Runnable task : page.ui.pending) {
            if (task != page.setupPoll && task != page.updatePoll && task != page.autoRefresh)
                reply = task;
        }
        assert reply != null;
        page.ui.pending.remove(reply);
        reply.run();
        assert page.replies == (page.built ? 1 : 0);
        page.finishing = true;
        reply.run();
        page.finishing = false;
        page.onDestroy();
        page.destroyed = true;
        reply.run();
        assert page.replies == (page.built ? 1 : 0);
        assert page.ui.pending.isEmpty() : "the previous page still owns scheduled work";
    }
}
"""


class WorldLifecycle(unittest.TestCase):
    def test_error_page_and_recreation(self):
        def tool(name):
            return shutil.which(name) or Path(os.environ["JAVA_HOME"]) / "bin" / name

        with tempfile.TemporaryDirectory() as work:
            (Path(work) / "MainActivity.java").write_text(program(), encoding="utf-8")
            subprocess.run([tool("javac"), "-encoding", "UTF-8", "MainActivity.java"], cwd=work, check=True)
            for case in ("previous", "build", "normal"):
                with self.subTest(case=case):
                    subprocess.run([tool("java"), "-ea", "-cp", ".", "MainActivity", case], cwd=work, check=True)


if __name__ == "__main__":
    unittest.main()
