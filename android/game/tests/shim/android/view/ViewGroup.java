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
    }

    private final List<View> children = new ArrayList<>();

    public ViewGroup(Context context) {
        super(context);
    }

    public void addView(View child) {
        if (child == null || child.parent != null)
            throw new IllegalStateException("The specified child already has a parent");
        child.parent = this;
        children.add(child);
    }

    public void addView(View child, LayoutParams params) {
        if (params == null)
            throw new NullPointerException("params");
        addView(child);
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
}
