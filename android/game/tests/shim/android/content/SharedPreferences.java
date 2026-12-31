package android.content;

public interface SharedPreferences {
    String getString(String key, String otherwise);

    default boolean getBoolean(String key, boolean otherwise) {
        return Boolean.parseBoolean(getString(key, Boolean.toString(otherwise)));
    }

    Editor edit();

    interface Editor {
        Editor putString(String key, String value);

        default Editor putBoolean(String key, boolean value) {
            return putString(key, Boolean.toString(value));
        }

        Editor remove(String key);

        boolean commit();

        void apply();
    }
}
