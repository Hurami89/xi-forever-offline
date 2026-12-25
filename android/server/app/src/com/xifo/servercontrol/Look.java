package com.xifo.servercontrol;

/**
 * The four looks of the XIFO app (Settings > Look), with the colours read from the app itself
 * (xiforever.com/app, version 2.2.8): panels, headers, buttons, tab bar, bottom bar, sheet and switches.
 */
final class Look {
    final String id, name, background;
    final boolean light;            // dark text on light panels (Frutiger Aero)
    final boolean cinzelTitles;     // section titles in Cinzel (Dark Fantasy), else Selawik Bold
    final boolean diamond;          // the small gold diamond before a section title
    final int panel, panelBorder, panelRadius;
    final int[] head;               // header strip gradient, or null for a flat header
    final int headLine;
    final int title, accent, text, muted, row;
    final int[] button;
    final int buttonBorder, buttonRadius, buttonText;
    final boolean buttonCinzel;
    final int tabBar, tabSel, tabSelText, tabOff;
    final int[] nav;
    final int navBorder, navOn, navOff;
    final int sheet, sheetBorder, sheetTitle;
    final int switchTrack, switchThumb;
    final int good, bad, warn;

    private Look(String id, String name, String background, boolean light, boolean cinzelTitles, boolean diamond,
            int panel, int panelBorder, int panelRadius, int[] head, int headLine,
            int title, int accent, int text, int muted, int row,
            int[] button, int buttonBorder, int buttonRadius, int buttonText, boolean buttonCinzel,
            int tabBar, int tabSel, int tabSelText, int tabOff,
            int[] nav, int navBorder, int navOn, int navOff,
            int sheet, int sheetBorder, int sheetTitle, int switchTrack, int switchThumb,
            int good, int bad, int warn) {
        this.id = id;
        this.name = name;
        this.background = background;
        this.light = light;
        this.cinzelTitles = cinzelTitles;
        this.diamond = diamond;
        this.panel = panel;
        this.panelBorder = panelBorder;
        this.panelRadius = panelRadius;
        this.head = head;
        this.headLine = headLine;
        this.title = title;
        this.accent = accent;
        this.text = text;
        this.muted = muted;
        this.row = row;
        this.button = button;
        this.buttonBorder = buttonBorder;
        this.buttonRadius = buttonRadius;
        this.buttonText = buttonText;
        this.buttonCinzel = buttonCinzel;
        this.tabBar = tabBar;
        this.tabSel = tabSel;
        this.tabSelText = tabSelText;
        this.tabOff = tabOff;
        this.nav = nav;
        this.navBorder = navBorder;
        this.navOn = navOn;
        this.navOff = navOff;
        this.sheet = sheet;
        this.sheetBorder = sheetBorder;
        this.sheetTitle = sheetTitle;
        this.switchTrack = switchTrack;
        this.switchThumb = switchThumb;
        this.good = good;
        this.bad = bad;
        this.warn = warn;
    }

    static final Look DARK_FANTASY = new Look("dark_fantasy", "Dark Fantasy", "bg_dark_fantasy", false, true, true,
            0xF50C142D, 0xFF7184AB, 6, new int[] { 0xFF273D73, 0xFF182956, 0xFF101B3A }, 0x2EAFC3E7,
            0xFFF5D693, 0xFFF5D693, 0xFFF0EDE2, 0xFFB5BFD2, 0x1AAFC3E7,
            new int[] { 0xFFF5D693, 0xFFD6AE64, 0xFFB38B48 }, 0xFFF3DFA0, 3, 0xFF1A0F06, true,
            0x4D000000, 0xFFD6AE64, 0xFF1A0F06, 0xFFF5D693,
            new int[] { 0xFF182956, 0xFF172247, 0xFF101B3A, 0xFF080E23 }, 0xFF7184AB, 0xFFF5D693, 0xFFB5BFD2,
            0xFF101A38, 0xFF7184AB, 0xFFF0EDE2, 0xFFD6AE64, 0xFFF3DFA0,
            0xFF7BD88F, 0xFFFF8A80, 0xFFF5D693);

    static final Look ONLINE_2003 = new Look("online_2003", "Online 2003", "bg_online_2003", false, false, false,
            0xFF171A22, 0xFF3A4256, 10, null, 0x248291B9,
            0xFFFFD447, 0xFFFFD447, 0xFFE4E8F2, 0xFF8E98B4, 0x14FFFFFF,
            new int[] { 0xFFFFEA8A, 0xFFFFD02E, 0xFFE2A81A, 0xFFF0BA22 }, 0xFF5A4200, 3, 0xFF1E1400, false,
            0x4D000000, 0xFFFFD02E, 0xFF1E1400, 0xFFFFFFFF,
            new int[] { 0xFF2A2E3A, 0xFF1C1F28, 0xFF15171E, 0xFF111318 }, 0xFF000000, 0xFFFFD447, 0xFF8E98B4,
            0xFF1A1D26, 0xFF3A4256, 0xFFE8ECF8, 0xFFFFD02E, 0xFF5A4200,
            0xFF7BD88F, 0xFFFF8A80, 0xFFFFD447);

    static final Look VANADIEL_2006 = new Look("vanadiel_2006", "Vana'diel 2006", "bg_vanadiel_2006", false, false, true,
            0xED0C122C, 0xFF4C5C98, 6, new int[] { 0xFF45569A, 0xFF26336E, 0xFF1A2454 }, 0x298C96C8,
            0xFFEBCB7C, 0xFFEBCB7C, 0xFFE9ECF7, 0xFF9DA8CC, 0x1A8C96C8,
            new int[] { 0xFFECD58E, 0xFFC9A048, 0xFF8E6C24 }, 0xFFF3E2A6, 3, 0xFF241800, false,
            0x4D000000, 0xFFC9A048, 0xFF241800, 0xFFF4E6B8,
            new int[] { 0xFF2A3A7A, 0xFF1E2A60, 0xFF182250, 0xFF121A40 }, 0xFF8E97C2, 0xFFF4E6B8, 0xFF9DA8CC,
            0xFF10183C, 0xFF4C5C98, 0xFFE9ECF7, 0xFFC9A048, 0xFFF3E2A6,
            0xFF7BD88F, 0xFFFF8A80, 0xFFEBCB7C);

    static final Look FRUTIGER_AERO = new Look("frutiger_aero", "Frutiger Aero", "bg_frutiger_aero", true, false, false,
            0xFFEEF6FD, 0xFF7F9DB9, 10, null, 0xFFD6E4F0,
            0xFF155AA8, 0xFF155AA8, 0xFF0B2A44, 0xFF4A6B84, 0xFFDCEBF8,
            new int[] { 0xFFC9F2A8, 0xFF5DC03A, 0xFF2E9A18, 0xFF45B32A }, 0xFF1D6A10, 14, 0xFFFFFFFF, false,
            0x4D000000, 0xFFFFFFFF, 0xFF155AA8, 0xFFFFFFFF,
            new int[] { 0xFF5FA2F7, 0xFF2E6DE0, 0xFF2457CF, 0xFF1E4DBA }, 0xFF0C3A9C, 0xFFFFFFFF, 0xBDFFFFFF,
            0xFFFFFFFF, 0xFF7F9DB9, 0xFF0B2A44, 0xFF2E7FE6, 0xFF0B3D91,
            0xFF1E8E3E, 0xFFC62828, 0xFFB26A00);

    static final Look[] ALL = { DARK_FANTASY, ONLINE_2003, VANADIEL_2006, FRUTIGER_AERO };

    static Look byId(String id) {
        for (Look l : ALL) {
            if (l.id.equals(id)) {
                return l;
            }
        }
        return DARK_FANTASY;
    }
}
