package android.content;

import android.app.Activity;
import android.database.Cursor;
import android.net.Uri;

import java.io.ByteArrayInputStream;
import java.io.FileNotFoundException;
import java.io.InputStream;

public class ContentResolver {
    public InputStream openInputStream(Uri uri) throws FileNotFoundException {
        Object[] held = Activity.documents.get(uri.toString());
        if (held == null)
            throw new FileNotFoundException("no such document");
        return new ByteArrayInputStream((byte[]) held[1]);
    }

    public Cursor query(Uri uri, String[] columns, String where, String[] args, String order) {
        final Object[] held = Activity.documents.get(uri.toString());
        return new Cursor() {
            @Override
            public boolean moveToFirst() {
                return held != null;
            }

            @Override
            public String getString(int column) {
                return (String) held[0];
            }

            @Override
            public void close() {
            }
        };
    }
}
