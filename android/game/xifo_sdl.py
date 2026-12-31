"""Stage the XIFO lifecycle hooks in SDL's pinned Java source."""

# GPL-3.0. Modified for XIFO Hub on 2026-12-27.
# Raw-clock background execution and cooperative pause share the SDL lifecycle gate.

import hashlib

SDL_ACTIVITY = "org/libsdl/app/SDLActivity.java"
SDL_ACTIVITY_SHA256 = "6abe95f1a7e98fff492c34ff689b2b5d168f4ecddc72a80fc17a2af0813da0c5"


def stage_sdl_java(source, staging):
    original = (source / SDL_ACTIVITY).read_bytes()
    if hashlib.sha256(original).hexdigest() != SDL_ACTIVITY_SHA256:
        raise ValueError("Expected SDLActivity.java from SDL 3.4.16. Review lifecycle hooks before updating SDL.")
    text = original.decode("utf-8")
    text = text.replace("    // Setup\n", """    private boolean mXifoCreateRejected;

    protected boolean xifoAllowCreate() {
        return true;
    }

    // Setup
""", 1)
    text = text.replace("        super.onCreate(savedInstanceState);\n", """        super.onCreate(savedInstanceState);
        if (!xifoAllowCreate()) {
            mXifoCreateRejected = true;
            return;
        }
""", 1)
    text = text.replace('        Log.v(TAG, "onDestroy()");\n', '''        Log.v(TAG, "onDestroy()");
        if (mXifoCreateRejected) {
            super.onDestroy();
            return;
        }
''', 1)
    text = text.replace("""               SDLActivity.handleNativeState();
           }
        }
    }
""", """               SDLActivity.handleNativeState();
           } else if (mXifoBackgroundExecution) {
               SDLActivity.handleNativeState();
           }
        }
    }
""", 1)
    text = text.replace("    /* Transition to next state */\n    public static void handleNativeState() {\n", """
    private static boolean mXifoBackgroundExecution;
    private static boolean mXifoCooperativePause;
    private static boolean mXifoClockPaused;

    private static native void nativeSetXifoClockPaused(boolean paused);

    protected static void setXifoCooperativePause(boolean paused) {
        mXifoCooperativePause = paused;
        if (paused && !mXifoClockPaused) {
            nativeSetXifoInputEnabled(false);
            nativeSetXifoClockPaused(true);
            mXifoClockPaused = true;
        }
        handleNativeState();
    }

    private static void releaseXifoClock() {
        if (mXifoClockPaused) {
            nativeSetXifoClockPaused(false);
            mXifoClockPaused = false;
        }
    }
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
            nativeSetXifoInputEnabled(!mXifoCooperativePause);
        }
        handleNativeState();
    }

    /* Transition to next state */
    public static void handleNativeState() {
        if (mXifoCooperativePause) {
            if (mCurrentNativeState != NativeState.PAUSED) {
                nativePause();
                if (mSurface != null)
                    mSurface.handlePause();
                mCurrentNativeState = NativeState.PAUSED;
            }
            return;
        }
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
                    releaseXifoClock();
                    nativeResume();
                    mCurrentNativeState = NativeState.RESUMED;
                }
                return;
            }
        }
""", 1)
    text = text.replace("            SDLActivity.nativeSendQuit();\n",
                        "            releaseXifoClock();\n            SDLActivity.nativeSendQuit();\n", 1)
    text = text.replace("                    nativeResume();\n                }\n                mSurface.handleResume();",
                        "                    releaseXifoClock();\n"
                        "                    if (!mXifoBackgroundExecution) nativeSetXifoInputEnabled(true);\n"
                        "                    nativeResume();\n                }\n                mSurface.handleResume();", 1)
    patched = staging / SDL_ACTIVITY
    patched.parent.mkdir(parents=True, exist_ok=True)
    patched.write_bytes(text.encode("utf-8"))
    return [patched if file == source / SDL_ACTIVITY else file for file in sorted(source.rglob("*.java"))]
