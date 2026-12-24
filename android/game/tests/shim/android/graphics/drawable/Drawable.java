package android.graphics.drawable;

/* A stand-in: it keeps what it was made of, for the tests and the page pictures. It draws nothing. */
public abstract class Drawable {
    public int left, top, right, bottom;

    public void setBounds(int left, int top, int right, int bottom) {
        this.left = left;
        this.top = top;
        this.right = right;
        this.bottom = bottom;
    }
}
