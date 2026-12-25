package android.view;

import android.content.Context;

import java.util.ArrayList;
import java.util.List;

public class ViewGroup extends View {
    public static class LayoutParams {
        public static final int MATCH_PARENT = -1, WRAP_CONTENT = -2;
        public int width, height;

        public LayoutParams(int width, int height) {
            this.width = width;
            this.height = height;
        }
    }

    public static class MarginLayoutParams extends LayoutParams {
        public int leftMargin, topMargin, rightMargin, bottomMargin;

        public MarginLayoutParams(int width, int height) {
            super(width, height);
        }

        public void setMargins(int left, int top, int right, int bottom) {
            leftMargin = left;
            topMargin = top;
            rightMargin = right;
            bottomMargin = bottom;
        }
    }

    private final List<View> children = new ArrayList<>();

    public ViewGroup(Context context) {
        super(context);
    }

    /* What a child gets when it is added without saying how it wants to be laid out. */
    protected LayoutParams generateDefaultLayoutParams() {
        return new LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
    }

    public void addView(View child) {
        addView(child, -1);
    }

    public void addView(View child, int index) {
        if (child == null || child.parent != null)
            throw new IllegalStateException("The specified child already has a parent");
        if (child.params == null)
            child.params = generateDefaultLayoutParams();
        child.parent = this;
        if (index < 0)
            children.add(child);
        else
            children.add(index, child);
    }

    public void addView(View child, LayoutParams params) {
        if (params == null)
            throw new NullPointerException("params");
        child.params = params;
        addView(child, -1);
    }

    public void removeView(View child) {
        if (children.remove(child))
            child.parent = null;
    }

    public void removeAllViews() {
        for (View child : children)
            child.parent = null;
        children.clear();
    }

    public int getChildCount() {
        return children.size();
    }

    public View getChildAt(int index) {
        return children.get(index);
    }

    public int indexOfChild(View child) {
        return children.indexOf(child);
    }
}
