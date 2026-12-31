#!/usr/bin/env python3
"""chainlens web visualizer (standard library http.server, no dependencies).

  python3 web.py            # serves http://127.0.0.1:3000  (PORT env var to change)

Endpoints:
  GET  /                     the single page app (static/index.html)
  GET  /api/health           {"ok": true}
  POST /api/tx               {"raw": hex, "prevouts": [{"value", "script_pubkey"}]?} -> report
  GET  /api/examples         real mainnet transactions from the cached block, one per input type
  GET  /api/examples/<txid>  {"raw", "prevouts"} for one example
  POST /api/script           {"asm": "...", "flags": "P2SH"} -> step by step stack trace
  GET  /api/block            structural check + verification stats of the cached block (cached)
  POST /api/blockfiles       {"blk", "rev", "xor"} as base64 -> one summary per block (Core's raw files)
  GET  /api/blockfiles/<hash>/<i>  full report of transaction i of an uploaded block
"""

import base64
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "keyforge"))  # vendored copy

from chainlens.analyze import analyze, input_type  # noqa: E402
from chainlens.interpreter import ScriptError, TxChecker, eval_script, parse_flags  # noqa: E402
from chainlens.script import parse_asm  # noqa: E402
from chainlens.tx import Tx, TxOut  # noqa: E402

STATIC = os.path.join(HERE, "static")
_UPLOADED = {}  # block hash -> block summary, for the expandable transaction list
_EXAMPLES = None
_BLOCK_STATS = None


def _examples():
    """Pick one real transaction per input type from the cached block."""
    global _EXAMPLES
    if _EXAMPLES is not None:
        return _EXAMPLES
    from chainlens.realdata import available_heights, load_block
    _EXAMPLES = {}
    heights = available_heights()
    if not heights:
        return _EXAMPLES
    block, prevouts, meta = load_block(heights[0])
    for tx in block.txs[1:]:
        spent = prevouts[tx.txid()]
        t, _ = input_type(tx.inputs[0], spent[0])
        if t not in _EXAMPLES and len(tx.inputs) <= 4:
            _EXAMPLES[t] = {"txid": tx.txid(), "type": t, "height": meta["height"], "raw": tx.hex(),
                            "prevouts": [{"value": o.value, "script_pubkey": o.script_pubkey.hex()} for o in spent]}
    return _EXAMPLES


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _error(self, code, kind, msg):
        self._send(code, {"error": kind, "message": msg})

    def log_message(self, fmt, *args):  # keep the console quiet
        pass

    def do_GET(self):
        global _BLOCK_STATS
        if self.path in ("/", "/index.html"):
            with open(os.path.join(STATIC, "index.html"), "rb") as f:
                return self._send(200, f.read(), "text/html; charset=utf-8")
        if self.path == "/api/health":
            return self._send(200, {"ok": True})
        if self.path == "/api/examples":
            return self._send(200, [{"txid": e["txid"], "type": t, "height": e["height"]} for t, e in _examples().items()])
        if self.path.startswith("/api/examples/"):
            txid = self.path.rsplit("/", 1)[1]
            for e in _examples().values():
                if e["txid"] == txid:
                    return self._send(200, e)
            return self._error(404, "NOT_FOUND", "unknown example")
        if self.path.startswith("/api/blockfiles/"):
            parts = self.path.split("/")
            rep = _UPLOADED.get(parts[3]) if len(parts) == 5 else None
            if rep is None or not parts[4].isdigit() or int(parts[4]) >= len(rep["transactions"]):
                return self._error(404, "NOT_FOUND", "upload the block files first")
            return self._send(200, rep["transactions"][int(parts[4])])
        if self.path == "/api/block":
            if _BLOCK_STATS is None:
                from chainlens.realdata import available_heights, verify_block
                hs = available_heights()
                if not hs:
                    return self._error(404, "NO_DATA", "run tools/fetch_block.py first")
                _BLOCK_STATS = verify_block(hs[0])
            return self._send(200, _BLOCK_STATS)
        return self._error(404, "NOT_FOUND", self.path)

    def do_POST(self):
        try:
            length = int(self.headers.get("Content-Length", 0))
            if length > 600_000_000:
                return self._error(413, "TOO_LARGE", "request body over 600 MB")
            req = json.loads(self.rfile.read(length) or b"{}")
        except (ValueError, json.JSONDecodeError):
            return self._error(400, "BAD_JSON", "body must be JSON")
        try:
            if self.path == "/api/blockfiles":
                from chainlens.blockfiles import BlockFileError, analyze_block_files
                try:
                    files = {k: base64.b64decode(req.get(k) or "") for k in ("blk", "rev", "xor")}
                    blocks = analyze_block_files(files["blk"], files["rev"], files["xor"])
                except BlockFileError as e:
                    return self._error(400, e.kind, str(e))
                overview = []
                for b in blocks:
                    _UPLOADED[b["hash"]] = b
                    overview.append({k: v for k, v in b.items() if k != "transactions"} | {
                        "txs": [{"i": i, "txid": t["txid"], "fee": t.get("fee"), "feerate_sat_vb": t.get("feerate_sat_vb"),
                                 "inputs": len(t["inputs"]), "outputs": len(t["outputs"])}
                                for i, t in enumerate(b["transactions"])]})
                return self._send(200, {"blocks": overview})
            if self.path == "/api/tx":
                tx = Tx.parse(bytes.fromhex(req["raw"].strip()))
                spent = None
                if req.get("prevouts"):
                    spent = [TxOut(int(p["value"]), bytes.fromhex(p["script_pubkey"])) for p in req["prevouts"]]
                    if len(spent) != len(tx.inputs):
                        return self._error(400, "PREVOUT_MISMATCH", "one prevout per input is needed")
                return self._send(200, analyze(tx, spent, req.get("network", "main")))
            if self.path == "/api/script":
                trace, stack = [], []
                script = parse_asm(req.get("asm", ""))
                try:
                    eval_script(stack, script, parse_flags(req.get("flags", "P2SH")), TxChecker(Tx(), 0, 0), trace=trace)
                    result = {"ok": True}
                except ScriptError as e:
                    result = {"ok": False, "error": e.code}
                result.update(trace=trace, final_stack=[s.hex() for s in stack], script_hex=script.hex())
                return self._send(200, result)
        except KeyError as e:
            return self._error(400, "MISSING_FIELD", str(e))
        except ValueError as e:
            return self._error(400, "INVALID_INPUT", str(e))
        return self._error(404, "NOT_FOUND", self.path)


def main():
    port = int(os.environ.get("PORT", "3000"))
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"http://127.0.0.1:{port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
