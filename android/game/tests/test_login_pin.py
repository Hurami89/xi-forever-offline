"""The game's own check of the server's key (XIFO_LOGIN_PIN), run for real on a PC.

  python3 android/game/tests/test_login_pin.py <clean XI on Anything checkout at the pinned revision>

It takes the checkout's host/signin/lsb_login.c, adds the overlay's check (apply.login), builds it with the
checkout's own TLS library for this machine and opens TLS links to a stand-in server:
  - no pin set: the link opens, as on any world;
  - the server's own pin: the link opens;
  - another key's pin, or a malformed one: refused, and the server receives no application data at all.
The checkout is not changed. Needs clang, openssl and Python 3.8 or later.
"""
import os
import shutil
import socket
import ssl
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[2]))
import apply  # noqa: E402
import launcher_coop  # noqa: E402


def server(cert, key):
    """A TLS server that counts the application bytes each link sends. Returns (port, list of counts)."""
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(cert, key)
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(8)
    received = []

    def serve():
        while True:
            try:
                raw, _address = listener.accept()
            except OSError:
                return
            count = 0
            try:
                raw.settimeout(10)
                with context.wrap_socket(raw, server_side=True) as link:
                    while True:
                        data = link.recv(4096)
                        if not data:
                            break
                        count += len(data)
            except (OSError, ssl.SSLError):
                pass
            received.append(count)

    threading.Thread(target=serve, daemon=True).start()
    return listener.getsockname()[1], received


def main():
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    root = Path(sys.argv[1]).resolve()
    original = (root / apply.LOGIN).read_bytes()
    if apply.blob(original) != apply.BLOBS[apply.LOGIN]:
        raise SystemExit("Expected a clean checkout at the pinned revision.")
    work = Path(tempfile.mkdtemp(prefix="xifo-login-pin-"))
    try:
        (work / "lsb_login.c").write_text(apply.login(original.decode("utf-8")), encoding="utf-8")
        env = dict(os.environ, XI_TP_DIR=str(work / "tp"))
        subprocess.run([sys.executable, "tools/thirdparty.py", "mbedtls"], cwd=root, env=env, check=True,
                       capture_output=True)
        tls = root / "third_party" / "mbedtls"
        includes = [work, root / "host" / "signin", root / "host", root / "runtime", root / "runtime" / "portable",
                    tls / "include", tls / "tf-psa-crypto" / "include",
                    tls / "tf-psa-crypto" / "drivers" / "builtin" / "include", root / "third_party" / "sdl3" / "include"]
        exe = work / "harness"
        cc = os.environ.get("CC") or "clang"
        command = [cc, "-std=c11", "-D_DEFAULT_SOURCE", "-w", *[f"-I{d}" for d in includes],
                   str(HERE / "login_pin_harness.c"), str(work / "tp" / "mbedtls.a"), "-lpthread", "-o", str(exe)]
        subprocess.run(command, check=True)
        # the whole patched file also has to compile with warnings on, as the Android build compiles it
        subprocess.run([cc, "-std=c11", "-D_DEFAULT_SOURCE", "-Wall", "-Werror=implicit-function-declaration",
                        "-fsyntax-only", *[f"-I{d}" for d in includes], str(work / "lsb_login.c")], check=True)

        def world(name, kind):
            """A stand-in server with its own certificate. Returns (port, bytes received per link, its pin as hex)."""
            cert, key = work / f"{name}.pem", work / f"{name}.key"
            subprocess.run(["openssl", "req", "-x509", "-nodes", "-newkey", *kind, "-keyout", str(key), "-out",
                            str(cert), "-days", "2", "-subj", "/CN=xi_connect"], check=True, capture_output=True)
            pin = launcher_coop.certificate_fingerprint(cert.read_text(encoding="ascii"))
            port, received = server(str(cert), str(key))
            return port, received, apply.base64.b64decode(pin[7:] + "=").hex()

        rsa = world("rsa", ["rsa:2048"])
        ec = world("ec", ["ec", "-pkeyopt", "ec_paramgen_curve:prime256v1"])
        right = rsa[2]

        def link(pin_value, where=rsa):
            port, received, _pin = where
            env = {k: v for k, v in os.environ.items() if k != "XIFO_LOGIN_PIN"}
            if pin_value is not None:
                env["XIFO_LOGIN_PIN"] = pin_value
            before = len(received)
            done = subprocess.run([str(exe), str(port)], env=env, capture_output=True, text=True, timeout=60)
            for _ in range(200):                       # the server notes a link when it closes
                if len(received) > before:
                    break
                threading.Event().wait(0.05)
            return done.stdout.strip(), received[before] if len(received) > before else None

        cases = [("no pin: any world", None, True, rsa), ("unset by an empty value", "", True, rsa),
                 ("the server's own key (RSA)", right, True, rsa), ("the server's own key (EC)", ec[2], True, ec),
                 ("another server's key", ec[2], False, rsa), ("another server's key (EC server)", right, False, ec),
                 ("a key nobody has", "00" * 32, False, rsa),
                 ("capital letters are not a pin", right.upper(), False, rsa), ("too short", right[:62], False, rsa),
                 ("not hex", "zz" + right[2:], False, rsa)]
        failed = []
        for name, value, opens, where in cases:
            said, count = link(value, where)
            ok = (said == "open" and count == 6) if opens else (
                said == "refused: this is not The Hub's server key: look for a newer app" and count == 0)
            print(("ok   " if ok else "FAIL ") + f"{name}: {said!r}, server received {count} bytes")
            if not ok:
                failed.append(name)
        if failed:
            raise SystemExit("FAILED: " + ", ".join(failed))
        print(f"login pin: {len(cases)} cases pass with the checkout's own TLS library")
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    main()
