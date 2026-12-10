# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [0.1.1] - 2026-12-09

### Changed
- Depends on `ktdata==0.0.5` (was 0.0.4); the integration tests use autotherm 0.1.6.

### Fixed
- The `messpf` codec rounded temperatures to 0.1 K in the MESS input, so 298.15 K ran (and was returned) as 298.1 K. They are now written with every digit.

## [0.1.0] - 2026-12-09

### Added

- `compute`: runs a partition-function input with its program's codec and returns the
  decoded output. A subprocess runs in `scratch`, which is kept; without one, it runs in a
  temporary directory, removed afterwards unless `KTCOMPUTE_KEEP_SCRATCH` is set. A failed
  run raises `CalculationError`, which names the run directory when it is kept.
- Codecs and their registry (`ktcompute.codec`: `Codec`, `register`, `get_codec`, and
  `supported_programs`), which translate an input to a program's native input and its
  output back.
- A `messpf` back-end: it writes MESS-PF's input from ktdata's `Conformer` as given (the
  geometry block from `conformer.geometry`, the caller's symmetry factor, and
  `ElectronicLevels` as the ground level (0, 2S + 1 or `ground_degeneracy`) followed by the
  excited levels), and reads the partition functions from `pf.dat`. A run that writes no
  `pf.dat` raises `CalculationError` with MESS's reason.
- An `autotherm` back-end: `compute` with `program="autotherm"` runs autotherm in-process,
  importing it only when the calculation runs, and returns its output with autotherm's
  version. Keywords are rejected, since autotherm takes no settings.

### Changed

- Require ktdata 0.0.4.

### Removed

- The template's placeholder functions `greet` and `greet_jim`.

## [0.0.1] - 2026-11-11
