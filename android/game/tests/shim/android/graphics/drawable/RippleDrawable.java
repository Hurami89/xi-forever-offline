package android.graphics.drawable;

import android.content.res.ColorStateList;

public class RippleDrawable extends Drawable {
    public final Drawable content;

    public RippleDrawable(ColorStateList colour, Drawable content, Drawable mask) {
        if (colour == null)
            throw new NullPointerException("colour");
        this.content = content;
    }
}
