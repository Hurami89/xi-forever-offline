package com.xiforever.game;

import android.content.Context;
import android.content.res.ColorStateList;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.graphics.drawable.StateListDrawable;
import android.util.TypedValue;

import java.io.IOException;
import java.io.InputStream;
import java.util.HashMap;
import java.util.Map;

/*
 * How the Hub pages look: the XIFO app's Dark Fantasy look (src/theme.ts in the app). Midnight-blue glass
 * with steel edges, old gold, Cinzel titles and Selawik text, over the app's moonlit vista. Only colours,
 * shapes, lettering and pictures are here: what the pages say and do is in HubActivity. A build without the
 * fonts or the pictures still works, with the phone's own lettering on a plain night backdrop.
 */
final class Look {
    static final int INK = 0xFFF1F3F5, DIM = 0xFFA8BBD1, GOLD = 0xFFF6D499, EDGE = 0xFF344D65, STEEL = 0xFF496681,
            NIGHT = 0xFF081424, WIN = 0xFA0F1F33, PANE = 0xC2061120, FIELD = 0xFF081727, HINT = 0xFF9BA6BA,
            RED = 0xFFF08070, GREEN = 0xFF7FC86A, AMBER = 0xFFF2C783, NOTE = 0x73503A0E, NOTE_INK = 0xFFF3DFA0,
            DARK_INK = 0xFF1A0F06, LINE = 0x2992B9D5, SCRIM = 0xB3081424, VEIL = 0xD9040A14, BAR = 0xF2081424;
    private static final int[] TITLE = {0xFF1C3751, 0xFF162E46, 0xFF12273D}, BUTTON = {0xFF284561, 0xFF213D5A, 0xFF1D3750},
            MAIN = {0xFFFFE2A7, 0xFFF2CA85, 0xFFE6B972}, SKY = {0xFF10233C, 0xFF081424, 0xFF050C18};
    private static final int CHIP = 0xF2101A38, CHIP_ON_EDGE = 0xFFF3DFA0, MAIN_EDGE = 0xFFF3DFA0, PRESSED = 0x33FFFFFF;

    private final Context context;
    private final Map<String, Bitmap> pictures = new HashMap<>();
    /* Cinzel for titles; Selawik regular, semibold and bold for the rest */
    final Typeface title, text, semi, bold;

    Look(Context context) {
        this.context = context;
        title = font("xifo/fonts/Cinzel-Bold.ttf", Typeface.DEFAULT_BOLD);
        text = font("xifo/fonts/Selawik.ttf", Typeface.DEFAULT);
        semi = font("xifo/fonts/Selawik-Semibold.ttf", Typeface.DEFAULT_BOLD);
        bold = font("xifo/fonts/Selawik-Bold.ttf", Typeface.DEFAULT_BOLD);
    }

    private Typeface font(String asset, Typeface otherwise) {
        try {
            return Typeface.createFromAsset(context.getAssets(), asset);
        } catch (RuntimeException e) { // a build without the font
            return otherwise;
        }
    }

    int dp(float v) {
        return Math.round(TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_DIP, v, context.getResources().getDisplayMetrics()));
    }

    /* A picture from the app's own files, or null in a build without it. Read once. */
    Bitmap picture(String asset) {
        if (!pictures.containsKey(asset)) {
            Bitmap made = null;
            try (InputStream in = context.getAssets().open(asset)) {
                made = BitmapFactory.decodeStream(in);
            } catch (IOException e) {
                // a build without the picture
            }
            pictures.put(asset, made);
        }
        return pictures.get(asset);
    }

    /* The shield of a mode, as the launcher and the app show it. Normal has none. */
    Bitmap shield(int mode, boolean option) {
        String name = mode == 1 ? "iron" : mode == 2 ? "steel" : mode == 3 ? "silver"
                : mode == 4 ? (option ? "random_perma" : "random") : mode == 6 ? (option ? "era_plus" : "era") : null;
        return name == null ? null : picture("xifo/modes/" + name + ".png");
    }

    /* One colour with an edge and rounded corners. edge 0: no edge. */
    GradientDrawable fill(int colour, int edge, float radius) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(colour);
        if (edge != 0)
            d.setStroke(dp(1), edge);
        d.setCornerRadius(dp(radius));
        return d;
    }

    private GradientDrawable shade(int[] colours, int edge, float radius) {
        GradientDrawable d = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, colours);
        if (edge != 0)
            d.setStroke(dp(1), edge);
        d.setCornerRadius(dp(radius));
        return d;
    }

    /* What a finger on it looks like, over any shape. null: nothing behind, the mark keeps to a rounded box. */
    Drawable pressed(Drawable shape) {
        return new RippleDrawable(ColorStateList.valueOf(PRESSED), shape, shape == null ? fill(0xFFFFFFFF, 0, 8) : null);
    }

    Drawable sky() {
        return shade(SKY, 0, 0);
    }

    Drawable section() {
        return fill(WIN, EDGE, 13);
    }

    /* The top of a section: rounded like the section above, square below. */
    Drawable sectionTitle() {
        GradientDrawable d = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM, TITLE);
        float r = dp(12);
        d.setCornerRadii(new float[] {r, r, r, r, 0, 0, 0, 0});
        return d;
    }

    Drawable jewel() {
        return fill(GOLD, 0xFFFFF4D6, 1);
    }

    Drawable dot(int colour) {
        GradientDrawable d = new GradientDrawable();
        d.setShape(GradientDrawable.OVAL);
        d.setColor(colour);
        return d;
    }

    Drawable button(boolean main) {
        return pressed(main ? shade(MAIN, MAIN_EDGE, 7) : shade(BUTTON, STEEL, 7));
    }

    Drawable field() {
        return fill(FIELD, EDGE, 8);
    }

    /* The mark where typing goes, in a field: a thin gold line as tall as the lettering. */
    Drawable caret() {
        GradientDrawable d = fill(GOLD, 0, 1);
        d.setSize(dp(2), dp(2));    // as wide as the phone's own; the line of lettering gives it its height
        return d;
    }

    Drawable pane(int edge) {
        return fill(PANE, edge, 10);
    }

    Drawable note() {
        return fill(NOTE, STEEL, 8);
    }

    /* A choice: gold when it is the chosen one. */
    Drawable chip() {
        StateListDrawable d = new StateListDrawable();
        d.addState(new int[] {android.R.attr.state_selected}, fill(AMBER, CHIP_ON_EDGE, 8));
        d.addState(new int[] {}, fill(CHIP, EDGE, 8));
        return pressed(d);
    }

    ColorStateList chipInk() {
        return new ColorStateList(new int[][] {{android.R.attr.state_selected}, {}}, new int[] {DARK_INK, INK});
    }
}
