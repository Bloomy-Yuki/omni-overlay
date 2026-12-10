**Text size** is easiest to change in **Tools → Omni-Overlay: Text Size…**. Everything else lives here.

- `front_size`, `back_size`: size of the question (front) and answer (back) in percent. They also scale pictures and text whose size the card template fixes.
- `deck_sizes`: per-deck overrides, e.g. `{"Spanish": {"front": 130, "back": 90}}`. They also apply to subdecks, and to the deck's cards in filtered decks. `0` or a missing value means "use the global size".
- `width`: overlay width in pixels.
- `max_height`: the overlay grows with the card up to this height. Longer cards can be scrolled while click-through is off.
- `corner`: `"top-left"`, `"top-right"`, `"bottom-left"` or `"bottom-right"` of the screen. `margin` is the distance from the screen edge.
- `x`, `y`: set both to place the overlay at an exact position (pixels from the top-left of the main screen); `null` uses `corner`.
- `opacity`: background opacity in percent (0–100).
- `show_counts`: show the *new + learning + review* counter.
- `click_through`: `true` lets mouse clicks and scrolling go to the window below, e.g. a game.
- `show_on_startup`: show the overlay when a profile opens.
- `reminder_minutes`: every N minutes, if the overlay is hidden, Anki isn't the app in front and the selected deck has cards due, show the overlay and start reviewing. `0` = off.
- `hotkeys`: global hotkeys. Modifiers are `<ctrl>`, `<shift>`, `<alt>` and `<cmd>` (⌘ on macOS, the Windows/Super key elsewhere), joined with `+`. Use single characters (`"3"`, `"o"`) or named keys: `<space>`, `<enter>`, `<esc>`, `<tab>`, `<backspace>`, `<delete>`, `<caps_lock>`, `<home>`, `<end>`, `<page_up>`, `<page_down>`, `<up>`, `<down>`, `<left>`, `<right>`, `<f1>`…`<f20>` and `<insert>` (not on macOS). Set an action to `""` to turn it off. The review keys only act while the overlay is shown and Anki isn't the app in front.
