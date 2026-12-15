import com.example.object_3d_scanner.ViewerFile;
import java.io.*;
import java.nio.*;
import java.nio.file.*;
import java.security.*;

/** Tests the Java boundary only. This fixture is not a rendered model. */
public final class ViewerFileCheck {
    static int passed;
    interface Checked { void run() throws Exception; }
    static void rejects(Checked check) throws Exception {
        try { check.run(); } catch (IOException expected) { passed++; return; }
        throw new AssertionError("Unsafe file accepted");
    }
    public static void main(String[] args) throws Exception {
        Path root = Path.of(args[0]).toAbsolutePath(); Files.createDirectories(root);
        String id = "12345678-1234-1234-1234-123456789012";
        Path model = root.resolve("model_" + id + ".glb");
        byte[] data = new byte[20];
        ByteBuffer.wrap(data).order(ByteOrder.LITTLE_ENDIAN).putInt(0x46546c67).putInt(2).putInt(20);
        Files.write(model, data);
        StringBuilder hash = new StringBuilder();
        for(byte v : MessageDigest.getInstance("SHA-256").digest(data)) hash.append(String.format("%02x",v & 255));
        String sha = hash.toString();
        if (!ViewerFile.verify(root.toFile(), model.toString(), id, sha).equals(model.toFile())) throw new AssertionError();
        passed++;
        rejects(() -> ViewerFile.verify(root.toFile(),model.toString(),id,"0".repeat(64)));
        rejects(() -> ViewerFile.verify(root.resolve("nested").toFile(),model.toString(),id,sha));
        rejects(() -> ViewerFile.verify(root.toFile(),model.toString(),"../../elsewhere",sha));
        rejects(() -> ViewerFile.verify(root.toFile(),model.toString(),"aaaaaaaa-1234-1234-1234-123456789012",sha));
        data[0]=0; Files.write(model,data);
        rejects(() -> ViewerFile.verify(root.toFile(),model.toString(),id,sha));
        Files.delete(model);
        rejects(() -> ViewerFile.verify(root.toFile(),model.toString(),id,sha));
        System.out.println("JAVA_VIEWER_FILE_CHECKS_PASSED=" + passed);
    }
}
