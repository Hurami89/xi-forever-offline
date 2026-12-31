package com.xiforever.game;

import android.os.Handler;
import android.os.Looper;
import android.util.Log;

import java.io.Closeable;
import java.io.IOException;
import java.io.InputStream;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.util.UUID;

import com.rubymatrix.xionanything.GameActivity;
import com.xifo.servercontrol.PauseTermux;

/** A process-owned lease on one running map. Closing the socket releases its pause. */
final class PauseChannel implements Closeable {
    interface Listener {
        void reply(PauseChannel source, String line);
        void closed(PauseChannel source);
    }

    private final Handler main = new Handler(Looper.getMainLooper());
    private final Listener listener;
    private volatile ServerSocket server;
    private final String bridgeKey = UUID.randomUUID().toString();
    private final String appKey = UUID.randomUUID().toString();
    private volatile Socket connected;
    private volatile boolean closed;

    PauseChannel(final GameActivity game, final String login, Listener listener) {
        this.listener = listener;
        new Thread(new Runnable() {
            @Override
            public void run() {
                read(game, login);
            }
        }, "offline-pause-lease").start();
    }

    private void read(final GameActivity game, final String login) {
        try (final ServerSocket listenerSocket = new ServerSocket(0, 4, InetAddress.getByName("127.0.0.1"))) {
            server = listenerSocket;
            if (closed)
                return;
            listenerSocket.setSoTimeout(10000);
            main.post(new Runnable() {
                @Override
                public void run() {
                    if (closed)
                        return;
                    try {
                        PauseTermux.open(game, listenerSocket.getLocalPort(), bridgeKey, appKey, login);
                    } catch (Exception e) {
                        Log.w("XIFO", "Could not start the Termux pause bridge: " + e.getClass().getSimpleName());
                        close();
                    }
                }
            });
            try (Socket peer = listenerSocket.accept()) {
                connected = peer;
                listenerSocket.close();
                if (closed)
                    return;
                peer.setSoTimeout(5000);
                InputStream in = peer.getInputStream();
                if (!bridgeKey.equals(line(in)))
                    return;
                write(peer, appKey);
                String capability = line(in);
                if (!"XIFO_SOLO_LEASE_1".equals(capability)) {
                    Log.w("XIFO", "The phone server did not advertise a pause lease");
                    return;
                }
                peer.setSoTimeout(0);
                postReply(capability);
                while (!closed)
                    postReply(line(in));
            }
        } catch (SocketTimeoutException e) {
            if (!closed)
                Log.w("XIFO", "Timed out waiting for the Termux pause bridge");
        } catch (IOException e) {
            if (!closed)
                Log.w("XIFO", "The Termux pause connection ended: " + e.getClass().getSimpleName());
        } finally {
            close();
            main.post(new Runnable() {
                @Override
                public void run() {
                    listener.closed(PauseChannel.this);
                }
            });
        }
    }

    private void postReply(final String reply) {
        main.post(new Runnable() {
            @Override
            public void run() {
                listener.reply(PauseChannel.this, reply);
            }
        });
    }

    void send(final String command) {
        new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    Socket peer = connected;
                    if (peer != null && !closed)
                        write(peer, command);
                } catch (IOException e) {
                    close();
                }
            }
        }, "offline-pause-command").start();
    }

    private static void write(Socket peer, String value) throws IOException {
        peer.getOutputStream().write((value + "\n").getBytes(StandardCharsets.US_ASCII));
    }

    private static String line(InputStream in) throws IOException {
        StringBuilder value = new StringBuilder();
        while (value.length() < 128) {
            int next = in.read();
            if (next == '\n')
                return value.toString();
            if (next < 32 || next > 126)
                break;
            value.append((char) next);
        }
        throw new IOException("Invalid or incomplete pause reply");
    }

    @Override
    public void close() {
        closed = true;
        closeQuietly(server);
        closeQuietly(connected);
    }

    private static void closeQuietly(Closeable endpoint) {
        if (endpoint != null) {
            try {
                endpoint.close();
            } catch (IOException ignored) {
                // Closing the owning process also releases every endpoint.
            }
        }
    }
}
