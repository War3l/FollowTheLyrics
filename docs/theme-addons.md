# Theme add-on presentation API

FollowTheLyrics provides reusable theme hooks. Theme names, labels, colours,
icons and stylesheets belong to the **add-on package**, not to the app's code.

## Manifest fields

A normal `ftl` add-on can optionally provide:

```json
{
  "id": "sample-theme",
  "name": "Sample Theme",
  "version": "1.0.0",
  "api_version": 1,
  "entry": "addon.py",
  "theme_layout": "sidebar",
  "theme_accent": "#718cff",
  "theme_qss": "theme.qss",
  "theme_icon": "icon.png",
  "theme_ui": {
    "brand": "FollowTheLyrics",
    "subtitle": "A CUSTOM THEME",
    "header": "FollowTheLyrics — Custom Theme",
    "footer": "Custom Theme",
    "home_label": "Now Playing",
    "settings_label": "Settings",
    "now_playing_label": "NOW PLAYING",
    "lyrics_label": "LIVE LYRICS",
    "background": "#0b1020",
    "aura": ["#1d3e80", "#23305f", "#172b56"]
  }
}
```

All `theme_ui` keys are optional and validated. Labels are limited to 160
characters. Background and each aura entry must be a six-digit hexadecimal
colour; aura must contain exactly three entries.

`theme_layout` supports `default` or `sidebar`. Sidebar mode is a
**generic layout preset** provided by the application, not a way to inject
arbitrary Python widgets. The current-track, lyrics and navigation controls are
the existing real FollowTheLyrics widgets. `theme_qss` styles their named
containers and standard roles.

Package `manifest.json`, `addon.py`, `theme.qss` and any icon at the ZIP
root. `theme_qss` must be a safe basename and the stylesheet must be at most
64 KiB.

Disabling or uninstalling the add-on returns to the normal presentation. A
theme should not need changes to the core application after these hooks are
available. Avoid introducing add-on-specific constants into
`ui/panel.py`.
