# Changelog

## v1.0.0-rc.2 — 2026-12-12

Integration release candidate with DGX Spark simulation testing and initial real-robot integration validation.

### Added
- Navigation adapter, task monitoring, explicit stop and simulation-only priority target switching.
- Guide state machine with visitor detection, greeting, arrival confirmation and speech completion events.
- Navigation failure guards and mock fault injection.
- Authenticated HTTP API, Python client, integration example and module integration guide.
- Unified startup, service checks and simulation shutdown scripts.

### Updated
- Configurable AgentOS HTTP port with 8073 as the default.
- Unified deployment endpoint configuration and authenticated health checks.
- Voice-mode suppression of selected unconfirmed-arrival announcements.
- Updated documentation for real-robot integration.

### Verified
- Initial real-robot voice, navigation and exhibit narration workflow.
- SSH-based communication between external robot modules and DGX Spark.
- Mock navigation, interruption, fault recovery, session isolation, basic vision and short-duration text concurrency.
- Client workflow and session reset, campus endpoint connectivity and API authentication.

### Known limitations
- Initial real robot motion and live voice integration have been verified; camera integration and long-duration operation remain pending.
- Navigation state confirmation and narration may be delayed during consecutive real-robot guide tasks.
- Real motion is disabled by default; mock results do not establish physical safety.
- HTTP is not encrypted; deployment access controls are site-specific.
- Session state is in memory; existing model container is required for startup.

## v1.0.0-rc.1 — 2026-12-06

- Initial integration release candidate.
- DGX Spark simulation validation.
- Navigation adapter, guide lifecycle and task orchestration.
- Authenticated API and unified Python client.

## v0.3.0 — Earlier prototype (not a tagged release)

- Qwen3-Omni local inference, JSON tool execution, initial session APIs and image understanding.
