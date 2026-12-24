package android.widget;

import android.content.Context;
import android.util.AttributeSet;
import android.view.View;

public class ProgressBar extends View {
    public int max = 100, progress;

    public ProgressBar(Context context, AttributeSet attributes, int style) {
        super(context);
    }

    public void setMax(int max) {
        this.max = max;
    }

    public void setProgress(int progress) {
        this.progress = Math.max(0, Math.min(max, progress));
    }
}
