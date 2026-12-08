"""Print "<rotation> <flip>" for a JPEG's EXIF Orientation tag: clockwise rotation (0/90/180/270),
then "horizontal" if the image must also be mirrored after rotating, else "none".
Used by prepare-photos.sh so rotation is baked into pixels before metadata is stripped.
Usage: python3 -I scripts/exif-orientation.py photo.jpg
"""
import struct
import sys

ROTATION = {1: 0, 2: 0, 3: 180, 4: 180, 5: 90, 6: 90, 7: 270, 8: 270}
FLIP = {2, 4, 5, 7}  # mirrored orientations: rotate first, then flip horizontally


def orientation(path):
    with open(path, "rb") as f:
        data = f.read(256 * 1024)
    if data[:2] != b"\xff\xd8":
        return 1
    pos = 2
    while pos + 4 <= len(data):
        if data[pos] != 0xFF:
            return 1
        marker = data[pos + 1]
        length = struct.unpack(">H", data[pos + 2:pos + 4])[0]
        if marker == 0xE1 and data[pos + 4:pos + 10] == b"Exif\0\0":
            tiff = pos + 10
            endian = "<" if data[tiff:tiff + 2] == b"II" else ">"
            ifd = tiff + struct.unpack(endian + "I", data[tiff + 4:tiff + 8])[0]
            count = struct.unpack(endian + "H", data[ifd:ifd + 2])[0]
            for i in range(count):
                entry = ifd + 2 + i * 12
                tag = struct.unpack(endian + "H", data[entry:entry + 2])[0]
                if tag == 0x0112:
                    return struct.unpack(endian + "H", data[entry + 8:entry + 10])[0]
            return 1
        if marker == 0xDA:
            return 1
        pos += 2 + length
    return 1


if __name__ == "__main__":
    o = orientation(sys.argv[1])
    print(ROTATION.get(o, 0), "horizontal" if o in FLIP else "none")
