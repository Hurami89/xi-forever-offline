package android.view;

public class Window {
    public int flags, statusBarColor, navigationBarColor;

    public void addFlags(int add) {
        flags |= add;
    }

    public void clearFlags(int clear) {
        flags &= ~clear;
    }

    public void setStatusBarColor(int colour) {
        statusBarColor = colour;
    }

    public void setNavigationBarColor(int colour) {
        navigationBarColor = colour;
    }
}
