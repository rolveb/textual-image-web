# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.3.0] - 2026-12-25

### Added
- `textual-image-web`: several apps on one page (`AppsServer`), any terminal program (`TerminalService`), the running byobu (`--byobu`, alone on the page),
  from the list that sixel-term uses too
- `FastImageWidget`, `FigureWidget`, IPython support, `SixelCapture` (0.2.0, not published before)

- one byobu for several people at once; `--view-login` for people who may only look
- `--network`, `--auto`, `--tls-cert`, and `--public-url` / `--gate-secret` / `--frame-from` for a place inside another service (`wss:`)

### Fixed
- images in foot, kitty, Ghostty and inside tmux/byobu; no coloured strip below images in tmux
- the image in the browser goes away and comes back with its tab
- textual-image is loaded before the app starts (it could hang); no temporary files

### Security
- login for every page and WebSocket; Host and Origin checks; no framing; no directory listing; limit for open windows
- the server refuses to listen on the network unless told so; the image upload page listens on this computer only, without CORS
- a file dropped on the page is no longer typed into programs other than the Python shell
- the service worker, which stored pages in the browser, is gone

### Added
- Initial project structure
- MIT License with LGPL-3.0 dependency notice
- Comprehensive credits and attribution
- GitHub Actions CI/CD workflows
- Development tooling (ruff, black, mypy, pytest)

## [0.1.0] - 2024-10-10

### Added
- Web-based image rendering for Textual applications
- Base64 data URI encoding for images
- Custom CSS/JS injection support
- Terminal detection and automatic fallback
- Support for Python 3.8 through 3.13
- Comprehensive documentation
- Example scripts

### Dependencies
- textual >= 0.40.0
- textual-image >= 0.7.0 (LGPL-3.0)
- pillow >= 9.0.0
- rich >= 13.0.0

[Unreleased]: https://github.com/rolveb/textual-image-web/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/rolveb/textual-image-web/releases/tag/v0.1.0