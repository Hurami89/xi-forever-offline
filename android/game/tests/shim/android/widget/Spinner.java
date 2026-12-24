package android.widget;

import android.content.Context;

public class Spinner extends AdapterView<SpinnerAdapter> {
    private SpinnerAdapter adapter;
    private OnItemSelectedListener listener;
    private int position;

    public Spinner(Context context) {
        super(context);
    }

    public void setAdapter(SpinnerAdapter adapter) {
        this.adapter = adapter;
    }

    public SpinnerAdapter getAdapter() {
        return adapter;
    }

    public void setSelection(int position) {
        if (adapter == null || position < 0 || position >= adapter.getCount())
            throw new IllegalArgumentException("selection " + position);
        this.position = position;
    }

    public int getSelectedItemPosition() {
        return position;
    }

    public void setOnItemSelectedListener(OnItemSelectedListener listener) {
        this.listener = listener;
    }

    /* The player picks a line: the test's way to choose. */
    public void pick(int position) {
        setSelection(position);
        if (listener != null)
            listener.onItemSelected(this, null, position, position);
    }
}
