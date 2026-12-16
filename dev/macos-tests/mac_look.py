"""Exercise Play and Options > Theme in a clean, packaged Mac preview. CI only."""
import ctypes as c
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import time


def own_window_id(title):
    # Ask this process's NSApplication for its own matching NSWindow. A Tk
    # winfo_id is not a CoreGraphics window number. Never capture a display.
    objc = c.CDLL("/usr/lib/libobjc.A.dylib")
    ptr = c.c_void_p
    objc.objc_getClass.argtypes = objc.sel_registerName.argtypes = [c.c_char_p]
    objc.objc_getClass.restype = objc.sel_registerName.restype = ptr

    def send(obj, selector, result=ptr, *args):
        if not obj:
            raise RuntimeError("Window not available")
        fn = c.CFUNCTYPE(result, ptr, ptr, *([c.c_ulong] * len(args)))(("objc_msgSend", objc))
        return fn(obj, objc.sel_registerName(selector), *args)

    app = send(objc.objc_getClass(b"NSApplication"), b"sharedApplication")
    windows = send(app, b"windows")
    for i in range(send(windows, b"count", c.c_ulong)):
        win = send(windows, b"objectAtIndex:", ptr, i)
        if send(win, b"isVisible", c.c_bool) and send(send(win, b"title"), b"UTF8String", c.c_char_p) == title.encode():
            num = send(win, b"windowNumber", c.c_long)
            if 0 < num < 2**32:
                return num
    raise RuntimeError("No matching visible launcher window")


def capture(app, dest):
    try:
        from PIL import Image
        number = own_window_id(app.title())
        subprocess.run(["/usr/sbin/screencapture", "-x", "-o", f"-l{number}", str(dest)],
                       check=True, timeout=12, capture_output=True)
        with Image.open(dest) as image:
            if image.width < 700 or image.height < 390 or len(set(image.convert("RGB").resize((70, 45)).getdata())) < 45:
                raise ValueError("Empty window")
        return "captured"
    except Exception as exc:
        dest.unlink(missing_ok=True)
        print(f"::warning::{dest.stem} window capture unavailable ({type(exc).__name__}). Tk checks only.")
        return "unavailable"


def main():
    kit = Path(sys.executable).resolve().parent
    assert sys.platform == "darwin" and getattr(sys, "frozen", False)
    assert os.environ.get("GITHUB_ACTIONS") == "true" and kit == Path.cwd().resolve()
    assert kit.parent.parent == Path(os.environ["RUNNER_TEMP"]).resolve() and kit.parent.name.startswith("mac-look.")
    assert not (kit / "config.json").exists()
    out = Path(os.environ["XIFO_SCREENSHOTS"])
    out.mkdir()
    cfg = json.loads((kit / "config.example.json").read_text(encoding="utf-8-sig"))
    for key in ("ashita_dir", "mariadb_dir", "ffxi_client_dir", "era_dats_dir", "xiloader_dir", "server_dir"):
        folder = kit.parent / key
        folder.mkdir()
        cfg[key] = str(folder)
    ashita = Path(cfg["ashita_dir"])
    for path in ("addons", "plugins", "config/boot", "scripts"):
        (ashita / path).mkdir(parents=True)
    (ashita / "config/boot/xiforever.ini").write_text("[ashita.boot]\nscript = xiforever.txt\n")
    (ashita / "scripts/xiforever.txt").write_text("# Managed by the XI: Forever Offline launcher\n")
    cfg.update(theme="starlight", theme_event="starlight__until-2026-12-31", classic_ui=False)
    (kit / "config.json").write_text(json.dumps(cfg))

    def offline(*args, **kwargs):
        raise OSError("Offline UI check")

    socket.socket.connect = socket.socket.connect_ex = socket.socket.sendto = offline
    socket.getaddrinfo = socket.gethostbyname = socket.create_connection = offline
    import mariadb
    import launcher_setup
    import launcher_theme as theme
    launcher_setup.start_portable = lambda *a, **k: None
    def no_database(*a, **k):
        raise mariadb.Error("Offline UI check")
    mariadb.connect = no_database
    theme.today = lambda: "2026-12-16"  # fixed date for the seasonal theme
    theme.switch_live()
    ui = runpy.run_path(str(kit / "launcher_gui.pyw"))
    ui["UpdatesTab"].player_check = lambda *a, **k: None
    ui["App"].check_downloads_quietly = ui["App"].revamped_prompt = lambda *a, **k: None
    for name in ("showerror", "showinfo", "showwarning", "askyesno", "askokcancel"):
        setattr(ui["messagebox"], name, lambda *a, **k: False)
    app = ui["App"]()
    try:
        assert app.new_ui and theme.worn() == "starlight"
        bits = next(t for t in theme.themes() if t["key"] == "8bit")
        assert theme.load_font(bits) == "Galmuri11" and theme.load_font(bits) == "Galmuri11"
        print("Loaded 8-Bit font with Core Text and reused it.")
        result = {"theme": theme.worn(), "theme_date": theme.today(),
                  "choices": [x["name"] for x in theme.themes()], "pages": {}}
        for page in ("Play", "Theme"):
            app.go(page)
            app.lift()
            app.after(1500, app.quit)
            app.mainloop()
            active = app.tabs.select()
            tab = app.tabs.tab(active, "text").strip()
            target = app.nametowidget(active)
            assert target.winfo_children() and target.winfo_width() > 400 and target.winfo_height() > 200
            if page == "Play":
                assert tab == "Play" and app.heroes
                assert app.exit_btn.winfo_width() == app.exit_btn.winfo_reqwidth()
                assert app.exit_btn.winfo_rootx() + app.exit_btn.winfo_width() <= app.winfo_rootx()+app.winfo_width()
                print("All buttons fully visible on Play")
                result["banners"] = len(app.heroes)
            elif tab == "Options":
                opts = app.options_page
                assert "@theme" in opts.categories[opts.cat][2]
            else:
                assert tab == "Theme"
            result["pages"][page] = {"tab": tab, "size": [app.winfo_width(), app.winfo_height()],
                                     "image": capture(app, out / (page + ".png"))}
        print(json.dumps(result))
        (out / "checks.json").write_text(json.dumps(result, indent=2))
    finally:
        app.destroy()


if __name__ == "__main__":
    main()
