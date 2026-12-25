package android.widget;

import android.content.Context;

public class CompoundButton extends Button {
    public interface OnCheckedChangeListener {
        void onCheckedChanged(CompoundButton button, boolean checked);
    }

    private boolean checked;
    private OnCheckedChangeListener listener;

    public CompoundButton(Context context) {
        super(context);
    }

    public boolean isChecked() {
        return checked;
    }

    /* as on a phone: the listener hears every change, also one the app makes itself */
    public void setChecked(boolean checked) {
        if (this.checked == checked)
            return;
        this.checked = checked;
        if (listener != null)
            listener.onCheckedChanged(this, checked);
    }

    public void setOnCheckedChangeListener(OnCheckedChangeListener listener) {
        this.listener = listener;
    }

    /* a tap: nothing when the switch is greyed out */
    public boolean toggle() {
        if (!isEnabled())
            return false;
        setChecked(!checked);
        return true;
    }
}
