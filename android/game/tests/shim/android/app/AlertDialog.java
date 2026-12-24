package android.app;

import android.content.Context;
import android.content.DialogInterface;

import java.util.ArrayList;
import java.util.List;

/* A stand-in: a dialog is only kept, for the test to answer. */
public class AlertDialog implements DialogInterface {
    public static final List<AlertDialog> shown = new ArrayList<>();
    public String message, yes, no;
    public DialogInterface.OnClickListener onYes, onNo;

    public void answer(boolean accept) {
        shown.remove(this);
        DialogInterface.OnClickListener l = accept ? onYes : onNo;
        if (l != null)
            l.onClick(this, accept ? -1 : -2);
    }

    public static class Builder {
        private final AlertDialog made = new AlertDialog();

        public Builder(Context context) {
            if (context == null)
                throw new NullPointerException("context");
        }

        public Builder setMessage(CharSequence message) {
            made.message = String.valueOf(message);
            return this;
        }

        public Builder setPositiveButton(CharSequence label, DialogInterface.OnClickListener l) {
            made.yes = String.valueOf(label);
            made.onYes = l;
            return this;
        }

        public Builder setNegativeButton(CharSequence label, DialogInterface.OnClickListener l) {
            made.no = String.valueOf(label);
            made.onNo = l;
            return this;
        }

        public AlertDialog show() {
            shown.add(made);
            return made;
        }
    }
}
