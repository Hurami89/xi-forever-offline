package android.widget;

import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.text.InputFilter;
import android.util.DisplayMetrics;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;

public class TextView extends View {
    public float textSize = 14, letterSpacing, lineExtra, lineMult = 1;
    public int textColor = 0xFF000000, hintColor = 0xFF808080, gravity = Gravity.TOP | Gravity.START, minLines, inputType,
            compoundPadding;
    public ColorStateList textColors;
    public Typeface typeface = Typeface.DEFAULT;
    public Drawable[] compound = new Drawable[4];
    public boolean allCaps, single, selectable;
    public float shadowRadius, shadowDx, shadowDy;
    public int shadowColor;
    private CharSequence text = "", hint = "";
    private InputFilter[] filters = {};

    public TextView(Context context) {
        super(context);
    }

    public void setText(CharSequence text) {
        String s = text == null ? "" : text.toString();
        for (InputFilter f : filters)
            if (f instanceof InputFilter.LengthFilter && s.length() > ((InputFilter.LengthFilter) f).getMax())
                s = s.substring(0, ((InputFilter.LengthFilter) f).getMax());
        this.text = s;
    }

    public CharSequence getText() {
        return text;
    }

    public void setHint(CharSequence hint) {
        this.hint = hint;
    }

    public CharSequence getHint() {
        return hint;
    }

    public void setFilters(InputFilter[] filters) {
        if (filters == null)
            throw new IllegalArgumentException();
        this.filters = filters;
    }

    public void setTextSize(int unit, float size) {
        if (size <= 0)
            throw new IllegalArgumentException("size");
        textSize = TypedValue.applyDimension(unit, size, DisplayMetrics.current);
    }

    public void setTextColor(int colour) {
        textColor = colour;
        textColors = null;
    }

    public void setTextColor(ColorStateList colours) {
        if (colours == null)
            throw new NullPointerException();
        textColors = colours;
    }

    public void setHintTextColor(int colour) {
        hintColor = colour;
    }

    public void setTypeface(Typeface face) {
        typeface = face == null ? Typeface.DEFAULT : face;
    }

    public void setGravity(int gravity) {
        this.gravity = gravity;
    }

    public void setLetterSpacing(float spacing) {
        letterSpacing = spacing;
    }

    public void setLineSpacing(float extra, float mult) {
        lineExtra = extra;
        lineMult = mult;
    }

    public void setAllCaps(boolean caps) {
        allCaps = caps;
    }

    public void setShadowLayer(float radius, float dx, float dy, int color) {
        shadowRadius = radius;
        shadowDx = dx;
        shadowDy = dy;
        shadowColor = color;
    }

    public void setSingleLine(boolean single) {
        this.single = single;
    }

    public void setMinLines(int lines) {
        minLines = lines;
    }

    public void setInputType(int type) {
        inputType = type;
    }

    public void setTextIsSelectable(boolean selectable) {
        this.selectable = selectable;
    }

    public Drawable cursor;
    public int highlightColor;

    public void setTextCursorDrawable(Drawable cursor) {
        this.cursor = cursor;
    }

    public void setHighlightColor(int colour) {
        highlightColor = colour;
    }

    /* left, top, right, bottom: each is drawn at the size its bounds say */
    public void setCompoundDrawables(Drawable left, Drawable top, Drawable right, Drawable bottom) {
        compound = new Drawable[] {left, top, right, bottom};
    }

    public void setCompoundDrawablePadding(int padding) {
        compoundPadding = padding;
    }
}
