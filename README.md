# ChainLens

A Bitcoin transaction and block inspector written from scratch in pure Python (standard library only).

## Status

- `keyforge/`: SHA-256, RIPEMD-160, tagged hashes, secp256k1, ECDSA (RFC6979), BIP340 Schnorr, Base58, Bech32/Bech32m, addresses, BIP32, BIP39. Tested on the official vectors.
- `chainlens/tx.py`: legacy and segwit (BIP144) transactions, txid, wtxid, weight.
- `chainlens/sighash.py`: legacy, BIP143 and BIP341 signature hashes.
- `chainlens/interpreter.py`: script interpreter that follows Bitcoin Core. It passes all 1284 cases of Core's `script_tests.json` with the exact error codes, plus `tx_valid.json`, `tx_invalid.json` and `sighash.json`.
- Taproot: BIP341 wallet vectors pass.

Next: a readable report per transaction, blocks, and real mainnet data.

## Run the tests

```bash
python3 -m pytest -q
```

MIT license.
