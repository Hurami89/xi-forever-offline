package android.graphics;

import java.awt.Font;
import java.awt.font.FontRenderContext;
import java.io.File;
import java.util.HashMap;
import java.util.Map;

public class Paint {
    private static final Map<File, Font> FONTS = new HashMap<>();
    private Typeface face = Typeface.DEFAULT;
    private float size = 12;

    public Typeface setTypeface(Typeface face) {
        this.face = face == null ? Typeface.DEFAULT : face;
        return face;
    }

    public void setTextSize(float size) {
        this.size = size;
    }

    /*
     * For one of the app's own fonts: the font's own widths, read from its file as a phone reads them. For the
     * phone's lettering, which is not here, or on a machine that cannot read fonts: near enough for a test (a
     * letter a little over half as wide as the lettering is tall, bold a little more).
     */
    public float measureText(String text) {
        if (face.file != null) {
            try {
                Font font = FONTS.get(face.file);
                if (font == null) {
                    System.setProperty("java.awt.headless", "true");
                    FONTS.put(face.file, font = Font.createFont(Font.TRUETYPE_FONT, face.file));
                }
                return (float) font.deriveFont(size).getStringBounds(text, new FontRenderContext(null, true, true))
                        .getWidth();
            } catch (Exception | Error problem) {
                // no way to read fonts on this machine (no font support in its Java): the estimate below
            }
        }
        boolean bold = face == Typeface.DEFAULT_BOLD || face.name.contains("Bold") || face.name.contains("Semibold");
        return text.length() * size * (face == Typeface.MONOSPACE ? 0.6f : bold ? 0.56f : 0.52f);
    }
}
