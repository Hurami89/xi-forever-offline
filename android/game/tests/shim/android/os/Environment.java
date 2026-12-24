package android.os;

import java.io.File;

public class Environment {
    public static boolean manager;
    public static File storage;

    public static boolean isExternalStorageManager() {
        return manager;
    }

    public static File getExternalStorageDirectory() {
        return storage;
    }
}
