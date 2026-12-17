"""Frozen contracts shared by the pipeline under test and the evaluation harness.

Nothing in this package implements pipeline behaviour. It defines the shapes both sides
exchange (payloads, cases, snapshots, driver protocol) plus canonical, deterministic helpers
that both sides must agree on (identifier normalisation, payload text extraction, template rendering).
"""
CONTRACTS_VERSION = "contracts-1.0.0"
