package android.content;

import android.net.Uri;

import java.util.HashMap;
import java.util.Map;

public class Intent {
    public static final int FLAG_ACTIVITY_CLEAR_TOP = 0x04000000;
    public static final int FLAG_ACTIVITY_SINGLE_TOP = 0x20000000;
    public static final int FLAG_ACTIVITY_NEW_TASK = 0x10000000;

    public String action;
    public Class<?> target;
    public String targetName;       // a page named, not referred to (setClassName)
    public int flags;
    public Uri data;
    public int request;
    public String type;
    public static final String ACTION_OPEN_DOCUMENT = "android.intent.action.OPEN_DOCUMENT";
    public static final String CATEGORY_OPENABLE = "android.intent.category.OPENABLE";

    public Intent addCategory(String category) {
        return this;
    }

    public Intent setType(String type) {
        this.type = type;
        return this;
    }

    public Uri getData() {
        return data;
    }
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

    public Intent putExtra(String name, boolean value) {
        extras.put(name, value);
        return this;
    }

    public Intent setAction(String action) {
        this.action = action;
        return this;
    }

    public ComponentName getComponent() {
        return target == null ? null : new ComponentName(target.getName());
    }

    public String getAction() {
        return action;
    }

    public String getStringExtra(String name) {
        return (String) extras.get(name);
    }

    public boolean getBooleanExtra(String name, boolean otherwise) {
        return (Boolean) extras.getOrDefault(name, otherwise);
    }

    public void removeExtra(String name) {
        extras.remove(name);
    }
}
