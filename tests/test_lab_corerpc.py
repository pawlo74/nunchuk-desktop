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

def make_tx(seed, address, spends=None):
    prev = bytes.fromhex(spends)[::-1] if spends else hashlib.sha256(seed.encode()).digest()
    pk = script(address)
    raw = (struct.pack('<i', 2) + b'\x01' + prev
           + struct.pack('<I', 0) + b'\x00' + b'\xff' * 4 + b'\x01'
           + struct.pack('<q', 100000) + bytes([len(pk)]) + pk + bytes(4))
    txid = hashlib.sha256(hashlib.sha256(raw).digest()).digest()[::-1].hex()
    return txid, {'txid': txid, 'hex': raw.hex(), 'blocktime': 1700000000,
                  'decoded': {'vin': [{'txid': prev[::-1].hex(), 'vout': 0}], 'vout': [{'n': 0, 'value': 0.001,
                                        'scriptPubKey': {'address': address}}]}}

class Core:
    def __init__(self):
        self.txs, self.listed, self.unspent = {}, [], []
        self.imported, self.scan_until, self.scan_seconds = True, 0, 0
        self.reject_rescan, self.blocks = False, 100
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

    def pending(self, seed, address, spends=None, **item):
        # An unconfirmed transaction made by another wallet application.
        txid, tx = make_tx(seed, address, spends)
        tx['blocktime'] = None
        self.txs[txid] = tx
        self.listed.append({'txid': txid, 'address': address, 'confirmations': 0,
                            'category': 'send' if spends else 'receive', **item})
        return txid

    def move(self, seed, address, spends):
        # A transfer within the wallet: Core has it but never lists it.
        txid = self.pending(seed, address, spends)
        self.listed.pop()
        self.txs[txid].update(confirmations=0, mempoolconflicts=[], walletconflicts=[])
        self.unspent = [u for u in self.unspent if u['txid'] != spends]
        self.unspent.append({'txid': txid, 'vout': 0, 'address': address,
                             'amount': 0.001, 'confirmations': 0})
        return txid

    def confirm(self, txid):
        self.blocks += 1
        self.txs[txid]['blocktime'] = 1700000000
        for i in [self.txs[txid]] + [i for i in self.listed if i['txid'] == txid]:
            i.update(blockheight=self.blocks, confirmations=1)
        for u in self.unspent:
            if u['txid'] == txid: u['confirmations'] = 1

    def scan(self):
        self.scan_until = time.time() + self.scan_seconds
        time.sleep(self.scan_seconds)

    def call(self, method, params):
        if method == 'getblockchaininfo':
            return {'chain': 'test', 'blocks': self.blocks, 'bestblockhash': f'{self.blocks:064x}',
                    'mediantime': 1700000000}, None
        if method == 'getnetworkinfo': return {'version': 300000}, None
        if method == 'getwalletinfo':
            busy = time.time() < self.scan_until
            return {'txcount': len(self.txs), 'scanning': {'duration': 1, 'progress': .5} if busy else False}, None
        if method == 'getaddressinfo': return {'solvable': self.imported}, None
        if method == 'listtransactions': return self.listed, None
        if method == 'listunspent':
            least = params[0] if params else 1
            return [u for u in self.unspent if u['confirmations'] >= least], None
        if method == 'gettransaction':
            if params[0] not in self.txs:
                return None, {'code': -5, 'message': 'Invalid or non-wallet transaction id'}
            return self.txs[params[0]], None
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

class Watch:
    # Keeps the application running while Core receives transactions.
    def __init__(self, exe, core, profile):
        self.lines, self.ready = [], threading.Event()
        self.p = subprocess.Popen([exe, 'watch', str(core.port), str(profile)], text=True,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        threading.Thread(target=self.read, daemon=True).start()
        assert self.ready.wait(30), self.lines

    def read(self):
        for line in self.p.stdout:
            self.lines.append(line.split())
            if self.lines[-1] == ['ready']: self.ready.set()

    def wait(self, line, seconds=12):
        end = time.time() + seconds
        while line not in self.lines:
            assert time.time() < end, ('missing', line, self.lines[-8:])
            time.sleep(.1)

    def show(self):
        start = len(self.lines)
        self.p.stdin.write('show\n'); self.p.stdin.flush()
        end = time.time() + 10
        while ['shown'] not in self.lines[start:]:
            assert time.time() < end, 'no answer'
            time.sleep(.05)
        rows = self.lines[start:]
        return ({r[1]: r[2:] for r in rows if r[0] == 'history'}, {r[1]: r[2] for r in rows if r[0] == 'coin'})

    def __enter__(self): return self
    def __exit__(self, *a):
        self.p.stdin.close()
        try: self.p.wait(15)
        except subprocess.TimeoutExpired: self.p.kill()

PENDING, CONFIRMED, COIN_LEAVING = '3', '5', '4'

def watch(exe, work, name):
    core, profile, _ = setup(work, name)
    derived = [r[1] for r in run(NEW, 'derive', core, profile) if r[0] == 'derived']
    return core, derived, Watch(exe, core, profile)

def test_new_receive(work):
    core, derived, app = watch(NEW, work, 'receive')
    with app:
        txid = core.pending('incoming', derived[6])
        app.wait(['tx', txid, PENDING])
        history, coins = app.show()
        assert history[txid] == [PENDING, '1'] and txid in coins, (history, coins)
        core.confirm(txid)
        app.wait(['tx', txid, CONFIRMED])
        assert app.show()[0][txid][0] == CONFIRMED
    return 'unconfirmed payment shown, then confirmed'

def test_new_far_address(work):
    core, derived, app = watch(NEW, work, 'far')
    with app:
        txid = core.pending('far', derived[60])
        app.wait(['tx', txid, PENDING])
        history, coins = app.show()
        assert txid in history and txid in coins, (history, coins)
    return 'address 60 found after 5 used ones'

def test_new_send(work):
    # The coins of this wallet leave through another application, without change.
    core, derived, app = watch(NEW, work, 'send')
    outside = 'tb1qrp33g0q5c5txsp9arysrx4k6zdkfs4nce4xj0gdcccefvpysxf3q0sl5k7'
    coin = core.unspent[0]['txid']
    with app:
        foreign = core.pending('foreign', outside, spends='ab' * 32)
        txid = core.pending('sweep', outside, spends=coin)
        app.wait(['tx', txid, PENDING])
        history, coins = app.show()
        assert history[txid] == [PENDING, '0'] and foreign not in history, history
        assert coins[coin] == COIN_LEAVING, coins
    return 'sent coins leave, unrelated payment ignored'

def transfer(exe, work, name, seconds):
    core, derived, app = watch(exe, work, name)
    coin = core.unspent[0]['txid']
    with app:
        first = core.move('first', derived[60], coin)
        app.wait(['tx', first, PENDING], seconds)
        history, coins = app.show()
        assert history[first][0] == PENDING and coins[coin] == COIN_LEAVING and first in coins, (history, coins)
        # Spending it again leaves no unspent output pointing at the first one.
        core.confirm(first)
        second = core.move('second', derived[61], first)
        app.wait(['tx', second, PENDING], seconds)
        app.wait(['tx', first, CONFIRMED], seconds)
        core.confirm(second)
        app.wait(['tx', second, CONFIRMED], seconds)
        assert not [r for r in app.lines if r[0] == 'status' and int(r[2]) < 0], app.lines

def test_new_transfer(work):
    transfer(NEW, work, 'transfer', 12)
    return 'transfer to own address shown'

def test_new_transfer_closed(work):
    # Both transfers happened while the application was closed.
    core, profile, _ = setup(work, 'closed')
    derived = [r[1] for r in run(NEW, 'derive', core, profile) if r[0] == 'derived']
    first = core.move('first', derived[60], core.unspent[0]['txid'])
    core.confirm(first)
    second = core.move('second', derived[61], first)
    with Watch(NEW, core, profile) as app:
        history, coins = app.show()
        assert history[first][0] == CONFIRMED and history[second][0] == PENDING, history
    return 'earlier transfers found after start'

def test_new_transfer_old(work):
    try: transfer(OLD, work, 'transferold', 66)
    except AssertionError as e:
        if e.args and e.args[0][0] == 'missing': return 'old build never shows a transfer'
        raise
    raise AssertionError('old bug not reproduced')

def test_new_without_address(work):
    core, derived, app = watch(NEW, work, 'noaddress')
    with app:
        core.pending('data', derived[7], spends='cd' * 32)
        del core.listed[-1]['address']
        replaced = core.pending('old', derived[8], replaced_by_txid='00' * 32)
        txid = core.pending('after', derived[6])
        app.wait(['tx', txid, PENDING])
        assert replaced not in app.show()[0]
        assert not [r for r in app.lines if r[0] == 'status' and int(r[2]) < 0], app.lines
    return 'entry without an address does not stop the sync'

def test_quiet(work):
    # No extra refreshes while nothing happens: they disturb the coin list.
    core, derived, app = watch(NEW, work, 'quiet')
    with app:
        time.sleep(3)
        before = app.lines.count(['balance'])
        time.sleep(22)
        assert app.lines.count(['balance']) == before, app.lines
    return 'no refresh without a change'

def test_new_far_old(work):
    core, derived, app = watch(OLD, work, 'farold')
    with app:
        txid = core.pending('far', derived[60])
        time.sleep(66)
        assert txid not in app.show()[0], 'old bug not reproduced'
    return 'old build never shows a far address'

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
             test_bbqr_sent, test_bbqr_unsent, test_new_receive, test_new_far_address,
             test_new_send, test_new_without_address, test_quiet,
             test_new_transfer, test_new_transfer_closed]
    if OLD: tests += [test_repair, test_rescan_old, test_bbqr_old, test_new_far_old,
                       test_new_transfer_old]
    failed = 0
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work, ThreadPoolExecutor(8) as pool:
        jobs = [(t.__name__, pool.submit(t, work)) for t in tests]
        for name, job in jobs:
            try: print('PASS', name, '-', job.result())
            except Exception as e: failed += 1; print('FAIL', name, repr(e)[:1500])
    sys.exit(bool(failed))
