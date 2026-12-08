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

## [0.0.1] - 2026-11-11
