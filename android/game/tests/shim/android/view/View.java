package android.view;

import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;

/* A stand-in: it keeps what was set, for the tests and the page pictures, and draws nothing. */
public class View {
    public static final int VISIBLE = 0, INVISIBLE = 4, GONE = 8;

    public interface OnClickListener {
        void onClick(View v);
    }

    public ViewGroup parent;
    public ViewGroup.LayoutParams params;
    public Drawable background;
    public int padLeft, padTop, padRight, padBottom, minWidth, minHeight;
    public float rotation, alpha = 1f, elevation;
    public boolean clip, fits;
    public CharSequence description;
    private int visibility = VISIBLE;
    private OnClickListener click;
    private boolean selected, enabled = true;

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

    public boolean hasOnClickListeners() {
        return click != null;
    }

    public boolean performClick() {
        if (click == null)
            return false;
        click.onClick(this);
        return true;
    }

    public void setSelected(boolean selected) {
        this.selected = selected;
    }

    public boolean isSelected() {
        return selected;
    }

    public void setEnabled(boolean enabled) {
        this.enabled = enabled;
    }

    public boolean isEnabled() {
        return enabled;
    }

    public void setLayoutParams(ViewGroup.LayoutParams params) {
        if (params == null)
            throw new NullPointerException("Layout parameters cannot be null");
        this.params = params;
    }

    public ViewGroup.LayoutParams getLayoutParams() {
        return params;
    }

    public void requestLayout() {
    }

    public void setPadding(int left, int top, int right, int bottom) {
        padLeft = left;
        padTop = top;
        padRight = right;
        padBottom = bottom;
    }

    public void setBackgroundColor(int colour) {
        background = new ColorDrawable(colour);
    }

    public void setBackground(Drawable background) {
        this.background = background;
    }

    public void setBackgroundTintList(ColorStateList tint) {
    }

    public void setFitsSystemWindows(boolean fits) {
        this.fits = fits;
    }

    public void setMinimumWidth(int width) {
        minWidth = width;
    }

    public void setMinimumHeight(int height) {
        minHeight = height;
    }

    public void setRotation(float degrees) {
        rotation = degrees;
    }

    public void setAlpha(float alpha) {
        this.alpha = alpha;
    }

    public void setElevation(float elevation) {
        this.elevation = elevation;
    }

    public void setClipToOutline(boolean clip) {
        this.clip = clip;
    }

    public void setContentDescription(CharSequence description) {
        this.description = description;
    }

    public void setFocusable(boolean focusable) {
    }

    /* how often focus was asked for; a stand-in has no focus to give */
    public int focusRequests;

    public boolean requestFocus() {
        focusRequests++;
        return false;
    }

    public boolean clickable;

    public void setClickable(boolean clickable) {
        this.clickable = clickable;
    }

    /* What a phone gives a view that is on screen. */
    public android.os.IBinder getWindowToken() {
        return TOKEN;
    }

    private static final android.os.IBinder TOKEN = new android.os.IBinder() {
    };
}
