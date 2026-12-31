package com.xiforever.game;

/**
 * Deterministic state machine for solo cooperative pause (manual and automatic).
 * Enforces the single-in-flight wire command rule required by xifo_pause.py.
 */
final class PauseState {
    enum Phase { PROBING, WAITING, RUNNING, PAUSING, PAUSED, RESUMING, CLOSED }

    private static final long[] RETRY_DELAYS_MS = {1000, 3000, 8000};

    interface Host {
        boolean canManualPause();

        boolean canAutoPause();

        void setClientPaused(boolean paused);

        void sendCommand(String command);

        void openTransport();

        void scheduleRetry(long delayMs);

        void cancelRetry();

        void armTimeout();

        void clearTimeout();

        void closeTransport();

        void notifyUser(String message);

        void render(Phase phase, boolean eligible, boolean manualPause);
    }

    private final Host host;
    private final boolean autoPauseEnabled;
    private Phase phase = Phase.PROBING;
    private boolean pauseAfterResume;
    private boolean eligible;
    private boolean manualPause;
    private boolean backgrounded;
    private int retryCount;

    PauseState(Host host, boolean autoPauseEnabled) {
        this.host = host;
        this.autoPauseEnabled = autoPauseEnabled;
    }

    void start() {
        phase = Phase.PROBING;
        host.openTransport();
        host.armTimeout();
        host.render(phase, eligible, manualPause);
    }

    void retry() {
        if (phase == Phase.WAITING && !backgrounded)
            start();
    }

    Phase phase() {
        return phase;
    }

    boolean isManualPause() {
        return manualPause;
    }

    boolean isEligible() {
        return eligible;
    }

    boolean blocksInput() {
        return phase == Phase.PAUSING || phase == Phase.PAUSED || phase == Phase.RESUMING;
    }

    void requestManualPause() {
        if (phase == Phase.WAITING && !backgrounded) {
            host.cancelRetry();
            retry();
        }
        if (phase == Phase.PROBING) {
            host.notifyUser("Connecting to the phone server for pause. Try again in a moment.");
            return;
        }
        if (phase != Phase.RUNNING || !host.canManualPause())
            return;
        // The last status can be stale after login or zoning. The lease request
        // checks admission and the live character again on the server.
        manualPause = true;
        pauseAfterResume = false;
        phase = Phase.PAUSING;
        host.setClientPaused(true);
        host.render(phase, eligible, manualPause);
        host.sendCommand("PAUSE");
        host.armTimeout();
    }

    void requestManualResume() {
        if (phase != Phase.PAUSED)
            return;
        manualPause = false;
        pauseAfterResume = false;
        beginResume();
    }

    void onActivityBackgrounded() {
        if (backgrounded)
            return;
        backgrounded = true;
        if (phase == Phase.WAITING)
            host.cancelRetry();
        if (!autoPauseEnabled || phase == Phase.CLOSED || manualPause)
            return;
        if (phase == Phase.RUNNING) {
            if (host.canAutoPause())
                beginAutoPause();
        } else if (phase == Phase.RESUMING) {
            pauseAfterResume = true;
        }
    }

    void onActivityForegrounded() {
        boolean returned = backgrounded;
        backgrounded = false;
        if (returned && phase == Phase.WAITING) {
            retryCount = 0;
            scheduleRetry();
        }
    }

    private void beginAutoPause() {
        manualPause = false;
        pauseAfterResume = false;
        phase = Phase.PAUSING;
        host.setClientPaused(true);
        host.render(phase, eligible, manualPause);
        host.sendCommand("PAUSE");
        host.armTimeout();
    }

    private void beginResume() {
        phase = Phase.RESUMING;
        host.render(phase, eligible, manualPause);
        host.sendCommand("RESUME");
        host.armTimeout();
    }

    void onReply(String line) {
        if (phase == Phase.CLOSED || phase == Phase.WAITING)
            return;
        if ("ELIGIBLE".equals(line) || "INELIGIBLE".equals(line)) {
            if (phase == Phase.PROBING)
                return;
            eligible = "ELIGIBLE".equals(line);
            if (eligible && phase == Phase.RUNNING)
                retryCount = 0;
            if (autoPauseEnabled && backgrounded && !manualPause && phase == Phase.RUNNING
                    && eligible && host.canAutoPause()) {
                beginAutoPause();
                return;
            }
            host.render(phase, eligible, manualPause);
            return;
        }
        if (phase == Phase.PROBING && "XIFO_SOLO_LEASE_1".equals(line)) {
            phase = Phase.RUNNING;
            host.clearTimeout();
            host.render(phase, eligible, manualPause);
            return;
        }
        if (phase == Phase.PAUSING && "PAUSED".equals(line)) {
            host.clearTimeout();
            phase = Phase.PAUSED;
            host.render(phase, eligible, manualPause);
            return;
        }
        if (phase == Phase.PAUSING && "REFUSED".equals(line)) {
            host.clearTimeout();
            boolean wasManual = manualPause;
            eligible = false;
            manualPause = false;
            pauseAfterResume = false;
            phase = Phase.RUNNING;
            host.setClientPaused(false);
            if (wasManual)
                host.notifyUser("Could not pause. Your character must be alone and fully in the world.");
            host.render(phase, eligible, manualPause);
            return;
        }
        if (phase == Phase.RESUMING && "RUNNING".equals(line)) {
            host.clearTimeout();
            manualPause = false;
            if (pauseAfterResume && backgrounded && host.canAutoPause()) {
                pauseAfterResume = false;
                phase = Phase.PAUSING;
                host.render(phase, eligible, manualPause);
                host.sendCommand("PAUSE");
                host.armTimeout();
                return;
            }
            pauseAfterResume = false;
            phase = Phase.RUNNING;
            host.setClientPaused(false);
            host.render(phase, eligible, manualPause);
            return;
        }
        onFailure();
    }

    void onTimeout() {
        onFailure();
    }

    void onClosed() {
        onFailure();
    }

    private void onFailure() {
        if (phase == Phase.CLOSED || phase == Phase.WAITING)
            return;
        if (blocksInput())
            host.notifyUser("The pause connection closed. Returning to the game.");
        retireTransport(Phase.WAITING);
        if (!backgrounded)
            scheduleRetry();
    }

    private void scheduleRetry() {
        if (retryCount < RETRY_DELAYS_MS.length)
            host.scheduleRetry(RETRY_DELAYS_MS[retryCount++]);
    }

    void close() {
        if (phase == Phase.CLOSED)
            return;
        host.cancelRetry();
        retireTransport(Phase.CLOSED);
    }

    private void retireTransport(Phase next) {
        boolean wasPaused = blocksInput();
        phase = next;
        pauseAfterResume = false;
        manualPause = false;
        eligible = false;
        host.clearTimeout();
        host.closeTransport();
        if (wasPaused)
            host.setClientPaused(false);
        host.render(phase, eligible, manualPause);
    }
}
