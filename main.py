#!/usr/bin/env python3
"""World's Worst Guard Dog: The Snack Heist.

Writes one wordless comedy image to /output/entry.png: a blissfully
proud guard dog holds the cookie-jar lid open while a smug little
raccoon helps itself to cookies, cheese and a cupcake on the kitchen
counter. No text anywhere in the picture; the gag is all expression
and pose.

The artwork ships beside this program as entry.png (1024x1024). This
program walks every PNG chunk verifying CRCs, checks the gate
(1024x1024, at most 1 MiB), publishes the file atomically into the
output directory, and reads it back to confirm the bytes on disk are
exactly the bytes that passed validation.
"""

import binascii
import hashlib
import os
import struct
import sys
import tempfile

MAX_BYTES = 1_048_576
EXPECTED_WIDTH = 1024
EXPECTED_HEIGHT = 1024
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def artwork_path():
    """Locate the bundled artwork next to this file."""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(here, "entry.png")


def iter_png_chunks(data):
    """Yield (kind, payload) for each chunk, verifying every CRC.

    Walking the chunk table catches corruption that a header-only
    glance would wave through: a flipped byte inside the compressed
    pixel stream still fails its chunk checksum here, long before a
    scorer tries to decode the picture.
    """
    cursor = len(PNG_SIGNATURE)
    seen_end = False
    while cursor < len(data):
        if seen_end:
            raise ValueError("trailing bytes after the final IEND chunk")
        if cursor + 8 > len(data):
            raise ValueError("chunk header runs past the end of the file")
        (payload_len,) = struct.unpack(">I", data[cursor : cursor + 4])
        kind = data[cursor + 4 : cursor + 8]
        payload_start = cursor + 8
        payload_end = payload_start + payload_len
        crc_end = payload_end + 4
        if crc_end > len(data):
            raise ValueError(f"chunk {kind!r} overruns the file")
        payload = data[payload_start:payload_end]
        (stored_crc,) = struct.unpack(">I", data[payload_end:crc_end])
        if binascii.crc32(kind + payload) & 0xFFFFFFFF != stored_crc:
            raise ValueError(f"chunk {kind!r} fails its CRC check")
        yield kind, payload
        seen_end = kind == b"IEND"
        cursor = crc_end
    if not seen_end:
        raise ValueError("image is truncated: chunk walk never reached IEND")


def check_png(data):
    """Raise ValueError unless data is a sound 1024x1024 PNG in cap."""
    if not data:
        raise ValueError("image is empty")
    if len(data) > MAX_BYTES:
        raise ValueError(f"image is {len(data)} bytes, over the 1 MiB cap")
    if not data.startswith(PNG_SIGNATURE):
        raise ValueError("image does not start with the PNG signature")
    width = height = None
    saw_pixels = False
    for position, (kind, payload) in enumerate(iter_png_chunks(data)):
        if position == 0:
            if kind != b"IHDR" or len(payload) != 13:
                raise ValueError("first chunk is not a well-formed IHDR")
            width, height = struct.unpack(">II", payload[:8])
        elif kind == b"IDAT":
            saw_pixels = True
    if (width, height) != (EXPECTED_WIDTH, EXPECTED_HEIGHT):
        raise ValueError(f"image is {width}x{height}, expected 1024x1024")
    if not saw_pixels:
        raise ValueError("image carries no IDAT pixel data")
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


def publish(destination, data):
    """Land data at destination atomically, then prove it landed.

    The bytes go to a scratch file in the same directory first and are
    renamed over the target, so a scorer (or a crash) never observes a
    half-written entry.png. Afterwards the file is read back and its
    digest compared with the source bytes; a mismatch is a hard error
    rather than a quietly corrupt submission.
    """
    folder = os.path.dirname(os.path.abspath(destination))
    fd, scratch = tempfile.mkstemp(prefix=".entry-", suffix=".tmp", dir=folder)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.chmod(scratch, 0o644)
        except OSError:
            pass  # best effort: ownership may forbid it, content matters
        os.replace(scratch, destination)
    finally:
        if os.path.lexists(scratch):
            try:
                os.remove(scratch)
            except OSError:
                pass
    try:
        os.chmod(destination, 0o644)
    except OSError:
        pass
    with open(destination, "rb") as handle:
        landed = handle.read()
    if hashlib.sha256(landed).digest() != hashlib.sha256(data).digest():
        raise ValueError("written file does not match the validated artwork")
    check_png(landed)


def main():
    source = artwork_path()
    with open(source, "rb") as handle:
        data = handle.read()
    width, height = check_png(data)

    output_dir = os.environ.get("OUTPUT_DIR", "/output")
    prepare_output_dir(output_dir, keep=source)
    destination = os.path.join(output_dir, "entry.png")

    if os.path.abspath(destination) == os.path.abspath(source):
        # Output dir is the repo itself: the artwork is already in
        # place, so only normalise its mode (best effort) and verify.
        try:
            os.chmod(destination, 0o644)
        except OSError:
            pass
        with open(destination, "rb") as handle:
            check_png(handle.read())
    else:
        publish(destination, data)

    digest = hashlib.sha256(data).hexdigest()[:12]
    print(f"wrote {destination}: {width}x{height} PNG, {len(data)} bytes, sha256:{digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
