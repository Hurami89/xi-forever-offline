package android.content.res;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;

public final class AssetManager {
    /* An open asset that still knows its file, so a picture made from it can be shown in a page picture. */
    public static final class AssetStream extends FileInputStream {
        public final File file;

        AssetStream(File file) throws FileNotFoundException {
            super(file);
            this.file = file;
        }
    }

    private final File root;

    public AssetManager(File root) {
        this.root = root;
    }

    public File file(String name) {
        return root == null ? null : new File(root, name);
    }

    public InputStream open(String name) throws IOException {
        File file = file(name);
        if (file == null || !file.isFile())
            throw new FileNotFoundException(name);
        return new AssetStream(file);
    }

    public String[] list(String folder) throws IOException {
        String[] names = root == null ? null : new File(root, folder).list();
        if (names == null)
            return new String[0];
        java.util.Arrays.sort(names);
        return names;
    }
}
