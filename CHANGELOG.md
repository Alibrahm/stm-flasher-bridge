# Changelog

All notable changes to this project are documented here. Format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versioning follows [Semantic Versioning](https://semver.org/).

## [Unreleased]

## [1.6.0] - 2026-07-23
### Added
- `VERSION` file as the single source of truth for the project's release version, bundled into the built exe and read by both Inno Setup installers at build time.
- Support for v6 Paygo boards: a `deviceVersion`-keyed flash address map (`v5` writes both the primary and bank-2 mirror addresses; `v6` writes a single copy, since its target flash has no room for a mirrored partition).
- `deviceVersion` query parameter on the `stmflasher://` protocol, defaulting to `v5` when missing or unrecognized (the fail-safe direction — a wrong `v5` guess fails loudly; a wrong `v6` guess would silently skip a real v5 board's failover copy).

### Fixed
- Chrome canonicalizes bare `stmflasher://...` URLs with no explicit path by appending a trailing `/`, which landed on whichever query parameter was last and silently corrupted it (`deviceVersion=v6` arrived as `v6/`). Stripped defensively before parsing.

[Unreleased]: https://github.com/Alibrahm/stm-flasher-bridge/compare/v1.6.0...HEAD
[1.6.0]: https://github.com/Alibrahm/stm-flasher-bridge/releases/tag/v1.6.0
