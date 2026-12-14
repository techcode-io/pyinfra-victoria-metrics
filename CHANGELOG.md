# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Changed

- Bump the default VictoriaMetrics and vmalert version to `v1.158.0`.

## [0.1.0] - 2026-12-02

First public release.

### Added

- `install()`: an idempotent pyinfra deploy function creating the system user/group, the storage
  directory (`/var/lib/victoria-metrics`), the `victoria-metrics` and `vmalert` binaries and their
  systemd units, then enabling and starting both services.
- `service_args` and `vmalert_service_args` to pass flags to `victoria-metrics` and `vmalert`,
  defaulting to `DEFAULT_SERVICE_ARGS` and `DEFAULT_VMALERT_SERVICE_ARGS`.
- `max_open_files` to set `LimitNOFILE` on the VictoriaMetrics systemd unit.
- `restart_victoria_metrics()` and `restart_vmalert()` to restart a service when the scrape or rule
  config deployed by the caller changed.
- `VictoriaMetricsVersion` and `VMAlertVersion`, pyinfra facts reading the installed versions, so
  `install()` skips the download when both already match.
- `uninstall()`: stops and disables both services, then removes the unit files, binaries, user and
  group. The storage directory is kept, so data survives an uninstall.
- Support for Python 3.12 to 3.15, managing `linux-amd64` hosts.

[Unreleased]: https://github.com/techcode-io/pyinfra-victoria-metrics/compare/0.1.0...HEAD
[0.1.0]: https://github.com/techcode-io/pyinfra-victoria-metrics/releases/tag/0.1.0
