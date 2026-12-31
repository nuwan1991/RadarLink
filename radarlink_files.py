#!/usr/bin/env python3
# RadarLink - Radar Capture & Remote Monitoring
# (c) 2026 LCDR (L) WKMND Bandara. All rights reserved.
"""HERE: the folder for settings, recordings, logs, certificates and everything else RadarLink writes.

* Installed, portable and source copies: the program folder, as always (it holds nothing else).
* Single-file program: "RadarLink data" beside the exe, so that an exe on the desktop does not fill it with files.
  Files that versions before 2.2.2 left beside the exe are neither used nor changed."""
import os

import radarlink_release as rrelease

NAME = "RadarLink data"


def data_folder(exe_dir):
    """The folder for a single-file program that lies in exe_dir."""
    folder = os.path.join(exe_dir, NAME)
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as e:                                 # read-only place, or a file with that name
        print(f"[!] {folder} cannot be made: {e}")
        return exe_dir
    return folder


HERE = data_folder(rrelease.program_dir()) if rrelease.single_file() else rrelease.program_dir()
