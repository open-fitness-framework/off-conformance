# Vendored OFF specification text and worked examples

`examples/` is an unchanged copy of the worked examples of the OFF specification, and
`open-fitness-framework-spec.md` an unchanged copy of the specification text, both at the
same commit. Do not edit them by hand: a defect is raised on the specification repository, and
the copy is updated only with `scripts/sync_examples.py` (see `docs/operations.md`). The
statement inventory (`inventory/statements.json`) is checked against the vendored text.

| | |
|---|---|
| Repository | https://github.com/open-fitness-framework/off-specification.git |
| Commit | `8c3a7b8ca497ec5735e658ee5a4fca634bc27d3b` |
| Paths | `spec/0.3/examples/`, `spec/0.3/open-fitness-framework-spec.md` |
| Commit date | 2026-12-04 |
| Synced | 2026-12-04 |

`SHA256SUMS` lists the SHA-256 of every file of `examples/` and of the specification text;
the tests compare the copy with it.

## License

The specification repository licenses its code components under the Apache License 2.0: "Examples,
JSON Schemas, JSON-LD contexts, test vectors and conformance tests are licensed under the Apache
License 2.0" (README of the repository, section "License"). The vendored examples keep this license;
its text is in `LICENSE` next to this note. The specification text is licensed under the W3C
Document License, adapted for OFF: "you may copy and distribute the specification unchanged, in
any medium, with attribution" (same README section). It is vendored unchanged, with this note as
attribution, and only read by the inventory check. The cases of this suite that are built from
the examples are licensed like every case (CC-BY-SA-4.0, `LICENSE-DATA`) and name the example
they come from.

## Test keys

`examples/*/src/keys/TEST-ONLY-*.private.jwk.json` are private keys the specification publishes
for testing only. They are not secret and carry no authority. They are the only private keys
committed to this repository; `off-conformance check` reports a private JWK anywhere else.
