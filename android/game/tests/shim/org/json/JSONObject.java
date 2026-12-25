package org.json;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/* A stand-in for Android's own class, as far as the tests' pages use it: it reads JSON text and answers opt...(). */
public class JSONObject {
    private final Map<String, Object> values = new LinkedHashMap<>();
    private String text;
    private int at;

    public JSONObject(String json) throws JSONException {
        text = json;
        skip();
        Object read = value();
        skip();
        if (!(read instanceof JSONObject) || at != text.length())
            throw new JSONException("not a JSON object");
        values.putAll(((JSONObject) read).values);
        text = null;
    }

    private JSONObject() {
    }

    public boolean optBoolean(String name, boolean otherwise) {
        Object v = values.get(name);
        return v instanceof Boolean ? (Boolean) v : otherwise;
    }

    public boolean optBoolean(String name) {
        return optBoolean(name, false);
    }

    public String optString(String name, String otherwise) {
        Object v = values.get(name);
        return v == null || v == NULL ? otherwise : v instanceof Double && ((Double) v) == Math.rint((Double) v)
                ? String.valueOf(((Double) v).longValue()) : String.valueOf(v);
    }

    public String optString(String name) {
        return optString(name, "");
    }

    public int optInt(String name) {
        Object v = values.get(name);
        return v instanceof Double ? (int) (double) (Double) v : 0;
    }

    public JSONArray optJSONArray(String name) {
        Object v = values.get(name);
        return v instanceof JSONArray ? (JSONArray) v : null;
    }

    // ----- reading -----
    private static final Object NULL = new Object();

    private void skip() {
        while (at < text.length() && " \t\r\n".indexOf(text.charAt(at)) >= 0)
            at++;
    }

    private char next() throws JSONException {
        if (at >= text.length())
            throw new JSONException("ends early");
        return text.charAt(at++);
    }

    private Object value() throws JSONException {
        skip();
        char c = next();
        if (c == '{') {
            JSONObject made = new JSONObject();
            skip();
            if (at < text.length() && text.charAt(at) == '}') {
                at++;
                return made;
            }
            while (true) {
                skip();
                if (next() != '"')
                    throw new JSONException("a name was expected");
                String name = string();
                skip();
                if (next() != ':')
                    throw new JSONException(": was expected");
                made.values.put(name, value());
                skip();
                char after = next();
                if (after == '}')
                    return made;
                if (after != ',')
                    throw new JSONException(", was expected");
            }
        }
        if (c == '[') {
            List<Object> items = new ArrayList<>();
            skip();
            if (at < text.length() && text.charAt(at) == ']') {
                at++;
                return new JSONArray(items);
            }
            while (true) {
                items.add(value());
                skip();
                char after = next();
                if (after == ']')
                    return new JSONArray(items);
                if (after != ',')
                    throw new JSONException(", was expected");
            }
        }
        if (c == '"')
            return string();
        int from = at - 1;
        while (at < text.length() && ",}] \t\r\n".indexOf(text.charAt(at)) < 0)
            at++;
        String word = text.substring(from, at);
        if (word.equals("true"))
            return Boolean.TRUE;
        if (word.equals("false"))
            return Boolean.FALSE;
        if (word.equals("null"))
            return NULL;
        try {
            return Double.valueOf(word);
        } catch (NumberFormatException e) {
            throw new JSONException("not a value: " + word);
        }
    }

    private String string() throws JSONException {
        StringBuilder out = new StringBuilder();
        while (true) {
            char c = next();
            if (c == '"')
                return out.toString();
            if (c != '\\') {
                out.append(c);
                continue;
            }
            char e = next();
            if (e == 'n')
                out.append('\n');
            else if (e == 't')
                out.append('\t');
            else if (e == 'r')
                out.append('\r');
            else if (e == 'u') {
                if (at + 4 > text.length())
                    throw new JSONException("ends early");
                out.append((char) Integer.parseInt(text.substring(at, at + 4), 16));
                at += 4;
            } else
                out.append(e);
        }
    }
}
