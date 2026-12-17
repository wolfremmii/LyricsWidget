"""Pixel comparison of two images: python tools\\pixel_compare.py reference.png image.png

Prints how many pixels differ by more than the threshold (antialiasing is ignored).
Exit code 0: they match, 1: there are differences.
"""
import sys

from PySide6.QtGui import QGuiApplication, QImage


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    app = QGuiApplication(sys.argv)  # noqa: F841 (QImage needs it for some formats)
    a, b = QImage(sys.argv[1]), QImage(sys.argv[2])
    if a.size() != b.size():
        print(f"different size: {a.width()}×{a.height()} and {b.width()}×{b.height()}")
        return 1
    threshold = 8
    diff = maxd = 0
    for y in range(a.height()):
        for x in range(a.width()):
            ca, cb = a.pixelColor(x, y), b.pixelColor(x, y)
            d = max(abs(ca.red() - cb.red()), abs(ca.green() - cb.green()), abs(ca.blue() - cb.blue()),
                    abs(ca.alpha() - cb.alpha()))
            diff += d > threshold
            maxd = max(maxd, d)
    total = a.width() * a.height()
    print(f"different pixels: {diff} of {total} ({100 * diff / total:.2f}%), max difference {maxd}")
    return 0 if diff == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
