# Changelog

All notable user-visible changes are recorded here. This project follows
semantic versioning while pre-1.0 versions may still refine public contracts.

## [0.2.4] - 2026-11-21

- Call the HTTP gateway with `GatewayClient`, verify source-bound annotation records and render stored detections on CPU.

- Added the strict, default-off `metadata.name_replacement` Boolean and optional language-profile name provider.
- Added study-scoped HMAC derivation and a resource-driven name renderer without per-person mapping state.

## [0.2.1] - 2026-09-05

- Refreshed citation metadata for the coordinated MedDeID suite 0.2.0 release.

## [0.2.0] - 2026-08-27

- Updated onboarding guidance to use stable ruleset identities and package,
  resource, model, and Git provenance instead of manual ruleset versions.
- Added dependency-free onboarding contracts for unversioned locale references,
  private generation targets, attempt accounting, content-bound review, and
  signed production batches.
- Added the dependency-free `meddeid.age-granularity.v1` policy contract,
  packaged default, calendar generalizer, typed date-replacement profile hook,
  validation, and deterministic policy identity.

## [0.1.1] - 2026-08-17

- Published the first externally supported MedDeID core release.
- Added public installation, compatibility, licensing, and verification
  metadata.
- Established independent CI and immutable release artifacts.

For earlier migration history, consult the repository's Git history.
