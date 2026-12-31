package com.xiforever.game;

import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.LayerDrawable;
import android.os.Handler;
import android.os.Looper;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.ImageButton;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;

import com.rubymatrix.xionanything.GameActivity;

/** Activity-thread UI and client side of the cooperative pause transition. */
public final class OfflinePause implements PauseChannel.Listener, PauseState.Host {
    private final GameActivity game;
    private final String login;
    private final FrameLayout layer;
    private final ImageButton pauseButton;
    private final LinearLayout menu;
    private final TextView title;
    private final Button resume;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final Runnable timeout = new Runnable() {
        @Override
        public void run() {
            state.onTimeout();
        }
    };
    private final Runnable retry = new Runnable() {
        @Override
        public void run() {
            state.retry();
        }
    };
    private final PauseState state;
    private PauseChannel channel;

    public static OfflinePause attach(GameActivity game, android.view.ViewGroup root) {
        String login = ClientForegroundService.pauseLogin(game);
        return login == null ? null : new OfflinePause(game, root, login, ClientForegroundService.autoPause(game));
    }

    private OfflinePause(GameActivity game, android.view.ViewGroup root, String login, boolean autoPause) {
        this.game = game;
        this.login = login;
        Look look = new Look(game);
        layer = new FrameLayout(game);
        root.addView(layer, new android.view.ViewGroup.LayoutParams(-1, -1));

        pauseButton = new ImageButton(game);
        pauseButton.setContentDescription("Pause");
        pauseButton.setTooltipText("Pause");
        pauseButton.setBackgroundTintList(null);
        pauseButton.setBackground(look.pressed(look.fill(Look.BAR, Look.STEEL, 24)));
        pauseButton.setPadding(0, 0, 0, 0);
        pauseButton.setScaleType(ImageView.ScaleType.CENTER);
        pauseButton.setImageDrawable(pauseIcon(look));
        pauseButton.setVisibility(View.GONE);
        pauseButton.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                state.requestManualPause();
            }
        });
        FrameLayout.LayoutParams corner = new FrameLayout.LayoutParams(look.dp(48), look.dp(48),
                Gravity.TOP | Gravity.END);
        corner.setMarginEnd(look.dp(12));
        corner.topMargin = look.dp(10);
        layer.addView(pauseButton, corner);

        menu = new LinearLayout(game);
        menu.setOrientation(LinearLayout.VERTICAL);
        menu.setPadding(look.dp(20), look.dp(18), look.dp(20), look.dp(18));
        menu.setBackground(look.section());
        menu.setVisibility(View.GONE);
        layer.addView(menu, new FrameLayout.LayoutParams(look.dp(260), -2, Gravity.CENTER));
        title = new TextView(game);
        title.setTypeface(look.title);
        title.setTextColor(Look.GOLD);
        title.setTextSize(20);
        title.setGravity(Gravity.CENTER);
        menu.addView(title);
        resume = menuButton(look, "Resume Game", true);
        resume.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                state.requestManualResume();
            }
        });
        Button exit = menuButton(look, "Exit Game", false);
        exit.setOnClickListener(new View.OnClickListener() {
            @Override
            public void onClick(View view) {
                close();
                game.finishAndRemoveTask();
            }
        });

        state = new PauseState(this, autoPause);
        state.start();
    }

    private Drawable pauseIcon(Look look) {
        LayerDrawable icon = new LayerDrawable(new Drawable[] {look.fill(Look.GOLD, 0, 1), look.fill(Look.GOLD, 0, 1)});
        int bar = look.dp(4);
        int offset = look.dp(6);
        icon.setLayerSize(0, bar, look.dp(15));
        icon.setLayerSize(1, bar, look.dp(15));
        icon.setLayerGravity(0, Gravity.LEFT | Gravity.CENTER_VERTICAL);
        icon.setLayerGravity(1, Gravity.RIGHT | Gravity.CENTER_VERTICAL);
        icon.setLayerInset(0, 0, 0, offset, 0);
        icon.setLayerInset(1, offset, 0, 0, 0);
        return icon;
    }

    private Button menuButton(Look look, String label, boolean primary) {
        Button button = new Button(game);
        button.setText(label);
        button.setAllCaps(false);
        button.setTypeface(look.semi);
        button.setBackgroundTintList(null);
        button.setBackground(look.button(primary));
        button.setTextColor(new ColorStateList(
                new int[][] {{android.R.attr.state_enabled}, {}},
                new int[] {primary ? Look.DARK_INK : Look.INK, 0xFF655943}));
        LinearLayout.LayoutParams box = new LinearLayout.LayoutParams(-1, look.dp(48));
        box.topMargin = look.dp(8);
        menu.addView(button, box);
        return button;
    }

    public boolean blocksInput() {
        return state.blocksInput();
    }

    public void onActivityPaused() {
        state.onActivityBackgrounded();
    }

    public void onActivityStopped() {
        state.onActivityBackgrounded();
    }

    public void onActivityResumed() {
        state.onActivityForegrounded();
    }

    @Override
    public boolean canManualPause() {
        return game.canPauseGameplay();
    }

    @Override
    public boolean canAutoPause() {
        return game.canAutoPauseGameplay();
    }

    @Override
    public void setClientPaused(boolean paused) {
        game.setCooperativePause(paused);
    }

    @Override
    public void sendCommand(String command) {
        if (channel != null)
            channel.send(command);
    }

    @Override
    public void openTransport() {
        channel = new PauseChannel(game, login, this);
    }

    @Override
    public void scheduleRetry(long delayMs) {
        main.removeCallbacks(retry);
        main.postDelayed(retry, delayMs);
    }

    @Override
    public void cancelRetry() {
        main.removeCallbacks(retry);
    }

    @Override
    public void armTimeout() {
        main.removeCallbacks(timeout);
        main.postDelayed(timeout, 20000);
    }

    @Override
    public void clearTimeout() {
        main.removeCallbacks(timeout);
    }

    @Override
    public void closeTransport() {
        PauseChannel previous = channel;
        channel = null;
        if (previous != null)
            previous.close();
    }

    @Override
    public void notifyUser(String text) {
        Toast.makeText(game, text, Toast.LENGTH_LONG).show();
    }

    @Override
    public void render(PauseState.Phase phase, boolean eligible, boolean manualPause) {
        boolean paused = phase == PauseState.Phase.PAUSING
                || phase == PauseState.Phase.PAUSED
                || phase == PauseState.Phase.RESUMING;
        layer.setClickable(paused);
        layer.setBackgroundColor(paused ? 0x99000000 : Color.TRANSPARENT);
        menu.setVisibility(paused ? View.VISIBLE : View.GONE);
        pauseButton.setVisibility(!paused && phase != PauseState.Phase.CLOSED ? View.VISIBLE : View.GONE);
        resume.setEnabled(phase == PauseState.Phase.PAUSED);
        title.setText(phase == PauseState.Phase.PAUSING ? "Pausing world…" :
                phase == PauseState.Phase.RESUMING ? "Resuming world…" : "World paused");
        ClientForegroundService.pauseChanged(game, paused);
    }

    @Override
    public void reply(PauseChannel source, String line) {
        if (source == channel)
            state.onReply(line);
    }

    @Override
    public void closed(PauseChannel source) {
        if (source == channel)
            state.onClosed();
    }

    public void close() {
        state.close();
    }
}
