# Vendored OFF worked examples

`examples/` is an unchanged copy of the worked examples of the OFF specification. Do not edit it
by hand: a defect in an example is raised on the specification repository, and the copy is
updated only with `scripts/sync_examples.py` (see `docs/operations.md`).

| | |
|---|---|
| Repository | https://github.com/open-fitness-framework/off-specification.git |
| Commit | `6caf96d88144d33ad4200ed0685f06462a8c3778` |
| Path | `spec/0.3/examples/` |
| Commit date | 2026-11-29 |
| Synced | 2026-12-04 |

`SHA256SUMS` lists the SHA-256 of every file of `examples/`; the tests compare the copy with it.

## License

The specification repository licenses its code components under the Apache License 2.0: "Examples,
JSON Schemas, JSON-LD contexts, test vectors and conformance tests are licensed under the Apache
License 2.0" (README of the repository, section "License"). The vendored files keep this license;
its text is in `LICENSE` next to this note. The cases of this suite that are built from them are
licensed like every case (CC-BY-SA-4.0, `LICENSE-DATA`) and name the example they come from.

## Test keys

`examples/*/src/keys/TEST-ONLY-*.private.jwk.json` are private keys the specification publishes
for testing only. They are not secret and carry no authority. They are the only private keys
committed to this repository; `off-conformance check` reports a private JWK anywhere else.
