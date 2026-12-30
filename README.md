# ChainLens

A Bitcoin transaction and block inspector with a full script interpreter, written from scratch in pure Python (standard library only).

## What it does

- Parses transactions (legacy and segwit) and blocks, and explains them: fees, fee rate, script types, addresses, timelocks, RBF, warnings.
- Runs every input through a script interpreter that follows Bitcoin Core (P2SH, segwit v0, Taproot, CLTV, CSV) with Core's exact error codes.
- Reads Bitcoin Core's `blk*.dat`, `rev*.dat` and `xor.dat` files.
- Verifies all 4386 inputs of mainnet block 900000 (cached in `data/`).

## Run

```bash
python3 -m pytest -q
python3 cli.py tx <raw_hex> --prevouts prevouts.json
python3 cli.py verify-real 900000
python3 cli.py eval "2 3 ADD 5 EQUAL" --flags P2SH
python3 cli.py asm 76a914...88ac
```

Test vectors come from bitcoin/bitcoin and bitcoin/bips, see `vectors/SOURCES.md`.

MIT license.
