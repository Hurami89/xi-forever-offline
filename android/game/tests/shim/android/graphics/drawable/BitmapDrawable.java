package android.graphics.drawable;

import android.content.res.Resources;
import android.graphics.Bitmap;

public class BitmapDrawable extends Drawable {
    public final Bitmap bitmap;

    public BitmapDrawable(Resources resources, Bitmap bitmap) {
        if (resources == null || bitmap == null)
            throw new NullPointerException();
        this.bitmap = bitmap;
    }
}
