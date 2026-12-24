package android.content.res;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileNotFoundException;
import java.io.IOException;
import java.io.InputStream;

public final class AssetManager {
    private final File root;

    public AssetManager(File root) {
        this.root = root;
    }

    public InputStream open(String name) throws IOException {
        File file = new File(root, name);
        if (root == null || !file.isFile())
            throw new FileNotFoundException(name);
        return new FileInputStream(file);
    }

    public String[] list(String folder) throws IOException {
        String[] names = root == null ? null : new File(root, folder).list();
        if (names == null)
            return new String[0];
        java.util.Arrays.sort(names);
        return names;
    }
}
