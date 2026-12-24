package android.widget;

import android.content.Context;

public class ArrayAdapter<T> implements SpinnerAdapter {
    private final T[] items;

    public ArrayAdapter(Context context, int resource, T[] items) {
        if (context == null || items == null)
            throw new NullPointerException();
        this.items = items;
    }

    public void setDropDownViewResource(int resource) {
    }

    @Override
    public int getCount() {
        return items.length;
    }

    @Override
    public T getItem(int position) {
        return items[position];
    }
}
