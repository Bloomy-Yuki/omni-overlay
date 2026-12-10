# Vendored packages

Omni-Overlay's global hotkeys on Windows and Linux (X11) use `pynput`. These pure-Python
wheels are shipped with the add-on so it never runs `pip` inside Anki. They
are unpacked unchanged from PyPI and only used on Windows and Linux; macOS uses
its own NSEvent monitor.

| Package | Version | License | Wheel SHA-256 |
|---|---|---|---|
| pynput | 1.8.2 | LGPLv3 | `8cc38cf13a6ab2749cb375678be8a0fd705d7ce49c8001ff5db4007a723bbef1` |
| python-xlib (Linux X11 backend) | 0.33 | LGPLv2.1+ | `c3534038d42e0df2f1392a1b30a15a4ff5fdc2b86cfa94f072bf11b10a164398` |
| six | 1.17.0 | MIT | `4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274` |

The license texts are in each `*.dist-info` folder. To update, run
`pip download --no-deps --only-binary=:all: pynput==X python-xlib==Y six==Z`
and unzip the wheels here.
