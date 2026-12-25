package android.graphics.drawable;

public class GradientDrawable extends Drawable {
    public enum Orientation {
        TOP_BOTTOM, LEFT_RIGHT
    }

    public static final int RECTANGLE = 0, OVAL = 1;
    public Orientation orientation;
    public int[] colors;
    public int color, strokeWidth, strokeColor, shape = RECTANGLE;
    public float radius;
    public float[] radii;

    public GradientDrawable() {
    }

    public GradientDrawable(Orientation orientation, int[] colors) {
        if (orientation == null || colors == null || colors.length < 2)
            throw new IllegalArgumentException("a gradient needs a direction and two colours");
        this.orientation = orientation;
        this.colors = colors;
    }

    public void setColor(int color) {
        this.color = color;
        this.colors = null;
    }

    public void setStroke(int width, int color) {
        strokeWidth = width;
        strokeColor = color;
    }

    public void setCornerRadius(float radius) {
        this.radius = radius;
        this.radii = null;
    }

    /* top-left, top-right, bottom-right, bottom-left, each as x and y */
    public void setCornerRadii(float[] radii) {
        if (radii != null && radii.length != 8)
            throw new ArrayIndexOutOfBoundsException("eight radii");
        this.radii = radii;
    }

    public void setShape(int shape) {
        this.shape = shape;
    }

    public int width = -1, height = -1;

    /* the size the shape has by itself, where nothing else gives it one */
    public void setSize(int width, int height) {
        this.width = width;
        this.height = height;
    }
}
