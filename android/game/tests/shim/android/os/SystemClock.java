package android.os;

public final class SystemClock {

    public static long adjustment;

    public static long elapsedRealtime() {
        // Android's clock uses one origin across all processes. Use a shared time base in the fixture.
        return adjustment + System.currentTimeMillis();
    }
}
