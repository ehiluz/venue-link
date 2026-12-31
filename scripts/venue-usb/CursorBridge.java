import java.io.DataInputStream;
import java.io.FileInputStream;
import java.io.FileDescriptor;
import java.io.FileOutputStream;
import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;

/** One raw ADB exec stream per OpenDisplay connection. No listener or installed app. */
public final class CursorBridge {
    public static void main(String[] args) throws Exception {
        DataInputStream input = new DataInputStream(new FileInputStream(FileDescriptor.in));
        FileOutputStream output = new FileOutputStream(FileDescriptor.out);
        byte[] bytes = new byte[256];
        try (DatagramSocket socket = new DatagramSocket()) {
            DatagramPacket packet = new DatagramPacket(bytes, 0, InetAddress.getByName("127.0.0.1"), 9001);
            output.write(1);
            while (true) {
                int count = input.read();
                if (count < 0) return;
                if (count > 0) {
                    input.readFully(bytes, 0, count);
                    packet.setLength(count);
                    socket.send(packet);
                }
                // Transport health only. OpenDisplay itself acknowledges the cursor flow.
                output.write(1);
            }
        }
    }
}
