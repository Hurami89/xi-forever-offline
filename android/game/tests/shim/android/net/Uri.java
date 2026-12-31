package android.net;

public abstract class Uri {
    public String getLastPathSegment() {
        String s = toString();
        return s.substring(s.lastIndexOf('/') + 1);
    }

    public static Uri parse(final String text) {
        return new Uri() {
            @Override
            public String toString() {
                return text;
            }
        };
    }
}
