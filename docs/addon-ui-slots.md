# Native UI slots for add-ons

The core registers stable UI slots when it builds the native settings pages.
An add-on can place a setting in one of these existing cards without defining
a new tab or creating a separate add-on settings card.

Put the slot name in a setting's `placement` field:

```json
{
  "key": "enable_effect",
  "label": "Enable my effect",
  "type": "boolean",
  "default": false,
  "placement": "music.lyrics"
}
```

The standard `boolean`, `text`, and `color` fields render using the core's
native controls. Add-ons continue receiving changes via `on_settings_changed`.
The core manages insertion, cleanup, and restoring settings on reload.

## Supported named slots

| Slot | Native card |
| --- | --- |
| `display.placement` | Display: Placement and size |
| `display.highlights` | Display: Highlights |
| `style.colors` | Style: Text colours (native colour choice) |
| `style.animation` | Style: Animation |
| `style.font` | Style: Font |
| `music.sources` | Music: Listened-to apps |
| `music.web` | Music: Music websites |
| `music.lyrics` | Music: Lyrics |
| `games.current` | Games: Detected game |
| `games.setup` | Games: Add a game |
| `games.tips` | Games: Fullscreen advice |
| `general.startup` | General: Startup, when supported |
| `general.language` | General: Language |
| `general.installation` | General: Installation, when available |
| `general.updates` | General: Updates |
| `general.about` | General: About |

All slots except `style.colors` accept the usual setting types and insert
a standard settings row. `style.colors` accepts a `color` definition with
an `active_setting` referencing a boolean setting in the same manifest.
The result is a native selectable colour card beside Album Colours and White.

```json
{
  "settings": [
    {
      "key": "custom_color",
      "type": "color",
      "label": "Custom colour",
      "default": "#b77bff",
      "placement": "style.colors",
      "active_setting": "use_custom_color"
    },
    {
      "key": "use_custom_color",
      "type": "boolean",
      "default": false,
      "hidden": true
    }
  ]
}
```

The paired boolean is used for exclusive colour selection; the add-on still
implements its rendering through `on_text_style`.

## Compatibility and lifecycle

* Existing `style.colors`, `style.animation`, and `style.font` placements
  retain the same meaning.
* If `placement` is absent, settings continue to appear in the add-on's
  own card on the requested `page`.
* Declared placements must match a supported slot. Unsupported placements
  are rejected during manifest validation.
* Some slots are platform-dependent (for example Startup and Installation).
  If such a section is unavailable, the setting remains saved but is not
  shown on that platform.
* When an add-on is disabled, reloading the settings removes its injected
  controls. The core owns the native widgets; add-on scripts do not receive
  a direct pointer to Qt's interface.
* New native sections can register additional slots in the registry without
  changing add-on-specific UI logic. The public slot names are versioned API
  identifiers: avoid renaming them.
