package android.widget;

import android.content.Context;
import android.view.View;

public class ScrollView extends FrameLayout {
    public ScrollView(Context context) {
        super(context);
    }

    public void setFillViewport(boolean fill) {
    }

    /* as on a phone: a scroll view holds one thing */
    @Override
    public void addView(View child) {
        if (getChildCount() > 0)
            throw new IllegalStateException("ScrollView can host only one direct child");
        super.addView(child);
    }
}
