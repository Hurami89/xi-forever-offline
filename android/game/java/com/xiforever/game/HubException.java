package com.xiforever.game;

/*
 * Why a Hub request did not work. The code is the Hub's own short word
 * ("invalid_code"), or one of this app's for a local problem; say() turns
 * it into a line a player can read.
 */
final class HubException extends Exception {
    static final String UNREACHABLE = "unreachable", PIN = "pin", TIMEOUT = "timeout", REPLY = "reply",
            REQUEST = "request", REFUSED = "refused";

    private static final long serialVersionUID = 1L;
    final String code;

    HubException(String code) {
        super(code);
        this.code = code;
    }

    HubException(String code, Throwable cause) {
        super(code, cause);
        this.code = code;
    }

    String say() {
        switch (code) {
        case UNREACHABLE:
            return "Can't reach The Hub. Check your connection and try again.";
        case TIMEOUT:
            return "The Hub did not answer in time. Try again.";
        case PIN:
            return "That server did not show The Hub's key, so nothing was sent. Look for a newer version of this app.";
        case REPLY:
            return "The Hub sent an answer this app does not understand. Look for a newer version of this app.";
        case REQUEST:
            return "This app could not make that request.";
        case REFUSED:
            return "The Hub said no. Refresh and try again.";
        default:
            break;
        }
        if (code.startsWith("HTTP "))
            return "The Hub answered with an error (" + code + "). Try again shortly.";
        // one of the Hub's own words: shown as it is, readable
        return "The Hub said: " + code.replace('_', ' ') + ".";
    }
}
