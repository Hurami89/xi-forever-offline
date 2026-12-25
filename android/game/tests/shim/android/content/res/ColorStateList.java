package android.content.res;

public class ColorStateList {
    public final int[][] states;
    public final int[] colors;

    public ColorStateList(int[][] states, int[] colors) {
        if (states.length != colors.length)
            throw new IllegalArgumentException("one colour for each state");
        this.states = states;
        this.colors = colors;
    }

    public static ColorStateList valueOf(int colour) {
        return new ColorStateList(new int[][] {{}}, new int[] {colour});
    }

    /* The colour for a view that is selected or not: the first state list that fits. */
    public int pick(boolean selected) {
        for (int i = 0; i < states.length; i++) {
            boolean fits = true;
            for (int state : states[i])
                if (state == android.R.attr.state_selected ? !selected : state != 0)
                    fits = false;
            if (fits)
                return colors[i];
        }
        return colors[colors.length - 1];
    }
}
