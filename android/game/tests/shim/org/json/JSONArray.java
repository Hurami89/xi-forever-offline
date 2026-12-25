package org.json;

import java.util.List;

/* A stand-in for Android's own class, as far as the tests' pages use it. */
public class JSONArray {
    final List<Object> items;

    JSONArray(List<Object> items) {
        this.items = items;
    }

    public int length() {
        return items.size();
    }

    public JSONObject optJSONObject(int index) {
        Object v = index >= 0 && index < items.size() ? items.get(index) : null;
        return v instanceof JSONObject ? (JSONObject) v : null;
    }
}
