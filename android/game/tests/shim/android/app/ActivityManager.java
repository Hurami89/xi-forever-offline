package android.app;

import java.util.ArrayList;
import java.util.List;

public final class ActivityManager {
    public static final List<RunningAppProcessInfo> running = new ArrayList<>();

    public static final class RunningAppProcessInfo {
        public int pid, uid;
        public String processName;
    }

    public List<RunningAppProcessInfo> getRunningAppProcesses() {
        return running;
    }
}
