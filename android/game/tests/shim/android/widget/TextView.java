package android.widget;

import android.content.Context;
import android.graphics.Typeface;
import android.text.InputFilter;
import android.view.View;

public class TextView extends View {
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
    }

    public void setTextColor(int colour) {
    }

    public void setHintTextColor(int colour) {
    }

    public void setTypeface(Typeface face) {
    }

    public void setGravity(int gravity) {
    }

    public void setAllCaps(boolean caps) {
    }

    public void setSingleLine(boolean single) {
    }

    public void setInputType(int type) {
    }

    public void setTextIsSelectable(boolean selectable) {
    }
}
