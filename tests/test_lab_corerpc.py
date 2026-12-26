"""Core RPC sync tests against a fake Bitcoin Core on 127.0.0.1.

Usage: python test_lab_corerpc.py lab_corerpc.exe [unfixed.exe]
With a second executable, also proves that the test detects the old bugs and
that the fixed build repairs a profile damaged by them.
"""
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import base64, hashlib, json, shutil, struct, subprocess, sys, tempfile, threading, time, zlib

CHARS = 'qpzry9x8gf2tvdw0s3jn54khce6mua7l'

def script(address):
    data = [CHARS.index(c) for c in address[address.rindex('1') + 1:-6]]
    bits = ''.join(f'{v:05b}' for v in data[1:])
    prog = bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits) // 8 * 8, 8))
    return bytes([0x50 + data[0] if data[0] else 0, len(prog)]) + prog

def make_tx(seed, address):
    pk = script(address)
    raw = (struct.pack('<i', 2) + b'\x01' + hashlib.sha256(seed.encode()).digest()
           + struct.pack('<I', 0) + b'\x00' + b'\xff' * 4 + b'\x01'
           + struct.pack('<q', 100000) + bytes([len(pk)]) + pk + bytes(4))
    txid = hashlib.sha256(hashlib.sha256(raw).digest()).digest()[::-1].hex()
    return txid, {'txid': txid, 'hex': raw.hex(), 'blocktime': 1700000000,
                  'decoded': {'vout': [{'n': 0, 'value': 0.001,
                                        'scriptPubKey': {'address': address}}]}}

class Core:
    def __init__(self):
        self.txs, self.listed, self.unspent = {}, [], []
        self.imported, self.scan_until, self.scan_seconds = True, 0, 0
        self.reject_rescan = False
        core = self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                req = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                result, error = core.call(req['method'], req['params'])
                body = json.dumps({'result': result, 'error': error}).encode()
                try:
                    self.send_response(200)
                    self.send_header('Content-Length', str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                except OSError:
                    pass  # client timed out, as with a real long scan
        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.server.daemon_threads = True
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_address[1]

    def receive(self, seed, address, spent=False, change_only=False):
        txid, tx = make_tx(seed, address)
        self.txs[txid] = tx
        # Core lists the payment, never the change output.
        shown = 'tb1qexternal' if change_only else address
        self.listed.append({'txid': txid, 'address': shown, 'blockheight': 100,
                            'category': 'send' if change_only else 'receive'})
        if not spent:
            self.unspent.append({'txid': txid, 'vout': 0, 'address': address,
                                 'amount': 0.001, 'confirmations': 1})

    def scan(self):
        self.scan_until = time.time() + self.scan_seconds
        time.sleep(self.scan_seconds)

    def call(self, method, params):
        if method == 'getblockchaininfo':
            return {'chain': 'test', 'blocks': 100, 'bestblockhash': '00' * 32,
                    'mediantime': 1700000000}, None
        if method == 'getnetworkinfo': return {'version': 300000}, None
        if method == 'getwalletinfo':
            busy = time.time() < self.scan_until
            return {'scanning': {'duration': 1, 'progress': .5} if busy else False}, None
        if method == 'getaddressinfo': return {'solvable': self.imported}, None
        if method == 'listtransactions': return self.listed, None
        if method == 'listunspent': return self.unspent, None
        if method == 'gettransaction': return self.txs[params[0]], None
        if method == 'importdescriptors':
            self.scan(); self.imported = True
            return [{'success': True}] * len(params[0]), None
        if method == 'rescanblockchain':
            if self.reject_rescan: return None, {'code': -4, 'message': 'busy'}
            self.scan(); return {'start_height': 1, 'stop_height': 100}, None
        return None, {'code': -32601, 'message': 'not found'}

def run(exe, mode, core, profile, *args):
    p = subprocess.run([exe, mode, str(core.port), str(profile), *args],
                       capture_output=True, text=True, timeout=55)
    assert p.returncode == 0 and 'done' in p.stdout, (mode, p.returncode, p.stdout[-800:], p.stderr[-400:])
    return [line.split() for line in p.stdout.splitlines()]

def addresses(out):
    rows = [r for r in out if r[0] == 'address']
    return {r[3] for r in rows if r[2] == '1'}, len(rows)

def setup(work, name):
    core, profile = Core(), Path(work) / name
    profile.mkdir()
    new = [r for r in run(NEW, 'create', core, profile) if r[0] == 'new']
    ext, change = ([r[2] for r in new if r[1] == k] for k in '01')
    core.receive('unspent', ext[0])
    core.receive('spent', ext[1], spent=True)
    core.receive('change', change[0], spent=True, change_only=True)
    run(NEW, 'mark', core, profile, ext[2])
    return core, profile, {ext[0], ext[1], ext[2], change[0]}

def test_usage(work):
    core, profile, expected = setup(work, 'usage')
    first = addresses(run(NEW, 'sync', core, profile))
    second = addresses(run(NEW, 'sync', core, profile))
    assert first[0] == second[0] == expected, (first, second, expected)
    assert first[1] == second[1], ('address list grew', first[1], second[1])
    return f'used {len(second[0])} of {second[1]}'

def test_repair(work):
    core, profile, expected = setup(work, 'repair')
    run(OLD, 'sync', core, profile)
    damaged = addresses(run(OLD, 'sync', core, profile))
    assert len(damaged[0]) > len(expected), 'old bug not reproduced'
    run(NEW, 'sync', core, profile)
    fixed = addresses(run(NEW, 'sync', core, profile))
    # The old build erased the manual mark, so only chain history can remain.
    assert fixed[0] <= expected and len(fixed[0]) == len(expected) - 1, (fixed, expected)
    return f'old used {len(damaged[0])} of {damaged[1]}, repaired to {len(fixed[0])}'

def rescan(exe, work, name, seconds, reject=False):
    core, profile, _ = setup(work, name)
    core.scan_seconds, core.reject_rescan = seconds, reject
    return next(r[1] for r in run(exe, 'rescan', core, profile) if r[0] == 'rescan')

def test_rescan(work):
    assert rescan(NEW, work, 'long', 8) == 'ok'
    return 'long scan accepted'

def test_rescan_short(work):
    assert rescan(NEW, work, 'short', 0) == 'ok'
    return 'short scan accepted'

def test_rescan_rejected(work):
    assert rescan(NEW, work, 'rejected', 0, True) == 'error'
    return 'real error reported'

def test_rescan_old(work):
    assert rescan(OLD, work, 'old-long', 8) == 'error', 'old bug not reproduced'
    return 'old build reports a false error'

def import_errors(exe, work, name):
    core, profile, _ = setup(work, name)
    core.imported, core.scan_seconds = False, 8
    return [r for r in run(exe, 'sync', core, profile) if r[0] == 'status' and int(r[2]) < 0]

def test_import(work):
    errors = import_errors(NEW, work, 'import')
    assert not errors, errors
    return 'no false error during import scan'

def bbqr(exe, psbt):
    p = subprocess.run([exe, 'bbqr', '0', '-', psbt], capture_output=True, text=True, timeout=8)
    assert p.returncode == 0 and 'done' in p.stdout, (p.returncode, p.stdout[-400:])
    return [line.split() for line in p.stdout.splitlines()]

def test_bbqr_sent(work):
    # A sent transaction has no PSBT. Exporting it used to loop forever.
    assert ['bbqr', 'error'] in [r[:2] for r in bbqr(NEW, '')]
    return 'sent transaction reports an error'

def test_bbqr_unsent(work):
    raw = bytes.fromhex(make_tx('bbqr', 'tb1qw508d6qejxtdg4y5r3zarvary0c5xw7kxpjzsx')[1]['hex'])
    psbt = b'psbt\xff\x01\x00' + bytes([len(raw)]) + raw + bytes(3)
    parts = [r[1] for r in bbqr(NEW, base64.b64encode(psbt).decode()) if r[0] == 'part']
    assert parts and all(p.startswith('B$') and p[3] == 'P' for p in parts), parts
    text = ''.join(p[8:] for p in parts)
    data = base64.b32decode(text + '=' * (-len(text) % 8))
    if parts[0][2] == 'Z': data = zlib.decompress(data, -10)
    assert data == psbt, 'PSBT changed by the export'
    return f'unsent transaction exported in {len(parts)} part(s)'

def test_bbqr_old(work):
    try: bbqr(OLD, '')
    except subprocess.TimeoutExpired: return 'old build hangs on a sent transaction'
    raise AssertionError('old bug not reproduced')

if __name__ == '__main__':
    NEW = str(Path(sys.argv[1]).resolve())
    OLD = str(Path(sys.argv[2]).resolve()) if len(sys.argv) > 2 else None
    tests = [test_usage, test_rescan, test_rescan_short, test_rescan_rejected, test_import,
             test_bbqr_sent, test_bbqr_unsent]
    if OLD: tests += [test_repair, test_rescan_old, test_bbqr_old]
    failed = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work, ThreadPoolExecutor(4) as pool:
        jobs = [(t.__name__, pool.submit(t, work)) for t in tests]
        for name, job in jobs:
            try: print('PASS', name, '-', job.result())
            except Exception as e: failed += 1; print('FAIL', name, repr(e)[:1500])
    sys.exit(bool(failed))
