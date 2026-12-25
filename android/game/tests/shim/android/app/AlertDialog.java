package android.app;

import android.content.Context;
import android.content.DialogInterface;
import android.view.View;

import java.util.ArrayList;
import java.util.List;

/* A stand-in: a question that is open until a test presses one of its buttons (as a tap does on a phone). */
public class AlertDialog implements DialogInterface {
    /* every question that is open, oldest first */
    public static final List<AlertDialog> open = new ArrayList<>();

    public CharSequence title, message, yes, no;
    public View view;
    private OnClickListener onYes, onNo;

    /* A tap on a button: the question closes, then the button's own listener runs. */
    public void press(boolean positive) {
        if (!open.remove(this))
            throw new IllegalStateException("not open");
        if ((positive ? yes : no) == null)
            throw new IllegalStateException("no such button");
        OnClickListener l = positive ? onYes : onNo;
        if (l != null)
            l.onClick(this, positive ? BUTTON_POSITIVE : BUTTON_NEGATIVE);
    }

    public static class Builder {
        private final AlertDialog made = new AlertDialog();

        public Builder(Context context) {
            if (context == null)
                throw new NullPointerException("context");
        }

        public Builder setTitle(CharSequence title) {
            made.title = title;
            return this;
        }

        public Builder setMessage(CharSequence message) {
            made.message = message;
            return this;
        }

        public Builder setView(View view) {
            made.view = view;
            return this;
        }

        public Builder setPositiveButton(CharSequence text, DialogInterface.OnClickListener l) {
            made.yes = text;
            made.onYes = l;
            return this;
        }

        public Builder setNegativeButton(CharSequence text, DialogInterface.OnClickListener l) {
            made.no = text;
            made.onNo = l;
            return this;
        }

        public AlertDialog show() {
            open.add(made);
            return made;
        }
    }
}
