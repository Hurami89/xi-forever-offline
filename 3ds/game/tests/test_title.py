"""Compile and run the Hub title's own flow against the pinned upstream QR code and JSON sources."""
from pathlib import Path
import subprocess
import sys
import tempfile

from test_client import compiler_env


def main(upstream):
    source = Path(__file__).resolve().parents[1]
    root = upstream.resolve()
    env = compiler_env()
    with tempfile.TemporaryDirectory(prefix="xifo-title-") as folder:
        temp = Path(folder).resolve()
        (temp / "card").mkdir()
        (temp / "fox_config.h").write_text(
            '#define FOX_HOST "hub.test"\n#define FOX_PIN "SHA256:' + "x" * 43 + '"\n'
            '#define FOX_VERSION "v0.5.6"\n#define FOX_CLIENT "30261204_0"\n#define FOX_OLD_HOSTS\n', encoding="ascii")
        exe = temp / "title"
        sources = [source / "tests/title.c", source / "fox_core.c", root / "platforms/3ds/net/json.c",
                   root / "third_party/qrcodegen/qrcodegen.c", *sorted((root / "third_party/quirc").glob("*.c"))]
        includes = [temp, source, root / "platforms/3ds", root, root / "third_party/quirc"]
        subprocess.run([env.get("CC") or "cc", "-std=gnu11", "-g", "-O1", "-Wall", "-Wno-format-truncation",
                        *(f"-I{i}" for i in includes), *map(str, sources), "-lm", "-o", str(exe)], check=True, env=env)
        subprocess.run([str(exe)], cwd=temp, check=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
