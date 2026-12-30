#!/usr/bin/env python3
"""chainlens command line. Every command prints JSON; errors print {"error": ...} and exit 1.

  python3 cli.py tx <raw_hex | file> [--prevouts prevouts.json] [--network main]
  python3 cli.py block <raw_block_file | hex> [--prevouts block_prevouts.json]
  python3 cli.py blk <blkNNNNN.dat> [--rev revNNNNN.dat] [--xor xor.dat] [--limit 5]
  python3 cli.py verify-real [height]          # cached mainnet block, every input verified
  python3 cli.py asm <script_hex>
  python3 cli.py eval "<asm>" [--flags P2SH,WITNESS]   # run a script with no transaction

prevouts.json for `tx` is a list, in input order, of {"value": sats, "script_pubkey": hex}.
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "keyforge"))  # vendored copy

from chainlens.analyze import analyze  # noqa: E402
from chainlens.block import (Block, check_block, iter_blk_file, iter_rev_file,  # noqa: E402
                             parse_block_undo, spent_outputs_from_undo)
from chainlens.interpreter import ScriptError, TxChecker, eval_script, parse_flags  # noqa: E402
from chainlens.script import parse_asm, to_asm  # noqa: E402
from chainlens.tx import Tx, TxOut  # noqa: E402


def _read_hex_or_file(arg: str, binary_ok=True) -> bytes:
    if os.path.exists(arg):
        with open(arg, "rb") as f:
            data = f.read()
        try:
            return bytes.fromhex(data.decode().strip())
        except (UnicodeDecodeError, ValueError):
            if binary_ok:
                return data
            raise
    return bytes.fromhex(arg.strip())


def _load_prevouts(path):
    if not path:
        return None
    with open(path) as f:
        items = json.load(f)
    return [TxOut(int(i["value"]), bytes.fromhex(i["script_pubkey"])) for i in items]


def cmd_tx(a):
    tx = Tx.parse(_read_hex_or_file(a.raw))
    spent = _load_prevouts(a.prevouts)
    if spent is not None and len(spent) != len(tx.inputs):
        raise ValueError(f"prevouts has {len(spent)} entries, tx has {len(tx.inputs)} inputs")
    return analyze(tx, spent, a.network)


def _block_summary(block, spent_map=None, network="main", limit=None):
    res = check_block(block)
    txs = []
    for tx in block.txs[:limit]:
        item = {"txid": tx.txid(), "vbytes": tx.vsize(), "weight": tx.weight(),
                "inputs": len(tx.inputs), "outputs": len(tx.outputs)}
        if spent_map and tx.txid() in spent_map:
            rep = analyze(tx, spent_map[tx.txid()], network, verify=True)
            item.update(fee=rep["fee"], feerate_sat_vb=rep["feerate_sat_vb"],
                        scripts_valid=all(v["valid"] for v in rep["script_verification"]))
        txs.append(item)
    res["transactions"] = txs
    return res


def cmd_block(a):
    block = Block.parse(_read_hex_or_file(a.raw))
    spent_map = None
    if a.prevouts:
        with open(a.prevouts) as f:
            raw = json.load(f)
        spent_map = {k: [TxOut(v, bytes.fromhex(s)) for v, s in outs] for k, outs in raw["prevouts"].items()}
    return _block_summary(block, spent_map, a.network, a.limit)


def cmd_blk(a):
    with open(a.blk, "rb") as f:
        blk = f.read()
    key = b""
    if a.xor:
        with open(a.xor, "rb") as f:
            key = f.read()
    undos = []
    if a.rev:
        with open(a.rev, "rb") as f:
            undos = [u for _, u, _ in iter_rev_file(f.read(), key)]
    out = []
    for n, (_, raw) in enumerate(iter_blk_file(blk, key)):
        if a.limit and n >= a.limit:
            break
        block = Block.parse(raw)
        spent_map = None
        # rev files are written in the same order as blk files only when blocks
        # arrive in order; match by position and check the counts.
        if n < len(undos):
            try:
                spent_map = spent_outputs_from_undo(block, parse_block_undo(undos[n]))
            except ValueError:
                spent_map = None
        out.append(_block_summary(block, spent_map, a.network, limit=0 if not a.full else None))
    return {"blocks": out}


def cmd_verify_real(a):
    from chainlens.realdata import available_heights, verify_block
    heights = available_heights()
    if not heights:
        raise ValueError("no cached block; run tools/fetch_block.py first")
    return verify_block(a.height or heights[0])


def cmd_asm(a):
    return {"asm": to_asm(bytes.fromhex(a.script))}


def cmd_eval(a):
    stack = []
    script = parse_asm(a.asm)
    try:
        eval_script(stack, script, parse_flags(a.flags), TxChecker(Tx(), 0, 0))
        return {"ok": True, "stack": [s.hex() for s in stack], "script_hex": script.hex()}
    except ScriptError as e:
        return {"ok": False, "error": e.code, "stack": [s.hex() for s in stack]}


def main(argv=None):
    p = argparse.ArgumentParser(description="Bitcoin transaction and block inspector")
    p.add_argument("--network", default="main")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("tx"); s.add_argument("raw"); s.add_argument("--prevouts")
    s = sub.add_parser("block"); s.add_argument("raw"); s.add_argument("--prevouts"); s.add_argument("--limit", type=int)
    s = sub.add_parser("blk"); s.add_argument("blk"); s.add_argument("--rev"); s.add_argument("--xor")
    s.add_argument("--limit", type=int, default=0); s.add_argument("--full", action="store_true")
    s = sub.add_parser("verify-real"); s.add_argument("height", nargs="?", type=int)
    s = sub.add_parser("asm"); s.add_argument("script")
    s = sub.add_parser("eval"); s.add_argument("asm"); s.add_argument("--flags", default="P2SH")
    a = p.parse_args(argv)
    handler = {"tx": cmd_tx, "block": cmd_block, "blk": cmd_blk, "verify-real": cmd_verify_real,
               "asm": cmd_asm, "eval": cmd_eval}[a.cmd]
    try:
        print(json.dumps(handler(a), indent=2))
        return 0
    except (ValueError, KeyError, OSError) as e:
        print(json.dumps({"error": type(e).__name__, "message": str(e)}))
        return 1


if __name__ == "__main__":
    sys.exit(main())
