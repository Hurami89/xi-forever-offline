package com.xifo.servercontrol;

import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.RectF;
import android.graphics.drawable.Drawable;

/** Simple line icons for the bottom bar and the gear, drawn in the look's colours (24-unit grid). */
final class Icon extends Drawable {
    static final int SERVER = 0, WORLD = 1, CONFIG = 2, BACKUPS = 3, LOGS = 4, GEAR = 5, CHECK = 6, CLOSE = 7, BOTS = 8, RULES = 9;

    private final int kind;
    private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);

    Icon(int kind, int color) {
        this.kind = kind;
        stroke.setStyle(Paint.Style.STROKE);
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeJoin(Paint.Join.ROUND);
        stroke.setColor(color);
        fill.setStyle(Paint.Style.FILL);
        fill.setColor(color);
    }

    void setColor(int color) {
        stroke.setColor(color);
        fill.setColor(color);
        invalidateSelf();
    }

    @Override
    public void draw(Canvas c) {
        float w = getBounds().width(), h = getBounds().height();
        float s = Math.min(w, h) / 24f;
        c.save();
        c.translate(getBounds().left + (w - 24 * s) / 2, getBounds().top + (h - 24 * s) / 2);
        c.scale(s, s);
        stroke.setStrokeWidth(2f);
        Path p = new Path();
        switch (kind) {
            case SERVER: // power symbol
                c.drawArc(new RectF(4.5f, 5f, 19.5f, 20f), -60, 300, false, stroke);
                c.drawLine(12, 2.5f, 12, 11.5f, stroke);
                break;
            case WORLD: // globe
                c.drawCircle(12, 12, 9, stroke);
                c.drawOval(new RectF(8, 3, 16, 21), stroke);
                c.drawLine(3, 12, 21, 12, stroke);
                break;
            case CONFIG: // three sliders
                for (int i = 0; i < 3; i++) {
                    float y = 6 + i * 6;
                    c.drawLine(3, y, 21, y, stroke);
                    float x = i == 1 ? 15 : (i == 0 ? 8 : 11);
                    c.drawCircle(x, y, 2.4f, fill);
                }
                break;
            case BACKUPS: // archive box
                c.drawRoundRect(new RectF(3, 4, 21, 9), 1.5f, 1.5f, stroke);
                p.moveTo(5, 9);
                p.lineTo(5, 20);
                p.lineTo(19, 20);
                p.lineTo(19, 9);
                c.drawPath(p, stroke);
                c.drawLine(10, 13, 14, 13, stroke);
                break;
            case LOGS: // page with lines
                p.moveTo(6, 2.5f);
                p.lineTo(15, 2.5f);
                p.lineTo(19, 6.5f);
                p.lineTo(19, 21.5f);
                p.lineTo(6, 21.5f);
                p.close();
                c.drawPath(p, stroke);
                c.drawLine(9, 10, 16, 10, stroke);
                c.drawLine(9, 14, 16, 14, stroke);
                c.drawLine(9, 18, 13, 18, stroke);
                break;
            case GEAR: // cog
                for (int i = 0; i < 8; i++) {
                    double a = Math.PI * 2 * i / 8;
                    float x1 = 12 + (float) Math.cos(a) * 7.5f, y1 = 12 + (float) Math.sin(a) * 7.5f;
                    float x2 = 12 + (float) Math.cos(a) * 10.5f, y2 = 12 + (float) Math.sin(a) * 10.5f;
                    stroke.setStrokeWidth(3.2f);
                    c.drawLine(x1, y1, x2, y2, stroke);
                }
                stroke.setStrokeWidth(2.4f);
                c.drawCircle(12, 12, 7, stroke);
                c.drawCircle(12, 12, 2.6f, stroke);
                break;
            case BOTS: // robot head with an antenna
                c.drawRoundRect(new RectF(4, 8, 20, 21), 3, 3, stroke);
                c.drawLine(12, 8, 12, 4.5f, stroke);
                c.drawCircle(12, 3.5f, 1.4f, fill);
                c.drawCircle(9, 13.5f, 1.6f, fill);
                c.drawCircle(15, 13.5f, 1.6f, fill);
                c.drawLine(9, 17.5f, 15, 17.5f, stroke);
                c.drawLine(2, 13, 4, 13, stroke);
                c.drawLine(20, 13, 22, 13, stroke);
                break;
            case RULES: // an open rule book
                p.moveTo(12, 6.5f);
                p.cubicTo(9.5f, 4.8f, 6, 4.5f, 2.5f, 5.2f);
                p.lineTo(2.5f, 19);
                p.cubicTo(6, 18.3f, 9.5f, 18.6f, 12, 20.3f);
                p.cubicTo(14.5f, 18.6f, 18, 18.3f, 21.5f, 19);
                p.lineTo(21.5f, 5.2f);
                p.cubicTo(18, 4.5f, 14.5f, 4.8f, 12, 6.5f);
                p.close();
                c.drawPath(p, stroke);
                c.drawLine(12, 6.5f, 12, 20.3f, stroke);
                stroke.setStrokeWidth(1.4f);
                c.drawLine(5, 9, 9.5f, 9.6f, stroke);
                c.drawLine(5, 12.5f, 9.5f, 13.1f, stroke);
                c.drawLine(14.5f, 9.6f, 19, 9, stroke);
                c.drawLine(14.5f, 13.1f, 19, 12.5f, stroke);
                break;
            case CHECK:
                p.moveTo(4.5f, 12.5f);
                p.lineTo(9.5f, 17.5f);
                p.lineTo(19.5f, 6.5f);
                c.drawPath(p, stroke);
                break;
            case CLOSE:
                c.drawLine(6, 6, 18, 18, stroke);
                c.drawLine(18, 6, 6, 18, stroke);
                break;
            default:
                break;
        }
        c.restore();
    }

    @Override
    public void setAlpha(int alpha) {
        stroke.setAlpha(alpha);
        fill.setAlpha(alpha);
    }

    @Override
    public void setColorFilter(ColorFilter cf) {
        stroke.setColorFilter(cf);
        fill.setColorFilter(cf);
    }

    @Override
    public int getOpacity() {
        return PixelFormat.TRANSLUCENT;
    }
}
