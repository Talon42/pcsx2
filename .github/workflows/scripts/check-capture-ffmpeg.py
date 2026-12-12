"""Confirm the bundled libraries can load and export every PCSX2 capture symbol."""

import ctypes
import pathlib
import re
import sys

runtime = pathlib.Path(sys.argv[1]).resolve()
capture = pathlib.Path("pcsx2/GS/GSCapture.cpp").read_text(encoding="utf-8")
components = {"avutil": 56, "swresample": 3, "avcodec": 58, "avformat": 58, "swscale": 5}
if sys.platform == "win32":
    import os

    dll_search = os.add_dll_directory(str(runtime))
handles = []
for name, version in components.items():
    filename = f"{name}-{version}.dll" if sys.platform == "win32" else f"lib{name}.so.{version}"
    library = ctypes.CDLL(str(runtime / filename))
    handles.append(library)
    fn = getattr(library, name + "_version")
    fn.restype = ctypes.c_uint
    assert fn() >> 16 == version, filename
    match = re.search(rf"^#define VISIT_{name.upper()}_IMPORTS\(X\) \\\n((?:[ \t]+X\(\w+\)[ \t]*\\?\n)+)", capture, re.M)
    assert match, name
    names = re.findall(r"\bX\((\w+)\)", match[1])
    assert names, name
    for symbol in names:
        getattr(library, symbol)
    print(f"{filename}: {len(names)} capture exports available")
