package android.util;

import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;

public final class AtomicFile {
    private final File base, next;

    public AtomicFile(File base) {
        this.base = base;
        next = new File(base.getPath() + ".new");
    }

    public File getBaseFile() { return base; }

    public FileInputStream openRead() throws IOException {
        return new FileInputStream(base);
    }

    public FileOutputStream startWrite() throws IOException {
        return new FileOutputStream(next);
    }

    public void finishWrite(FileOutputStream out) throws IOException {
        out.close();
        Files.move(next.toPath(), base.toPath(), StandardCopyOption.REPLACE_EXISTING);
    }

    public void failWrite(FileOutputStream out) throws IOException {
        out.close();
        next.delete();
    }

    public void delete() {
        base.delete();
        next.delete();
    }
}
