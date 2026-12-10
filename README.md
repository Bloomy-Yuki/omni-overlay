# Omni-Overlay

An Anki add-on that shows your review cards in a small floating window over any app — a game, a video, your editor — so you can study while doing something else. Flip and grade cards with global hotkeys without switching to Anki. Reviews go through Anki's normal scheduler and sync as usual.

- **Cards look like they do in Anki.** Note-type styling and fonts, pictures, Anki's LaTeX/MathJax, and Markdown add-ons such as Better Markdown and KaTeX/Markdown note types.
- **Separate front and back text size**, globally and per deck (subdecks included). Sizes also scale pictures and text whose size the template fixes.
- **Stays out of the way.** It never takes keyboard focus from the app in front, grows with the card up to a maximum height, sits in a screen corner of your choice or wherever you drag it, and can let mouse clicks pass through.
- **Remaining-card counter**, an optional **review reminder**, and **Tools → Omni-Overlay: Show/Hide** for use inside Anki.
- **macOS, Windows and Linux.** On macOS it also floats over full-screen apps.

## Install

- **AnkiWeb:** Tools → Add-ons → Get Add-ons… and enter the code **`1773448494`**, then restart Anki. Add-on page: https://ankiweb.net/shared/info/1773448494
- **From a file:** download `omni-overlay.ankiaddon` from the [latest release](https://github.com/Bloomy-Yuki/omni-overlay/releases/latest), then double-click it or use Tools → Add-ons → Install from File…. Restart Anki.

**macOS:** allow Anki under **System Settings → Privacy & Security → Accessibility** (Anki asks on first start), then restart Anki. Without it, the hotkeys only work while Anki is in front.

Requires Anki 25.09 or newer (developed and tested on 25.09.5).

## Use

| Default hotkey | Action |
|---|---|
| Ctrl+Shift+O | Show the overlay and start reviewing the selected deck / hide it |
| Caps Lock | Show the answer |
| 1 / 2 / 3 / 4 | Again / Hard / Good / Easy |
| 5 | Replay audio |
| Delete | Undo |

- The review keys only act while the overlay is shown and another app is in front; inside Anki, its own shortcuts apply. The app in front still receives the keys too, so change keys that clash with your game.
- Ctrl is the Control key on every system; ⌘ / the Windows key is `<cmd>`.
- **Move the overlay** by dragging the card. It stays where you drop it, also after restarting Anki. Dropped in the lower half of a screen, it grows upwards for longer cards. **Tools → Omni-Overlay: Reset Position** puts it back in its corner. While click-through is on, the overlay ignores the mouse, so it can't be dragged.

## Settings

- **Tools → Omni-Overlay: Text Size…**: front and back size, plus per-deck overrides. *Default* means "use the global size". A deck's sizes also apply to its subdecks.
- **Tools → Add-ons → Omni-Overlay → Config**: hotkeys, width, maximum height, corner or exact position, opacity, click-through, counter, show at startup and the review reminder. Every option is explained next to the editor (`omni_overlay/config.md`).

## Platform notes

| | macOS | Windows | Linux X11 | Linux Wayland |
|---|---|---|---|---|
| Stays on top, never takes focus | ✅ incl. full-screen Spaces | ✅ | ✅ | ⚠️ KDE yes, GNOME ignores "on top" |
| Global hotkeys | ✅ (Accessibility permission) | ✅ | ✅ | ⚠️ only while an X11/XWayland app is in front |

- No system can draw over **exclusive full-screen** games. Use borderless windowed mode.
- On Wayland, Anki shows a notice at startup. Use Tools → Omni-Overlay: Show/Hide, or start Anki with `QT_QPA_PLATFORM=xcb`.
- macOS laptops may need the fn key for F-key hotkeys.
- On Wayland, apps can't place their own windows: the overlay can be dragged, but it isn't remembered where, and the corner setting may be ignored.

## How it works

- Cards are rendered with `card.question()` / `card.answer()`, Anki's `card_will_show` filter and the note type's CSS. The page loads through Anki's local media server, so media, fonts, MathJax and template scripts load as they do in the reviewer.
- Front and back are told apart at Anki's top-level `<hr id=answer>`. Each part is scaled with CSS `zoom`; Better Markdown's FRONT/BACK boxes are scaled directly.
- **macOS:** global hotkeys use an `NSEvent` monitor on the main thread. The window is a non-activating floating panel that joins all Spaces, including full-screen ones.
- **Windows/Linux:** global hotkeys use [`pynput`](https://github.com/moses-palmer/pynput). It ships in `omni_overlay/vendor/` with `python-xlib` and `six`, so the add-on never runs pip inside Anki.

## Development

```sh
# tests, with Anki's own Python (provides aqt, PyQt6, PyObjC)
~/Library/Application\ Support/AnkiProgramFiles/.venv/bin/python -m unittest discover -s tests -v
# packages in dist/: .ankiaddon (with manifest) and an AnkiWeb zip (without)
sh build.sh
```

- On headless Linux, run the tests under `xvfb-run`.
- CI runs them on Windows, Ubuntu and macOS with `aqt[qt]==25.9.5`, without `pynput` installed, so the bundled copy is tested.
- `tests/test_logic.py` covers settings, size resolution, the front/back split, page building and hotkey parsing.
- `tests/test_ui.py` drives the real window (auto-height, corner placement, dragging, pictures, sizes, click-through), the review hotkeys and reminder, and the settings dialog.

## License

MIT, see [LICENSE](LICENSE). Bundled third-party packages keep their own licenses: pynput LGPL-3.0, python-xlib LGPL-2.1+, six MIT. See [`omni_overlay/vendor/README.md`](omni_overlay/vendor/README.md).
