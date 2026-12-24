package com.xiforever.game;

import android.graphics.Typeface;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.ColorDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.graphics.drawable.StateListDrawable;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.ScrollView;
import android.widget.TextView;

import java.io.File;
import java.util.LinkedHashMap;
import java.util.Locale;
import java.util.Map;

/*
 * A page of the app as a web page, to look at on a PC: run_tests.py --pictures <folder> writes one for each
 * page the walk in Pages.java passes, and any browser opens them. It is drawn from what the page set on the
 * stand-ins in tests/shim (sizes, colours, lettering, pictures), laid out by the browser the way Android lays
 * out the few kinds of view the app uses. It is a close sketch, not the phone: a phone has its own lettering
 * for what the app's fonts lack, its own bars and keyboard, and the last word on how a page looks.
 */
final class Picture {
    private static final int MATCH = ViewGroup.LayoutParams.MATCH_PARENT, WRAP = ViewGroup.LayoutParams.WRAP_CONTENT;

    /* ascent, descent, top, bottom of a font, in ems: how Android sizes a line of it */
    private static final double[] ROBOTO = {0.9277, 0.2441, 1.0561, 0.2710}, CINZEL = {0.976, 0.372, 0.976, 0.372},
            SELAWIK = {0.9897, 0.2104, 0.965, 0.301};

    private final Map<String, File> fonts = new LinkedHashMap<>();
    private final boolean whole;
    private final File beside;

    private Picture(boolean whole, File beside) {
        this.whole = whole;
        this.beside = beside;
    }

    /* Where a font or picture is, for the web page: by its place under the pictures' folder when it is there. */
    private String link(File file) {
        if (beside != null) {
            String folder = beside.getAbsolutePath() + File.separator, path = file.getAbsolutePath();
            if (path.startsWith(folder))
                return path.substring(folder.length()).replace(File.separatorChar, '/');
        }
        return file.toURI().toString();
    }

    /*
     * whole: the page at its full length, as if the phone were as tall as the page; else what the screen shows.
     * beside: the folder the web page will be kept in, or null.
     */
    static String page(View content, int width, int height, boolean whole, String title, File beside) {
        Picture p = new Picture(whole, beside);
        StringBuilder body = new StringBuilder();
        p.draw(content, whole ? "min-height:" + height + "px;" : "height:" + height + "px;", body);
        StringBuilder out = new StringBuilder("<!doctype html>\n<meta charset=\"utf-8\">\n<title>").append(esc(title))
                .append("</title>\n<style>\n");
        for (Map.Entry<String, File> font : p.fonts.entrySet())
            out.append("@font-face{font-family:'").append(font.getKey()).append("';src:url('")
                    .append(p.link(font.getValue())).append("')}\n");
        out.append("body{margin:0;background:#000}\ndiv{box-sizing:border-box}\n")
                .append(".spin{width:100%;height:100%;border-radius:50%;border:2px solid;border-right-color:transparent}\n")
                .append("</style>\n<div style=\"width:").append(width).append("px;").append(whole ? "" : "height:" + height
                        + "px;overflow:hidden;").append("display:grid;grid-template-columns:minmax(0,1fr)\">\n")
                .append(body).append("</div>\n");
        return out.toString();
    }

    private static String esc(CharSequence s) {
        return s.toString().replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\"", "&quot;");
    }

    private static String colour(int argb) {
        return String.format(Locale.ROOT, "rgba(%d,%d,%d,%.3f)", argb >> 16 & 255, argb >> 8 & 255, argb & 255,
                (argb >>> 24) / 255.0);
    }

    private static String px(double v) {
        return String.format(Locale.ROOT, "%.2fpx", v);
    }

    /* A drawable behind a view. */
    private static void paint(Drawable d, boolean selected, StringBuilder css) {
        if (d instanceof RippleDrawable) {
            paint(((RippleDrawable) d).content, selected, css);
        } else if (d instanceof StateListDrawable) {
            paint(((StateListDrawable) d).pick(selected), selected, css);
        } else if (d instanceof ColorDrawable) {
            css.append("background:").append(colour(((ColorDrawable) d).color)).append(';');
        } else if (d instanceof GradientDrawable) {
            GradientDrawable g = (GradientDrawable) d;
            if (g.colors != null) {
                css.append("background:linear-gradient(").append(
                        g.orientation == GradientDrawable.Orientation.TOP_BOTTOM ? "to bottom" : "to right");
                for (int c : g.colors)
                    css.append(',').append(colour(c));
                css.append(");");
            } else {
                css.append("background:").append(colour(g.color)).append(';');
            }
            if (g.strokeWidth > 0)   // a stroke is painted inside the shape and takes no room
                css.append("box-shadow:inset 0 0 0 ").append(g.strokeWidth).append("px ").append(colour(g.strokeColor))
                        .append(';');
            if (g.shape == GradientDrawable.OVAL)
                css.append("border-radius:50%;");
            else if (g.radii != null)
                css.append("border-radius:").append(px(g.radii[0])).append(' ').append(px(g.radii[2])).append(' ')
                        .append(px(g.radii[4])).append(' ').append(px(g.radii[6])).append(';');
            else if (g.radius > 0)
                css.append("border-radius:").append(px(g.radius)).append(';');
        }
    }

    private static String across(int gravity, String otherwise) {
        int h = gravity & Gravity.HORIZONTAL_GRAVITY_MASK;
        return h == Gravity.CENTER_HORIZONTAL ? "center" : h == Gravity.RIGHT ? "end" : otherwise;
    }

    private static String down(int gravity, String otherwise) {
        int v = gravity & Gravity.VERTICAL_GRAVITY_MASK;
        return v == Gravity.CENTER_VERTICAL ? "center" : v == Gravity.BOTTOM ? "end" : otherwise;
    }

    private static void margins(ViewGroup.LayoutParams lp, StringBuilder css) {
        if (lp instanceof ViewGroup.MarginLayoutParams) {
            ViewGroup.MarginLayoutParams m = (ViewGroup.MarginLayoutParams) lp;
            if ((m.leftMargin | m.topMargin | m.rightMargin | m.bottomMargin) != 0)
                css.append("margin:").append(m.topMargin).append("px ").append(m.rightMargin).append("px ")
                        .append(m.bottomMargin).append("px ").append(m.leftMargin).append("px;");
        }
    }

    /* How a child sits in its parent, as CSS on the child. */
    private String place(ViewGroup parent, View child) {
        ViewGroup.LayoutParams lp = child.params;
        StringBuilder css = new StringBuilder();
        margins(lp, css);
        if (parent instanceof LinearLayout) {
            LinearLayout l = (LinearLayout) parent;
            LinearLayout.LayoutParams p = (LinearLayout.LayoutParams) lp;
            int gravity = p.gravity >= 0 ? p.gravity : l.gravity;
            if (l.orientation == LinearLayout.VERTICAL) {
                if (p.weight > 0)   // the room left over, shared by weight
                    css.append("flex:").append(p.weight).append(whole || p.height != 0 ? " 0 auto;" : " 1 0px;min-height:0;");
                else
                    css.append("flex:0 0 auto;");
                if (p.height > 0)
                    css.append("height:").append(p.height).append("px;");
                if (p.width == MATCH)
                    css.append("align-self:stretch;");
                else
                    css.append("align-self:").append(across(gravity, "start")).append(';');
                if (p.width > 0)
                    css.append("width:").append(p.width).append("px;");
            } else {
                if (p.weight > 0)
                    css.append("flex:").append(p.weight).append(p.width != 0 ? " 0 auto;" : " 1 0px;min-width:0;");
                else
                    css.append("flex:0 0 auto;");
                if (p.width > 0)
                    css.append("width:").append(p.width).append("px;");
                if (p.height == MATCH)
                    css.append("align-self:stretch;");
                else
                    css.append("align-self:").append(down(gravity, "start")).append(';');
                if (p.height > 0)
                    css.append("height:").append(p.height).append("px;");
            }
        } else {    // a frame: everything in the one cell
            int gravity = lp instanceof FrameLayout.LayoutParams && ((FrameLayout.LayoutParams) lp).gravity >= 0
                    ? ((FrameLayout.LayoutParams) lp).gravity : Gravity.TOP | Gravity.START;
            // one over the other in the order they were added, whatever a browser would put on top by itself
            css.append("position:relative;z-index:").append(parent.indexOfChild(child)).append(';');
            css.append("grid-area:1/1;justify-self:").append(lp.width == MATCH ? "stretch" : across(gravity, "start"))
                    .append(";align-self:").append(lp.height == MATCH ? "stretch" : down(gravity, "start")).append(';');
            if (lp.width > 0)
                css.append("width:").append(lp.width).append("px;");
            if (lp.height > 0)
                css.append("height:").append(lp.height).append("px;");
            if (parent instanceof ScrollView && ((ScrollView) parent).fill)
                css.append("min-height:100%;");
        }
        return css.toString();
    }

    private String family(Typeface face) {
        if (face.file != null) {
            String name = "app-" + face.name.replaceAll("[^A-Za-z0-9-]", "");
            fonts.put(name, face.file);
            return "'" + name + "'";
        }
        return face == Typeface.MONOSPACE ? "'Droid Sans Mono','DejaVu Sans Mono',monospace;font-weight:400"
                : "Roboto,sans-serif;font-weight:" + (face == Typeface.DEFAULT_BOLD ? 700 : 400);
    }

    private static double[] metrics(Typeface face) {
        return face.file == null ? ROBOTO : face.name.startsWith("Cinzel") ? CINZEL : SELAWIK;
    }

    private void text(TextView t, StringBuilder css, StringBuilder out) {
        boolean field = t instanceof EditText, empty = t.getText().length() == 0;
        CharSequence shown = field && empty ? t.getHint() : t.getText();
        int ink = field && empty ? t.hintColor : t.textColors != null ? t.textColors.pick(t.isSelected()) : t.textColor;
        double[] m = metrics(t.typeface);
        double line = (m[0] + m[1]) * t.lineMult, spare = (m[0] + m[1]) * (t.lineMult - 1) / 2;
        Drawable over = t.compound[1];
        out.append("<div style=\"").append(css).append("display:flex;flex-direction:column;align-items:stretch;justify-content:")
                .append(over != null ? "start" : down(t.gravity, "start")).append("\">");
        if (over instanceof BitmapDrawable && ((BitmapDrawable) over).bitmap.source != null)
            out.append("<img src=\"").append(link(((BitmapDrawable) over).bitmap.source)).append("\" style=\"width:")
                    .append(over.right - over.left).append("px;height:").append(over.bottom - over.top)
                    .append("px;align-self:center;flex:0 0 auto;margin-bottom:").append(t.compoundPadding).append("px\">");
        if (over != null)    // the lettering has the room under the picture
            out.append("<div style=\"flex:1 0 auto;display:flex;flex-direction:column;justify-content:")
                    .append(down(t.gravity, "start")).append("\">");
        out.append("<div style=\"font-family:").append(family(t.typeface)).append(";font-size:").append(px(t.textSize))
                .append(";color:").append(colour(ink)).append(";line-height:").append(String.format(Locale.ROOT, "%.4f", line))
                .append(";margin:").append(String.format(Locale.ROOT, "%.4fem 0 %.4fem", m[2] - m[0] - spare, m[3] - m[1] - spare))
                .append(";text-align:").append(across(t.gravity, "left").replace("end", "right"))
                .append(t.single ? ";white-space:nowrap;overflow:hidden" : ";white-space:pre-wrap;overflow-wrap:anywhere");
        if (t.letterSpacing != 0)
            out.append(";letter-spacing:").append(t.letterSpacing).append("em");
        if (t.allCaps)
            out.append(";text-transform:uppercase");
        if (t.shadowRadius > 0)
            out.append(";text-shadow:").append(px(t.shadowDx)).append(' ').append(px(t.shadowDy)).append(' ')
                    .append(px(t.shadowRadius)).append(' ').append(colour(t.shadowColor));
        if (t.minLines > 1)
            out.append(";min-height:").append(String.format(Locale.ROOT, "%.4fem", line * t.minLines));
        out.append("\">").append(esc(shown)).append("</div>").append(over != null ? "</div>" : "").append("</div>\n");
    }

    private void draw(View v, String placed, StringBuilder out) {
        if (v.getVisibility() == View.GONE)
            return;
        StringBuilder css = new StringBuilder(placed);
        if (v.getVisibility() == View.INVISIBLE)
            css.append("visibility:hidden;");
        if ((v.padLeft | v.padTop | v.padRight | v.padBottom) != 0)
            css.append("padding:").append(v.padTop).append("px ").append(v.padRight).append("px ").append(v.padBottom)
                    .append("px ").append(v.padLeft).append("px;");
        if (v.minWidth > 0)
            css.append("min-width:").append(v.minWidth).append("px;");
        if (v.minHeight > 0)
            css.append("min-height:").append(v.minHeight).append("px;");
        paint(v.background, v.isSelected(), css);
        if (v.rotation != 0)
            css.append("transform:rotate(").append(v.rotation).append("deg);");
        if (v.alpha != 1)
            css.append("opacity:").append(v.alpha).append(';');
        if (v.clip)
            css.append("overflow:hidden;");
        if (v instanceof TextView) {
            text((TextView) v, css, out);
        } else if (v instanceof ImageView) {
            ImageView i = (ImageView) v;
            out.append("<div style=\"").append(css).append("overflow:hidden;\">");
            if (i.picture != null && i.picture.source != null)
                out.append("<img src=\"").append(link(i.picture.source)).append("\" style=\"display:block;width:100%;")
                        .append(i.adjust && v.params.height == WRAP ? "height:auto"
                                : "height:100%;object-fit:" + (i.scale == ImageView.ScaleType.CENTER_CROP ? "cover"
                                        : i.scale == ImageView.ScaleType.FIT_XY ? "fill" : "contain"))
                        .append("\">");
            out.append("</div>\n");
        } else if (v instanceof ProgressBar) {
            ProgressBar bar = (ProgressBar) v;
            out.append("<div style=\"").append(css).append("\"><div class=\"spin\" style=\"color:")
                    .append(colour(bar.tint == null ? 0xFFFFFFFF : bar.tint.pick(false))).append("\"></div></div>\n");
        } else if (v instanceof LinearLayout) {
            LinearLayout l = (LinearLayout) v;
            boolean column = l.orientation == LinearLayout.VERTICAL;
            out.append("<div style=\"").append(css).append("display:flex;flex-direction:").append(column ? "column" : "row")
                    .append(";justify-content:").append(column ? down(l.gravity, "start") : across(l.gravity, "start"))
                    .append(";\">\n");
            for (int i = 0; i < l.getChildCount(); i++)
                draw(l.getChildAt(i), place(l, l.getChildAt(i)), out);
            out.append("</div>\n");
        } else if (v instanceof ViewGroup) {
            ViewGroup g = (ViewGroup) v;
            out.append("<div style=\"").append(css).append("display:grid;grid-template-columns:minmax(0,1fr);")
                    .append("grid-template-rows:minmax(0,1fr);").append(g instanceof ScrollView && !whole ? "overflow:hidden;"
                            : "")
                    .append("\">\n");
            for (int i = 0; i < g.getChildCount(); i++)
                draw(g.getChildAt(i), place(g, g.getChildAt(i)), out);
            out.append("</div>\n");
        } else {
            out.append("<div style=\"").append(css).append("\"></div>\n");
        }
    }
}
