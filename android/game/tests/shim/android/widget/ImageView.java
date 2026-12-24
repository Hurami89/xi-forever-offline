package android.widget;

import android.content.Context;
import android.graphics.Bitmap;
import android.view.View;

public class ImageView extends View {
    public enum ScaleType {
        FIT_CENTER, CENTER_CROP
    }

    public Bitmap picture;

    public ImageView(Context context) {
        super(context);
    }

    public void setImageBitmap(Bitmap picture) {
        this.picture = picture;
    }

    public void setAdjustViewBounds(boolean adjust) {
    }

    public void setScaleType(ScaleType type) {
    }
}
