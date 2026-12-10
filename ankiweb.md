**Review your Anki cards in a small floating window over any app** (a game, a video, your editor) and answer them with global hotkeys, without switching to Anki. Reviews go through Anki's normal scheduler and sync as usual.

## Features

- **Cards look like they do in Anki:** note-type styling and fonts, pictures, LaTeX/MathJax, and Markdown note types such as Better Markdown.
- **Separate front and back text size**, globally and per deck (subdecks included): **Tools → Omni-Overlay: Text Size…**
- **Never takes keyboard focus** from the app in front.
- **Grows with the card** up to a maximum height.
- **Put it anywhere:** it sits in a screen corner, or drag the card to move it and it stays there. **Tools → Omni-Overlay: Reset Position** puts it back.
- Optional **click-through**, so mouse clicks go to the game underneath.
- Remaining-card counter and an optional review reminder.
- **macOS** (also over full-screen apps), **Windows** and **Linux** (X11; limited on Wayland).

## Default hotkeys

- **Ctrl+Shift+O:** show the overlay and start reviewing the selected deck / hide it
- **Caps Lock:** show the answer
- **1 / 2 / 3 / 4:** Again / Hard / Good / Easy
- **5:** replay audio
- **Delete:** undo

The review keys only act while the overlay is shown and another app is in front. Change hotkeys, width, position, opacity and more under **Tools → Add-ons → Omni-Overlay → Config**; every option is explained there.

## Setup notes

- **macOS:** allow Anki under **System Settings → Privacy & Security → Accessibility**, then restart Anki. Without it, the hotkeys only work while Anki is in front.
- Games in **exclusive full-screen** mode can't be drawn over on any system; use borderless windowed mode.
- Requires Anki 25.09 or newer.

## Source and support

Source code, documentation and bug reports: [github.com/Bloomy-Yuki/omni-overlay](https://github.com/Bloomy-Yuki/omni-overlay) (MIT License)
