package android.widget;

import android.content.Context;

public class CheckBox extends Button {
    private boolean checked;

    public CheckBox(Context context) {
        super(context);
    }

    public boolean isChecked() {
        return checked;
    }

    public void setChecked(boolean checked) {
        this.checked = checked;
    }

    /* A tap: the box changes first, then the listener hears of it. */
    @Override
    public boolean performClick() {
        checked = !checked;
        return super.performClick();
    }
}
