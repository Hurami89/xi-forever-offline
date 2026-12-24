package android.graphics;

import android.content.res.AssetManager;

import java.io.IOException;
import java.io.InputStream;

public class BitmapFactory {
    /* A picture only when the bytes start as a JPEG or a PNG does: enough to catch a wrong asset. */
    public static Bitmap decodeStream(InputStream in) {
        try {
            int a = in.read(), b = in.read();
            if (!((a == 0xFF && b == 0xD8) || (a == 0x89 && b == 0x50)))
                return null;
            Bitmap made = new Bitmap();
            if (in instanceof AssetManager.AssetStream)
                made.source = ((AssetManager.AssetStream) in).file;
            return made;
        } catch (IOException e) {
            return null;
        }
    }
}
