# Brand assets

The files under `custom_components/qidian_modbus/brand/` use the Qidian icon and logo from
the official Qidian website, [qidiansensor.com](https://www.qidiansensor.com), supplied to
the project owner in chat on 2026-12-26. They are official Qidian brand artwork, not a
locally invented mark.

| File | Size | Purpose |
|---|---:|---|
| `icon.png` | 256×256 | integration icon |
| `icon@2x.png` | 512×512 | high-density icon |
| `logo.png` | 320×128 | short logo |
| `logo@2x.png` | 640×256 | high-density logo |

Source: <https://www.qidiansensor.com>. The source files supplied in the project chat
(PNG, RGBA) were:

| Source | Original size | SHA-256 |
|---|---:|---|
| Qidian icon (`image.png`) | 128×128 | `e1301a84039d366d3485857741de195c227e35296264f23c400a8dee0cbaf79b` |
| Qidian logo (`image.png`) | 210×84 | `cce71dcbe36a9adb12f540a79e9ad0412923d21b9e42f12eef15f9664e99ceca` |

They were scaled proportionally with Pillow LANCZOS to the sizes required by the
Marketplace and brand checks; transparency and proportions were preserved. No other changes
were made. The project owner's QDY30A product photographs are kept in the
[protocol library repository](https://github.com/sergeyastakhov/qidian-modbus-library/tree/main/docs/qdy30a/images)
and are separate from these brand assets.
