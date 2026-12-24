package android.graphics;

import android.content.res.AssetManager;

import java.io.File;

public class Typeface {
    public static final int NORMAL = 0, BOLD = 1;
    public static final Typeface DEFAULT = new Typeface("sans", null), DEFAULT_BOLD = new Typeface("sans-bold", null),
            MONOSPACE = new Typeface("mono", null);
    public final String name;
    /* the font file, for a face made from an asset */
    public final File file;

    private Typeface(String name, File file) {
        this.name = name;
        this.file = file;
    }

    /* As on a phone: a font that is not in the app is an error, not a default. */
    public static Typeface createFromAsset(AssetManager assets, String path) {
        File file = assets.file(path);
        if (file == null || !file.isFile())
            throw new RuntimeException("Font asset not found " + path);
        return new Typeface(file.getName().replaceAll("\\.[a-z]+$", ""), file);
    }
}
