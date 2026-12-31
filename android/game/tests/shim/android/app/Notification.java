package android.app;

import android.content.Context;
import java.util.ArrayList;
import java.util.List;

public class Notification {
    public CharSequence title, text;
    public boolean ongoing;
    public PendingIntent content;
    public final List<Action> actions = new ArrayList<>();

    public static final class Builder {
        private final Notification note = new Notification();
        public Builder(Context context, String channel) {}
        public Builder setSmallIcon(int icon) { return this; }
        public Builder setContentTitle(CharSequence title) { note.title = title; return this; }
        public Builder setContentText(CharSequence text) { note.text = text; return this; }
        public Builder setContentIntent(PendingIntent intent) { note.content = intent; return this; }
        public Builder addAction(Action action) { note.actions.add(action); return this; }
        public Builder setOngoing(boolean ongoing) { note.ongoing = ongoing; return this; }
        public Builder setOnlyAlertOnce(boolean once) { return this; }
        public Notification build() { return note; }
    }

    public static final class Action {
        public final CharSequence label;
        public final PendingIntent intent;
        private Action(CharSequence label, PendingIntent intent) { this.label = label; this.intent = intent; }

        public static final class Builder {
            private final Action action;
            public Builder(Object icon, CharSequence label, PendingIntent intent) { action = new Action(label, intent); }
            public Action build() { return action; }
        }
    }
}
