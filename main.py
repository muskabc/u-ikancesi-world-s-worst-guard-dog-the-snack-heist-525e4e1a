#!/usr/bin/env python3
"""World's Worst Guard Dog: The Snack Heist.

Writes one wordless comedy image to /output/entry.png: a blissfully
proud guard dog holds the cookie-jar lid open while a smug little
raccoon helps itself to cookies, cheese and a cupcake on the kitchen
counter. No text anywhere in the picture; the gag is all expression
and pose.

The artwork ships beside this program as entry.png (1024x1024). This
program validates it against the gate (whole PNG, 1024x1024, at most
1 MiB) and copies it into the output directory.
"""

import os
import struct
import sys

MAX_BYTES = 1_048_576
EXPECTED_WIDTH = 1024
EXPECTED_HEIGHT = 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def artwork_path():
    """Locate the bundled artwork next to this file."""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, "entry.png")


def check_png(data):
    """Raise ValueError unless data is a 1024x1024 PNG within the cap."""
    if len(data) > MAX_BYTES:
        raise ValueError(f"image is {len(data)} bytes, over the 1 MiB cap")
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("image does not start with the PNG signature")
    # The first chunk must be IHDR: length(4) type(4) width(4) height(4).
    if len(data) < 24 or data[12:16] != b"IHDR":
        raise ValueError("image is missing its IHDR chunk")
    width, height = struct.unpack(">II", data[16:24])
    if (width, height) != (EXPECTED_WIDTH, EXPECTED_HEIGHT):
        raise ValueError(f"image is {width}x{height}, expected 1024x1024")
    if b"IEND" not in data[-32:]:
        raise ValueError("image is truncated: no IEND chunk at the end")
    return width, height


def prepare_output_dir(path, keep):
    """Create the output directory and clear its contents.

    Only the contents are removed, never the directory itself (the
    scorer may pre-create it under a different owner). Permissions are
    adjusted best-effort: a failed chmod is ignored.
    """
    os.makedirs(path, exist_ok=True)
    try:
        os.chmod(path, 0o755)
    except OSError:
        pass
    keep_abs = os.path.abspath(keep)
    for name in os.listdir(path):
        target = os.path.join(path, name)
        if os.path.abspath(target) == keep_abs:
            continue
        try:
            if os.path.isdir(target) and not os.path.islink(target):
                for inner in os.listdir(target):
                    try:
                        os.remove(os.path.join(target, inner))
                    except OSError:
                        pass
                try:
                    os.rmdir(target)
                except OSError:
                    pass
            else:
                os.remove(target)
        except OSError:
            pass


def main():
    source = artwork_path()
    with open(source, "rb") as handle:
        data = handle.read()
    width, height = check_png(data)

    output_dir = os.environ.get("OUTPUT_DIR", "/output")
    prepare_output_dir(output_dir, keep=source)
    destination = os.path.join(output_dir, "entry.png")

    if os.path.abspath(destination) != os.path.abspath(source):
        with open(destination, "wb") as handle:
            handle.write(data)
    try:
        os.chmod(destination, 0o644)
    except OSError:
        pass

    print(f"wrote {destination}: {width}x{height} PNG, {len(data)} bytes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
