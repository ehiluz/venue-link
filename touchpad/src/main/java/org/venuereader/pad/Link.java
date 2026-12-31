package org.venuereader.pad;

import android.net.LocalServerSocket;
import android.net.LocalSocket;
import android.os.SystemClock;
import java.io.DataInputStream;
import java.io.DataOutputStream;
import java.io.IOException;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.TimeUnit;

/** One ADB session. The shell is the only permitted peer. No network permission. */
final class Link implements Gestures.Sink {
    interface Listener { void connected(); void disconnected(); }
    private final ArrayBlockingQueue<int[]> queue = new ArrayBlockingQueue<>(96);
    private final Listener listener;
    private volatile LocalServerSocket server;
    private volatile LocalSocket socket;
    private volatile boolean closed, ready;
    volatile boolean supportsSpaces, supportsOverview, supportsPinch, supportsPages;
    volatile int doubleClickMs;
    private volatile long ack;
    Link(Listener listener) { this.listener=listener; }
    void start(String token) {
        new Thread(()->serve(token),"Venue-USB").start();
    }
    public void send(int op,int x,int y) {
        if (ready && !closed && !queue.offer(new int[]{op,x,y})) close();
    }
    synchronized void close() {
        closed=true;
        try { if (server!=null) server.close(); } catch (IOException ignored) {}
        // API 22 keeps a LocalSocket open while the ACK thread is reading.
        // Explicit half-closes unblock both the receiver and our reader on pause.
        LocalSocket client=socket;
        if (client!=null) {
            try { client.shutdownOutput(); } catch (IOException ignored) {}
            try { client.shutdownInput(); } catch (IOException ignored) {}
            try { client.close(); } catch (IOException ignored) {}
        }
    }
    private void serve(String token) {
        try {
            server=new LocalServerSocket("venuepad."+token);
            if (closed) return;
            LocalSocket client=server.accept();
            socket=client;
            if (closed || client.getPeerCredentials().getUid()!=2000) return;
            DataOutputStream out=new DataOutputStream(client.getOutputStream());
            // v1.2 peers only advertise horizontal swipes for an exact v1.2 probe.
            // Read all replies before enabling touch input to avoid changing modes mid-swipe.
            int[] probes={12,13,14,16,17};
            for (int version:probes) {
                out.writeInt(0); out.writeInt(1); out.writeInt(version);
            }
            ack=SystemClock.elapsedRealtime();
            new Thread(()->{
                try {
                    DataInputStream in=new DataInputStream(client.getInputStream());
                    int replies=0;
                    while (!closed) {
                        int capability=in.readUnsignedByte();
                        // Only the exact v1.7 probe allows a multi-byte response.
                        // Older helpers return a single 1, leaving timed drags disabled.
                        if (capability==6 && replies<probes.length && probes[replies]==17) {
                            doubleClickMs=in.readUnsignedShort();
                        } else if (capability<1 || capability>5) break;
                        if (replies<probes.length) {
                            supportsSpaces |= capability==2 || capability==3;
                            supportsOverview |= capability==3;
                            supportsPinch |= capability==4;
                            supportsPages |= capability==5;
                            if (++replies==probes.length) { ready=true; listener.connected(); }
                        }
                        ack=SystemClock.elapsedRealtime();
                    }
                } catch (IOException ignored) {} finally { close(); }
            },"Venue-ack").start();
            long ping=ack+950;
            byte[] data=new byte[12];
            while (!closed) {
                long now=SystemClock.elapsedRealtime();
                if (now-ack>4500) break;
                if (now>=ping) {
                    out.writeInt(0); out.writeInt(1); out.writeInt(14);
                    ping=now+950;
                }
                int[] msg=queue.poll(900,TimeUnit.MILLISECONDS);
                if (msg!=null) {
                    for (int i=0;i<12;i++) data[i]=(byte)(msg[i/4] >>> (24-8*(i%4)));
                    out.write(data);
                }
            }
        } catch (IOException | InterruptedException ignored) {
            // USB loss and session replacement both end this activity.
        } finally {
            close(); listener.disconnected();
        }
    }
}
