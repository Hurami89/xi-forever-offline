package android.widget;

import android.content.Context;
import android.view.ViewGroup;

public class LinearLayout extends ViewGroup {
    public static final int HORIZONTAL = 0, VERTICAL = 1;

    public static class LayoutParams extends ViewGroup.MarginLayoutParams {
        public float weight;
        public int gravity = -1;

        public LayoutParams(int width, int height) {
            super(width, height);
        }

        public LayoutParams(int width, int height, float weight) {
            super(width, height);
            this.weight = weight;
        }
    }

    /* as on a phone: a row until it is told to be a column */
    public int orientation = HORIZONTAL, gravity;
    public float weightSum;
    /* as on a phone: a row lines its lettering up, which can make it taller, until it is told not to */
    public boolean baselineAligned = true;

    public LinearLayout(Context context) {
        super(context);
    }

    @Override
    protected ViewGroup.LayoutParams generateDefaultLayoutParams() {
        return orientation == VERTICAL
                ? new LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
                : new LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
    }

    public void setOrientation(int orientation) {
        this.orientation = orientation;
    }

    public void setGravity(int gravity) {
        this.gravity = gravity;
    }

    public void setWeightSum(float sum) {
        weightSum = sum;
    }

    public void setBaselineAligned(boolean aligned) {
        baselineAligned = aligned;
    }
}
