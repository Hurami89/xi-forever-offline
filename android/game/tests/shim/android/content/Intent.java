package android.content;

import android.net.Uri;

import java.util.HashMap;
import java.util.Map;

public class Intent {
    public static final int FLAG_ACTIVITY_CLEAR_TOP = 0x04000000;
    public static final int FLAG_ACTIVITY_SINGLE_TOP = 0x20000000;

    public String action;
    public Class<?> target;
    public String targetName;       // a page named, not referred to (setClassName)
    public int flags;
    public Uri data;
    public final Map<String, Object> extras = new HashMap<>();

    public Intent() {
    }

    public Intent(Context from, Class<?> target) {
        this.target = target;
    }

    public Intent setClassName(Context from, String name) {
        targetName = name;
        return this;
    }

    public Intent addFlags(int more) {
        flags |= more;
        return this;
    }

    public Intent(String action) {
        this.action = action;
    }

    public Intent(String action, Uri data) {
        this.action = action;
        this.data = data;
    }

    public Intent putExtra(String name, String value) {
        extras.put(name, value);
        return this;
    }

    public Intent putExtra(String name, String[] value) {
        extras.put(name, value);
        return this;
    }
}
