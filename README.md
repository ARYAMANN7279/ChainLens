# chainlens

A Bitcoin transaction and block inspector written from scratch in pure Python (standard library only).

Work in progress. The plan: parse transactions and blocks, explain them in plain language, and verify every input with a script interpreter that behaves like Bitcoin Core.

First piece: `keyforge/`, a small from-scratch library for the hashes, curve math, signatures and addresses that the rest needs.

MIT license.
