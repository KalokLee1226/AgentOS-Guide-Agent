# Changelog

## v1.0.0-rc.1 — 2026-12-06

Integration release candidate; validated in the DGX Spark simulation environment.

### Added
- Navigation adapter, task monitoring, explicit stop and simulation-only priority target switching.
- Guide state machine with visitor detection, greeting, arrival confirmation and speech completion events.
- Navigation failure guards and mock fault injection.
- Authenticated HTTP API, Python client, integration example and module integration guide.
- Unified startup, service checks and simulation shutdown scripts.

### Verified
- Mock navigation, interruption, fault recovery, session isolation, basic vision and short-duration text concurrency.
- Client workflow and session reset, campus endpoint connectivity and API authentication.

### Known limitations
- Real robot motion, live ASR/TTS, camera integration and long-duration operation remain unverified.
- Real motion is disabled by default; mock results do not establish physical safety.
- HTTP is not encrypted; deployment access controls are site-specific.
- Session state is in memory; existing model container is required for startup.

## v0.3.0 — Earlier prototype (not a tagged release)

- Qwen3-Omni local inference, JSON tool execution, initial session APIs and image understanding.
