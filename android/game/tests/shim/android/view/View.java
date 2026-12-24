package android.view;

import android.content.Context;
import android.content.res.ColorStateList;

/* A stand-in: it keeps what was set and draws nothing. */
public class View {
    public static final int VISIBLE = 0, INVISIBLE = 4, GONE = 8;

    public interface OnClickListener {
        void onClick(View v);
    }

    public ViewGroup parent;
    private int visibility = VISIBLE;
    private OnClickListener click;

    public View(Context context) {
        if (context == null)
            throw new NullPointerException("context");
    }

    public void setVisibility(int visibility) {
        if (visibility != VISIBLE && visibility != INVISIBLE && visibility != GONE)
            throw new IllegalArgumentException("visibility");
        this.visibility = visibility;
    }

    public int getVisibility() {
        return visibility;
    }

    /* On screen: this view and everything it sits in is visible. */
    public boolean isShown() {
        for (View v = this; v != null; v = v.parent)
            if (v.visibility != VISIBLE)
                return false;
        return true;
    }

    public void setOnClickListener(OnClickListener l) {
        click = l;
    }

    public boolean performClick() {
        if (click == null)
            return false;
        click.onClick(this);
        return true;
    }

    public void setPadding(int left, int top, int right, int bottom) {
    }

    public void setBackgroundColor(int colour) {
    }

    public void setBackgroundTintList(ColorStateList tint) {
    }

    public void setFitsSystemWindows(boolean fits) {
    }
}
