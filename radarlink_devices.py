# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""Names of the video capture devices, in the order OpenCV (DirectShow) numbers them.

So the window can say "HP HD Camera" or "USB Video" instead of "device 0", and nobody picks the laptop
camera by mistake. The devices are not opened, so this works while one of them is streaming.
"""
import sys


def list_names():
    """[name of device 0, name of device 1, ...]; [] when the names are not available."""
    if not sys.platform.startswith("win"):
        return []
    try:
        return _directshow_names()
    except (OSError, AttributeError, ValueError):
        return []


def _directshow_names():
    import ctypes
    from ctypes import POINTER, byref, c_long, c_ubyte, c_ulong, c_ushort, c_void_p, c_wchar_p

    class GUID(ctypes.Structure):
        _fields_ = [("a", c_ulong), ("b", c_ushort), ("c", c_ushort), ("d", c_ubyte * 8)]

    class VARIANT(ctypes.Structure):
        _fields_ = [("vt", c_ushort), ("r1", c_ushort), ("r2", c_ushort), ("r3", c_ushort),
                    ("value", c_void_p), ("more", c_void_p)]

    ole, oleaut = ctypes.WinDLL("ole32"), ctypes.WinDLL("oleaut32")
    ole.CoInitializeEx.argtypes = [c_void_p, c_ulong]
    ole.CoCreateInstance.argtypes = [POINTER(GUID), c_void_p, c_ulong, POINTER(GUID), POINTER(c_void_p)]
    ole.CLSIDFromString.argtypes = [c_wchar_p, POINTER(GUID)]
    oleaut.VariantClear.argtypes = [POINTER(VARIANT)]

    def guid(text):
        g = GUID()
        ole.CLSIDFromString(text, byref(g))
        return g

    def call(obj, index, *args, types=()):
        table = ctypes.cast(obj, POINTER(POINTER(c_void_p))).contents
        return ctypes.WINFUNCTYPE(c_long, c_void_p, *types)(table[index])(obj, *args)

    def release(obj):
        if obj:
            call(obj, 2)

    names = []
    started = ole.CoInitializeEx(None, 0) >= 0
    dev_enum, monikers = c_void_p(), c_void_p()
    try:
        hr = ole.CoCreateInstance(byref(guid("{62BE5D10-60EB-11D0-BD3B-00A0C911CE86}")), None, 1,
                                  byref(guid("{29840822-5B84-11D0-BD3B-00A0C911CE86}")), byref(dev_enum))
        if hr < 0 or not dev_enum:
            return []
        hr = call(dev_enum, 3, byref(guid("{860BB310-5D01-11D0-BD3B-00A0C911CE86}")), byref(monikers), 0,
                  types=(POINTER(GUID), POINTER(c_void_p), c_ulong))
        if hr != 0 or not monikers:                                   # 1 = no video devices
            return []
        bag_id = guid("{55272A00-42CB-11CE-8135-00AA004BB851}")
        while True:
            mon, bag = c_void_p(), c_void_p()
            if call(monikers, 3, 1, byref(mon), None, types=(c_ulong, POINTER(c_void_p), c_void_p)) != 0:
                break
            name = ""
            try:
                if call(mon, 9, None, None, byref(bag_id), byref(bag),
                        types=(c_void_p, c_void_p, POINTER(GUID), POINTER(c_void_p))) >= 0 and bag:
                    v = VARIANT()
                    if call(bag, 3, "FriendlyName", byref(v), None,
                            types=(c_wchar_p, POINTER(VARIANT), c_void_p)) >= 0:
                        if v.vt == 8 and v.value:                      # VT_BSTR
                            name = ctypes.wstring_at(v.value)
                        oleaut.VariantClear(byref(v))
            finally:
                release(bag)
                release(mon)
            names.append(name.strip() or f"Device {len(names)}")
    finally:
        release(monikers)
        release(dev_enum)
        if started:
            ole.CoUninitialize()
    return names


if __name__ == "__main__":
    for i, n in enumerate(list_names()):
        print(f"{i}: {n}")
