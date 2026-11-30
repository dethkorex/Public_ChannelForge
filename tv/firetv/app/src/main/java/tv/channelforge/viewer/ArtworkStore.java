package tv.channelforge.viewer;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.util.Arrays;
import java.util.Comparator;

/** Only public artwork bytes: bounded, disposable, and independent of guide/playback caches. */
final class ArtworkStore {
    private static final long MAX_BYTES = 48L * 1024 * 1024;
    private static final long MAX_AGE = 24L * 60 * 60 * 1000;
    static final int MAX_IMAGE = 3 * 1024 * 1024;
    private final File directory;
    private long bytes = -1;

    ArtworkStore(File parent) { directory = new File(parent, "artwork-v1"); }

    private File file(String address) throws Exception {
        byte[] digest = MessageDigest.getInstance("SHA-256").digest(address.getBytes(StandardCharsets.UTF_8));
        StringBuilder name = new StringBuilder();
        for (byte value : digest) name.append(String.format(java.util.Locale.US, "%02x", value & 255));
        return new File(directory, name + ".img");
    }

    synchronized byte[] read(String address) {
        try {
            File target = file(address);
            long length = target.length();
            long age = address.contains("/api/plex/image?") ? MAX_AGE : 5L * 60 * 1000;
            if (!target.isFile() || length <= 0 || length > MAX_IMAGE
                    || target.lastModified() < System.currentTimeMillis() - age) return null;
            try (InputStream input = new FileInputStream(target)) { return readBounded(input); }
        } catch (Exception ignored) { return null; }
    }

    synchronized void remove(String address) {
        try { File target=file(address);long length=target.length();if(target.delete() && bytes>=0)bytes-=length; }
        catch(Exception ignored) { }
    }

    synchronized void put(String address, byte[] image) {
        if (image.length == 0 || image.length > MAX_IMAGE) return;
        File temporary = null;
        try {
            if (!directory.isDirectory() && !directory.mkdirs()) return;
            if (bytes < 0) trim();
            File target = file(address);
            long oldLength = target.length();
            temporary = File.createTempFile("download-", ".tmp", directory);
            try (OutputStream output = new FileOutputStream(temporary)) { output.write(image); }
            if (target.exists() && !target.delete()) return;
            if (!temporary.renameTo(target)) return;
            bytes += image.length - oldLength;
            if (bytes > MAX_BYTES) trim();
        } catch (Exception ignored) {
        } finally { if (temporary != null && temporary.exists()) temporary.delete(); }
    }

    private void trim() {
        File[] files = directory.listFiles((dir, name) -> name.matches("[a-f0-9]{64}\\.img"));
        bytes = 0;
        if (files == null) return;
        Arrays.sort(files, Comparator.comparingLong(File::lastModified).reversed());
        for (File target : files) {
            long length = target.length();
            if (target.lastModified() < System.currentTimeMillis() - MAX_AGE || bytes + length > MAX_BYTES) {
                if (!target.delete()) bytes += length;
            } else bytes += length;
        }
    }

    static byte[] readBounded(InputStream input) throws IOException {
        ByteArrayOutputStream output = new ByteArrayOutputStream();
        byte[] buffer = new byte[16 * 1024];
        int count;
        while ((count = input.read(buffer)) != -1) {
            if (output.size() + count > MAX_IMAGE) throw new IOException("Artwork exceeds image budget");
            output.write(buffer, 0, count);
        }
        return output.toByteArray();
    }
}
