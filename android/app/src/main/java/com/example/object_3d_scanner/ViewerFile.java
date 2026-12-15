package com.example.object_3d_scanner;

import java.io.File;
import java.io.FileInputStream;
import java.io.DataInputStream;
import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;

/** Pure Java checks, also executable on the desktop without an Android device. */
public final class ViewerFile {
    private ViewerFile() { }

    public static File verify(File root, String path, String scanId, String expectedHash)
            throws IOException, NoSuchAlgorithmException {
        if (scanId == null || !scanId.matches("[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}")
                || expectedHash == null || !expectedHash.matches("[a-f0-9]{64}")) {
            throw new IOException("Invalid scan identity or checksum");
        }
        if (path == null || path.isEmpty()) throw new IOException("Missing file");
        File file = new File(path).getCanonicalFile();
        String prefix = root.getCanonicalPath() + File.separator;
        if (!file.getPath().startsWith(prefix)
                || !file.getName().equals("model_" + scanId + ".glb")
                || !file.isFile() || file.length() < 20 || file.length() > 250L * 1024 * 1024) {
            throw new IOException("Model must be the selected scan GLB in app storage");
        }
        MessageDigest digest = MessageDigest.getInstance("SHA-256");
        try (DataInputStream stream = new DataInputStream(new FileInputStream(file))) {
            byte[] header = new byte[12];
            stream.readFully(header);
            ByteBuffer values = ByteBuffer.wrap(header).order(ByteOrder.LITTLE_ENDIAN);
            if (values.getInt() != 0x46546c67 || values.getInt() != 2
                    || Integer.toUnsignedLong(values.getInt()) != file.length()) {
                throw new IOException("Invalid GLB header");
            }
            digest.update(header);
            byte[] buffer = new byte[64 * 1024];
            int count;
            while ((count = stream.read(buffer)) != -1) digest.update(buffer, 0, count);
        }
        StringBuilder actual = new StringBuilder();
        for (byte value : digest.digest()) actual.append(String.format(java.util.Locale.ROOT, "%02x", value & 255));
        if (!actual.toString().equals(expectedHash)) throw new IOException("GLB checksum mismatch");
        return file;
    }
}
