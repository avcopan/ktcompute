# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added

- An `autotherm` back-end: `compute` with `program="autotherm"` runs autotherm in-process,
  importing it only when the calculation runs, and returns its output with autotherm's
  version. Keywords are rejected, since autotherm takes no settings.

### Changed

- Require ktdata 0.0.3
- The `messpf` codec reads ktdata's new `Conformer`: the geometry block from
  `conformer.geometry`, and `ElectronicLevels` as the ground level (0, 2S + 1 or
  `ground_degeneracy`) followed by the excited levels.

## [0.0.1] - 2026-11-11
