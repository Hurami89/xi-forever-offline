package android.content;

import android.net.Uri;

import java.util.HashMap;
import java.util.Map;

public class Intent {
    public String action;
    public Class<?> target;
    public Uri data;
    public final Map<String, Object> extras = new HashMap<>();

    public Intent(Context from, Class<?> target) {
        this.target = target;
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
