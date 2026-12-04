# Changelog

All notable changes to the off-conformance suite are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). Versions follow
the suite's version scheme (PEP 440): `0.3.0.devN` while the tracked specification is
`0.3-draft`, then `0.3.0` and `0.3.0.postN` for corrections (`docs/operations.md`, section 10).
Every release names its cases per class and status and the changes since the previous release
in a generated summary on its GitHub Release.

## [Unreleased]

## [0.3.0.dev1] - 2026-12-04

The first release of the suite: the OFF core cases of specification version `0.3-draft`, without
extensions.

### Added

- Cases in four conformance classes: `core-evaluator` (fitness decisions, Section 15.1, Appendix
  A and the guides' end-to-end examples), `core-verifier` (report authentication, including the
  adversarial JWS set), `core-validator` (strict JSON, typed values, times, URIs and object
  validity per type) and `core-issuer` (signed report output).
- The case format (`case.json`, `artifacts.json`) with JSON Schemas, and `off-conformance check`.
- The fixture generator `off-conformance generate`: name-derived TEST-ONLY keys, deterministic
  ES256 signatures (RFC 6979) and adversarial JWS variants.
- The adapter protocol, version 1, and the runner `off-conformance run` with JSON, JUnit and
  text reports.
- The normative-statement inventory of the specification text and `off-conformance coverage`,
  with the coverage gate at 100.
- The release archive with every generated file, `SHA256SUMS` and a build provenance attestation.
