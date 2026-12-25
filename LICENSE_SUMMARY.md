# License Summary

## This package: MIT

All source code in this repository is original work, licensed under the
[MIT License](LICENSE).

## Dependencies

| Dependency | License | Relationship |
|------------|---------|-------------|
| **Textual** | MIT | Required |
| **textual-serve** | MIT | Required |
| **Rich** | MIT | Required (via Textual) |
| **Pillow** | MIT-CMU | Required |
| **textual-image** | LGPL-3.0 | Optional runtime dependency |
| **libsixel / img2sixel** | MIT | Optional system binary |

## textual-image (LGPL-3.0) usage

textual-image is an **optional** dependency. When installed, `WebImageWidget`
can instantiate textual-image's `Image` widget for terminal graphics rendering
(Kitty, Sixel, iTerm2 protocols). This is runtime library usage (linking),
which is permitted under LGPL-3.0 without affecting the license of this project.

No source code from textual-image is copied or included in this repository.
The `FastImageWidget`, sixel encoding pipeline, web overlay system, IPython
integration, and all other modules are original MIT-licensed implementations.

If textual-image is not installed, the package works fully via its own
`img2sixel`-based sixel backend and web overlay mode.

---

**Last Updated:** 2026-03-31
