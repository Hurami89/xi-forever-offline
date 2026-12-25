package android.graphics.drawable;

import java.util.ArrayList;
import java.util.List;

public class StateListDrawable extends Drawable {
    public final List<int[]> states = new ArrayList<>();
    public final List<Drawable> drawables = new ArrayList<>();

    public void addState(int[] state, Drawable drawable) {
        states.add(state);
        drawables.add(drawable);
    }

    /* The drawable for a view that is selected or not: the first state list that fits. */
    public Drawable pick(boolean selected) {
        for (int i = 0; i < states.size(); i++) {
            boolean fits = true;
            for (int state : states.get(i))
                if (state == android.R.attr.state_selected ? !selected : state != 0)
                    fits = false;
            if (fits)
                return drawables.get(i);
        }
        return null;
    }
}
