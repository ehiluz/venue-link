import java.io.*;
import java.lang.reflect.Method;
import java.nio.channels.FileLock;

/** Runs as the paired adb shell alongside guard.sh. No APK or network listener. */
public final class BrightnessBridge {
    private static final String LEVEL = "screen_brightness", MODE = LEVEL + "_mode";
    private static final String USB = "/sys/class/android_usb/android0/state";
    private static final String BACKUP = "brightness.restore", PREF = "brightness.saved";
    private static final String REQUEST = "brightness.request", READY = "brightness.ready";
    private static Method settings;
    private static String owner;

    private static String read(String path) throws IOException {
        try (BufferedReader r = new BufferedReader(new FileReader(path))) {
            String line = r.readLine();
            return line == null ? "" : line.trim();
        } catch (FileNotFoundException e) { return ""; }
    }

    private static void write(String path, String value) throws IOException {
        File tmp = new File(path + ".tmp");
        try (FileWriter f = new FileWriter(tmp)) { f.write(value + "\n"); }
        if (!tmp.renameTo(new File(path))) throw new IOException(path);
    }

    // Run Android 5.1's own settings command in-process. Starting a fresh VM
    // for every slider event takes about half a second on the Venue.
    private static int get(String key) throws Exception {
        PrintStream original = System.out;
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        try {
            System.setOut(new PrintStream(bytes));
            settings.invoke(null, (Object)new String[]{"get","system",key});
        } finally { System.setOut(original); }
        return Integer.parseInt(bytes.toString("UTF-8").trim());
    }

    private static void put(String key, int value) throws Exception {
        settings.invoke(null, (Object)new String[]{"put","system",key,Integer.toString(value)});
        if (get(key) != value) throw new IOException("Cannot verify " + key);
    }

    private static boolean active() throws IOException {
        return !new File("stop").exists() && read("active").startsWith(owner + " ")
            && "CONFIGURED".equals(read(USB));
    }

    private static boolean foreground() throws Exception {
        Process p = new ProcessBuilder("/system/bin/sh","-c",
            "dumpsys window windows | grep mCurrentFocus").start();
        try (BufferedReader r = new BufferedReader(new InputStreamReader(p.getInputStream()))) {
            String line = r.readLine();
            return line != null && line.contains(" com.peetzweg.opendisplay/");
        } finally { p.destroy(); }
    }

    private static void restore() throws Exception {
        String[] old = read(BACKUP).split(" ");
        if (old.length != 2) return;
        int level = Integer.parseInt(old[0]), mode = Integer.parseInt(old[1]);
        if (level < 1 || level > 255 || (mode != 0 && mode != 1)) throw new IOException(BACKUP);
        put(LEVEL, level);
        put(MODE, mode);
        if (!new File(BACKUP).delete()) throw new IOException(BACKUP);
    }

    private static boolean apply(int value) throws Exception {
        if (value < 10 || value > 255 || !foreground() || !active()) return false;
        if (!new File(BACKUP).exists()) {
            int level = get(LEVEL), mode = get(MODE);
            if (level < 1 || level > 255 || (mode != 0 && mode != 1)) return false;
            write(BACKUP, level + " " + mode);
        }
        if (get(MODE) != 0) put(MODE, 0);
        put(LEVEL, value);
        return true;
    }

    private static void watch() throws Exception {
        // Wait for OpenDisplay to take focus before recalling a saved level.
        String saved = read(PREF);
        if (saved.matches("[0-9]{1,3}")) {
            int level = Integer.parseInt(saved);
            for (int i=0; i<60 && level>=10 && level<=255 && active(); i++) {
                if (apply(level)) break;
                Thread.sleep(250);
            }
        }
        if (!active()) return;
        write(READY, owner);
        File request = new File(REQUEST);
        while (active()) {
            for (int i=0; i<10 && !request.exists(); i++) Thread.sleep(50);
            if (!request.exists()) continue;
            String[] parts = read(REQUEST).split(" ");
            if (!request.delete() || parts.length != 3 || !owner.equals(parts[0])
                    || !parts[1].matches("[0-9a-f]{16}") || !parts[2].matches("[0-9]{1,3}")) continue;
            int value = Integer.parseInt(parts[2]);
            boolean ok = apply(value);
            if (ok) write(PREF, Integer.toString(value));
            write("brightness.reply", parts[1] + " " + (ok ? value : -1));
        }
    }

    public static void main(String[] args) throws Exception {
        owner = args[0];
        if (!owner.matches("[0-9a-f]{16}")) return;
        settings = Class.forName("com.android.commands.settings.SettingsCmd").getMethod("main",String[].class);
        try (RandomAccessFile file = new RandomAccessFile("brightness.lock", "rw");
             FileLock lock = file.getChannel().lock()) {
            if (!active()) return;
            restore();
            try { watch(); }
            finally {
                new File(READY).delete();
                restore();
            }
        }
    }
}
