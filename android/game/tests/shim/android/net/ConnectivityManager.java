package android.net;

public class ConnectivityManager {
    public static boolean metered;

    public boolean isActiveNetworkMetered() {
        return metered;
    }
}
