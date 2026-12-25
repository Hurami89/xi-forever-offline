package android.widget;

import android.content.Context;
import android.content.res.ColorStateList;
import android.util.AttributeSet;
import android.view.View;

public class ProgressBar extends View {
    public final int style;
    public int max = 100, progress;
    public boolean indeterminate;
    public ColorStateList tint;

    public ProgressBar(Context context, AttributeSet attributes, int style) {
        super(context);
        this.style = style;
        indeterminate = style != android.R.attr.progressBarStyleHorizontal;
    }

    public void setMax(int max) {
        this.max = max;
    }

    public void setProgress(int progress) {
        this.progress = Math.max(0, Math.min(max, progress));
    }

    public void setIndeterminate(boolean indeterminate) {
        this.indeterminate = indeterminate;
    }

    public void setIndeterminateTintList(ColorStateList tint) {
        this.tint = tint;
    }
}
