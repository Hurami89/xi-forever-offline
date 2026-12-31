"""Stage the XIFO lifecycle hooks in SDL's pinned Java source."""

# GPL-3.0. Modified for XIFO Hub on 2026-12-27.

import hashlib

SDL_ACTIVITY = "org/libsdl/app/SDLActivity.java"
SDL_ACTIVITY_SHA256 = "6abe95f1a7e98fff492c34ff689b2b5d168f4ecddc72a80fc17a2af0813da0c5"


def replace(text, anchor, replacement):
    if text.count(anchor) != 1:
        raise ValueError(f"SDLActivity changed near {anchor[:65]!r}")
    return text.replace(anchor, replacement)


def activity(text):
    text = replace(text, "    // Setup\n", """    private boolean mXifoCreateRejected;

    protected boolean xifoAllowCreate() {
        return true;
    }

    // Setup
""")
    text = replace(text, "        super.onCreate(savedInstanceState);\n", """        super.onCreate(savedInstanceState);
        if (!xifoAllowCreate()) {
            mXifoCreateRejected = true;
            return;
        }
""")
    text = replace(text, '        Log.v(TAG, "onDestroy()");\n', '''        Log.v(TAG, "onDestroy()");
        if (mXifoCreateRejected) {
            super.onDestroy();
            return;
        }
''')
    text = replace(text, """               SDLActivity.handleNativeState();
           }
        }
    }
""", """               SDLActivity.handleNativeState();
           } else if (mXifoBackgroundExecution) {
               SDLActivity.handleNativeState();
           }
        }
    }
""")
    text = replace(text, "    /* Transition to next state */\n    public static void handleNativeState() {\n", """
    private static boolean mXifoBackgroundExecution;
    private static boolean mXifoPresentationVisible = true;
    private static native void nativeSetXifoPresentationVisible(boolean visible);
    private static native void nativeSetXifoInputEnabled(boolean enabled);

    // Called on the activity thread after promotion or when foreground service coverage ends.
    protected static void setXifoBackgroundExecution(boolean enabled) {
        mXifoBackgroundExecution = enabled;
        if (!enabled) {
            if (!mXifoPresentationVisible) {
                mXifoPresentationVisible = true;
                nativeSetXifoPresentationVisible(true);
            }
            nativeSetXifoInputEnabled(true);
        }
        handleNativeState();
    }

    // SDL's destroy event wakes a suspended native loop. Do not run a normal
    // pause/resume transition or reopen input/presentation on the way to quit.
    protected static void stopXifoBackgroundForDestroy() {
        if (mXifoBackgroundExecution) {
            mXifoBackgroundExecution = false;
            nativeSetXifoInputEnabled(false);
            if (mXifoPresentationVisible) {
                mXifoPresentationVisible = false;
                nativeSetXifoPresentationVisible(false);
            }
        }
    }

    /* Transition to next state */
    public static void handleNativeState() {
        if (mXifoBackgroundExecution) {
            boolean visible = mNextNativeState == NativeState.RESUMED &&
                    mSurface != null && mSurface.mIsSurfaceReady &&
                    (mHasFocus || mHasMultiWindow) && mIsResumedCalled;
            nativeSetXifoInputEnabled(visible && mHasFocus);
            if (mXifoPresentationVisible != visible) {
                mXifoPresentationVisible = visible;
                nativeSetXifoPresentationVisible(visible);
                if (visible && mCurrentNativeState == NativeState.RESUMED) {
                    mSurface.handleResume();
                } else if (!visible && mSurface != null) {
                    mSurface.handlePause();
                }
            }
            if (!visible && mSDLThread != null) {
                // The surface can disappear while the SDL/guest thread keeps pumping.
                // If promotion raced with the normal SDL pause, wake that thread too.
                if (mCurrentNativeState == NativeState.PAUSED) {
                    nativeResume();
                    mCurrentNativeState = NativeState.RESUMED;
                }
                return;
            }
        }
""")
    for callback in ("onResume()", "onPause()", "onStart()", "onStop()",
                     "onTrimMemory(level)", "onConfigurationChanged(newConfig)",
                     "onActivityResult(requestCode, resultCode, data)"):
        call = f"        super.{callback};\n"
        text = replace(text, call, call + "        if (mXifoCreateRejected) return;\n")
    call = "        super.onWindowFocusChanged(hasFocus);\n"
    text = replace(text, call, call + "        if (mXifoCreateRejected || mBrokenLibraries) return;\n")
    anchor = "    public boolean dispatchKeyEvent(KeyEvent event) {\n"
    text = replace(text, anchor, anchor + "        if (mXifoCreateRejected) return false;\n")
    anchor = "    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {\n"
    text = replace(text, anchor, anchor + "        if (mXifoCreateRejected) return;\n")
    return text


def stage_sdl_java(source, staging):
    original = (source / SDL_ACTIVITY).read_bytes()
    if hashlib.sha256(original).hexdigest() != SDL_ACTIVITY_SHA256:
        raise ValueError("Expected SDLActivity.java from SDL 3.4.16. Review lifecycle hooks before updating SDL.")
    text = activity(original.decode("utf-8"))
    patched = staging / SDL_ACTIVITY
    patched.parent.mkdir(parents=True, exist_ok=True)
    patched.write_bytes(text.encode("utf-8"))
    return [patched if file == source / SDL_ACTIVITY else file for file in sorted(source.rglob("*.java"))]
