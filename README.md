# ChainLens

A Bitcoin transaction and block inspector with a full script interpreter, written from scratch in pure Python (standard library only). It parses any transaction or block, explains it in plain language, and checks every signature the way Bitcoin Core does.

It does not stop at parsing: it executes scripts, verifies signatures, and reads Bitcoin Core's own block storage files.

## Features

- **Parse** transactions (legacy and segwit, BIP144) and blocks: txid, wtxid, size, weight, vbytes, fee, fee rate, inputs and outputs, script types and addresses, script disassembly, OP_RETURN payloads, RBF (BIP125), absolute and relative timelocks (BIP68), segwit savings, warnings.
- **Execute** scripts with an interpreter that follows Bitcoin Core's `interpreter.cpp`: all opcodes, 21 verification flags with their exact error codes, P2SH, segwit v0 (P2WPKH, P2WSH), Taproot key path and tapscript (BIP341/342: OP_SUCCESS, CHECKSIGADD, the validation weight budget, annex), CLTV and CSV.
- **Sighash** for all three generations: legacy (with the SIGHASH_SINGLE bug and FindAndDelete), BIP143, BIP341.
- **Blocks**: header, proof of work, merkle root, BIP34 height, BIP141 witness commitment, Bitcoin Core `blk*.dat` files with the `xor.dat` key, `rev*.dat` undo data (Core's VARINT, amount compression and script compression).
- **Real data**: downloads a mainnet block and the outputs it spends (read-only, mempool.space) and verifies every input.
- **Web visualizer**: money flow diagram, plain English story, warnings, a step by step script playground, Core block file upload, real block check.

## Run

Tested on Python 3.14. Nothing to install (pytest only for the tests).

```bash
python3 -m pytest -q                                     # all tests

python3 web.py                                           # web visualizer on http://127.0.0.1:3000 (PORT to change)
python3 cli.py tx <raw_hex> --prevouts prevouts.json     # report + script verification of every input
python3 cli.py blk blk04330.dat --rev rev04330.dat --xor xor.dat   # Core's raw block files
python3 cli.py verify-real 900000                        # verify all 4386 inputs of mainnet block 900000
python3 cli.py eval "2 3 ADD 5 EQUAL" --flags P2SH       # run a script with no transaction
python3 cli.py asm 76a914...88ac                         # disassemble
python3 tools/fetch_block.py 850000                      # cache another block (read-only API)
```

Web API: `GET /api/health`, `POST /api/tx`, `POST /api/script` (trace), `GET /api/examples`, `GET /api/block`, `POST /api/blockfiles` (blk/rev/xor as base64), `GET /api/blockfiles/<hash>/<i>`.

Every command and endpoint answers in one JSON report format (`analyze.py`): `txid`, `wtxid`, `size`, `weight`, `vbytes`, `fee`, `feerate_sat_vb`, `inputs`, `outputs`, `locktime`, `rbf_signaling`, `segwit_savings`, `warnings`, `script_verification`. Errors are JSON too: `{"error": "...", "message": "..."}`, exit status 1 on the CLI.

## Tests and results

| check | result |
|---|---|
| Bitcoin Core `script_tests.json` | 1284 of 1284 pass with the exact expected error code |
| Core `tx_valid.json` / `tx_invalid.json` | 122 / 98 pass, plus the "flags are minimal" checks Core runs |
| Core `sighash.json` | 500 of 500 |
| BIP341 wallet vectors | all scriptPubKeys, key path sighashes and signatures byte exact |
| Core blk/rev/xor files | block 900000 written as XORed blk and rev records: hash, height, 1562 txs and fees read back exactly |
| mainnet block 900000 | 1562 txs, 4386 inputs verified, 0 failures, about 12 s; fees 1,791,835 sats; coinbase = 3.125 BTC + fees |

2349 tests pass in about 20 s on a laptop (2040 for chainlens, 309 for keyforge). The vectors are unmodified copies from bitcoin/bitcoin and bitcoin/bips at pinned commits; sources and SHA-256 of every file are in `vectors/SOURCES.md`.

## Design

```
chainlens/
  serialize.py    byte reader, CompactSize varints (canonical check)
  tx.py           Tx / TxIn / TxOut, BIP144, txid / wtxid / weight, Core's CheckTransaction
  script.py       opcode table, push parsing with Core's cursor rules, script numbers, ASM in and out
  sighash.py      legacy, BIP143 and BIP341 signature hashes
  taproot.py      TapLeaf / TapBranch / TapTweak, trees, control blocks
  interpreter.py  EvalScript, VerifyScript, witness programs, signature checkers, flags and error codes
  analyze.py      the human report (types, timelocks, savings, warnings, verification)
  block.py        headers, merkle, BIP34, witness commitment, blk/rev/xor files, undo decoding
  blockfiles.py   pair blocks with their undo records, one summary per block with fees
  realdata.py     load the cached mainnet block and verify it
cli.py, web.py, static/index.html, tools/fetch_block.py
keyforge/         vendored crypto and keys library (see below)
```

Choices worth knowing:
- The interpreter follows Core's control flow line by line (same error for the same failure), because the official `script_tests.json` checks the exact error code of every case.
- `rev*.dat` records are paired with blocks by shape and the undo checksum (which commits to the parent block hash), because Core does not always write undo data in block order.

## Built on keyforge

Curves, hashes, ECDSA, Schnorr and addresses come from keyforge, my from-scratch secp256k1 / BIP32 / address library. It is vendored in `keyforge/` with its own tests, so this repo runs on its own.

## Limits

Pure Python, so it is slow next to libsecp256k1 (about 375 inputs per second). It verifies scripts, not full consensus: no UTXO set, no BIP30, no sigop or block weight limits beyond what is reported. Educational code, not constant time: never use it with real keys.

## License

MIT, see `LICENSE`.
