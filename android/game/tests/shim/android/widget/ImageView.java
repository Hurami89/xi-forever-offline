package android.widget;

import android.content.Context;
import android.graphics.Bitmap;
import android.view.View;

public class ImageView extends View {
    public enum ScaleType {
        FIT_CENTER, CENTER_CROP, FIT_XY
    }

    public Bitmap picture;
    public ScaleType scale = ScaleType.FIT_CENTER;
    public boolean adjust;

    public ImageView(Context context) {
        super(context);
    }

    public void setImageBitmap(Bitmap picture) {
        this.picture = picture;
    }

    public void setAdjustViewBounds(boolean adjust) {
        this.adjust = adjust;
    }

    public void setScaleType(ScaleType type) {
        if (type == null)
            throw new NullPointerException();
        scale = type;
    }
}
