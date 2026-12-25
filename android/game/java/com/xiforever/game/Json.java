package com.xiforever.game;

import java.io.IOException;
import java.io.Reader;
import java.io.StringReader;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/*
 * A small strict JSON reader for the Hub's replies and the game files list.
 * Objects become Map<String, Object>, arrays List<Object>, whole numbers Long,
 * other numbers Double, and null the NULL object. Anything malformed, too
 * deep or left over after the value is an IOException. It uses nothing from
 * Android, so the same code runs in the tests on a PC.
 */
final class Json {
    static final Object NULL = new Object();
    private static final int MAX_DEPTH = 24;

    private final Reader in;
    private int peeked = -2;
    private int depth;

    private Json(Reader in) {
        this.in = in;
    }

    static Object parse(String text) throws IOException {
        return parse(new StringReader(text));
    }

    static Object parse(Reader reader) throws IOException {
        Json j = new Json(reader);
        Object value = j.value();
        j.space();
        if (j.peek() != -1)
            throw new IOException("Text after the JSON value");
        return value;
    }

    /* The object at the top of a reply, or an IOException. */
    @SuppressWarnings("unchecked")
    static Map<String, Object> object(String text) throws IOException {
        Object value = parse(text);
        if (!(value instanceof Map))
            throw new IOException("Expected a JSON object");
        return (Map<String, Object>) value;
    }

    @SuppressWarnings("unchecked")
    static Map<String, Object> map(Object value) {
        return value instanceof Map ? (Map<String, Object>) value : null;
    }

    @SuppressWarnings("unchecked")
    static List<Object> list(Object value) {
        return value instanceof List ? (List<Object>) value : null;
    }

    /* A string field with no escapes left to misread, or null. */
    static String text(Map<String, Object> o, String key) {
        Object v = o == null ? null : o.get(key);
        return v instanceof String ? (String) v : null;
    }

    /* A whole number field within [min, max], or -1. */
    static long number(Map<String, Object> o, String key, long min, long max) {
        Object v = o == null ? null : o.get(key);
        if (!(v instanceof Long))
            return -1;
        long n = (Long) v;
        return n < min || n > max ? -1 : n;
    }

    static boolean yes(Map<String, Object> o, String key) {
        return o != null && Boolean.TRUE.equals(o.get(key));
    }

    /* A JSON string literal for text the app itself made. */
    static String quote(String s) {
        StringBuilder b = new StringBuilder(s.length() + 2).append('"');
        for (int i = 0; i < s.length(); i++) {
            char c = s.charAt(i);
            if (c == '"' || c == '\\')
                b.append('\\').append(c);
            else if (c < 0x20 || c == 0x7f)
                b.append(String.format("\\u%04x", (int) c));
            else
                b.append(c);
        }
        return b.append('"').toString();
    }

    private int peek() throws IOException {
        if (peeked == -2)
            peeked = in.read();
        return peeked;
    }

    private int take() throws IOException {
        int c = peek();
        peeked = -2;
        return c;
    }

    private void space() throws IOException {
        for (int c = peek(); c == ' ' || c == '\t' || c == '\n' || c == '\r'; c = peek())
            take();
    }

    private void expect(String word) throws IOException {
        for (int i = 0; i < word.length(); i++)
            if (take() != word.charAt(i))
                throw new IOException("Malformed JSON");
    }

    private Object value() throws IOException {
        space();
        int c = peek();
        if (c == '{')
            return object();
        if (c == '[')
            return array();
        if (c == '"')
            return string();
        if (c == 't') {
            expect("true");
            return Boolean.TRUE;
        }
        if (c == 'f') {
            expect("false");
            return Boolean.FALSE;
        }
        if (c == 'n') {
            expect("null");
            return NULL;
        }
        if (c == '-' || (c >= '0' && c <= '9'))
            return number();
        throw new IOException("Malformed JSON");
    }

    private Map<String, Object> object() throws IOException {
        if (++depth > MAX_DEPTH)
            throw new IOException("JSON nested too deep");
        Map<String, Object> out = new LinkedHashMap<>();
        take();
        space();
        if (peek() == '}') {
            take();
            depth--;
            return out;
        }
        for (;;) {
            space();
            if (peek() != '"')
                throw new IOException("Malformed JSON");
            String key = string();
            space();
            if (take() != ':')
                throw new IOException("Malformed JSON");
            if (out.put(key, value()) != null)
                throw new IOException("A JSON key appears twice");
            space();
            int c = take();
            if (c == '}')
                break;
            if (c != ',')
                throw new IOException("Malformed JSON");
        }
        depth--;
        return out;
    }

    private List<Object> array() throws IOException {
        if (++depth > MAX_DEPTH)
            throw new IOException("JSON nested too deep");
        List<Object> out = new ArrayList<>();
        take();
        space();
        if (peek() == ']') {
            take();
            depth--;
            return out;
        }
        for (;;) {
            out.add(value());
            space();
            int c = take();
            if (c == ']')
                break;
            if (c != ',')
                throw new IOException("Malformed JSON");
        }
        depth--;
        return out;
    }

    private String string() throws IOException {
        StringBuilder b = new StringBuilder();
        take();
        for (;;) {
            int c = take();
            if (c == '"')
                return b.toString();
            if (c < 0x20)
                throw new IOException("Malformed JSON string");
            if (c != '\\') {
                b.append((char) c);
                continue;
            }
            c = take();
            switch (c) {
            case '"':
            case '\\':
            case '/':
                b.append((char) c);
                break;
            case 'b':
                b.append('\b');
                break;
            case 'f':
                b.append('\f');
                break;
            case 'n':
                b.append('\n');
                break;
            case 'r':
                b.append('\r');
                break;
            case 't':
                b.append('\t');
                break;
            case 'u': {
                int code = 0;
                for (int i = 0; i < 4; i++) {
                    int h = Character.digit(take(), 16);
                    if (h < 0)
                        throw new IOException("Malformed JSON string");
                    code = code << 4 | h;
                }
                b.append((char) code);
                break;
            }
            default:
                throw new IOException("Malformed JSON string");
            }
        }
    }

    private Object number() throws IOException {
        StringBuilder b = new StringBuilder();
        boolean whole = true;
        if (peek() == '-')
            b.append((char) take());
        int digits = 0;
        for (int c = peek(); c >= '0' && c <= '9'; c = peek(), digits++)
            b.append((char) take());
        if (digits == 0 || (digits > 1 && b.charAt(b.length() - digits) == '0'))
            throw new IOException("Malformed JSON number");
        if (peek() == '.') {
            whole = false;
            b.append((char) take());
            digits = 0;
            for (int c = peek(); c >= '0' && c <= '9'; c = peek(), digits++)
                b.append((char) take());
            if (digits == 0)
                throw new IOException("Malformed JSON number");
        }
        if (peek() == 'e' || peek() == 'E') {
            whole = false;
            b.append((char) take());
            if (peek() == '+' || peek() == '-')
                b.append((char) take());
            digits = 0;
            for (int c = peek(); c >= '0' && c <= '9'; c = peek(), digits++)
                b.append((char) take());
            if (digits == 0)
                throw new IOException("Malformed JSON number");
        }
        try {
            if (whole && b.length() <= 18)
                return Long.valueOf(b.toString());
            return Double.valueOf(b.toString());
        } catch (NumberFormatException e) {
            throw new IOException("Malformed JSON number");
        }
    }
}
