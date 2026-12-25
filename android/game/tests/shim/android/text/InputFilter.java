package android.text;

public interface InputFilter {
    class LengthFilter implements InputFilter {
        private final int most;

        public LengthFilter(int most) {
            this.most = most;
        }

        public int getMax() {
            return most;
        }
    }
}
