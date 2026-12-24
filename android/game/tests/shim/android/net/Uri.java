package android.net;

public abstract class Uri {
    public static Uri parse(final String text) {
        return new Uri() {
            @Override
            public String toString() {
                return text;
            }
        };
    }
}
