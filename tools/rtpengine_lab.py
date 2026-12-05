"""Exercise one PCMA/G.729 call on an isolated userspace RTPengine daemon."""

import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import socket
import struct
import subprocess
import time
from uuid import uuid4


LOOPBACK = '127.0.0.1'
CONTROL = (LOOPBACK, 22222)
RTP = struct.Struct('!BBHII')


def command(control, payload):
    cookie = uuid4().hex.encode()
    control.send(cookie + b' ' + json.dumps(payload).encode())
    response = control.recv(65536)
    echoed, _, result = response.partition(b' ')
    if echoed != cookie:
        raise RuntimeError('Mismatched RTPengine control response')
    status = json.loads(result)
    if status['result'] not in {'ok', 'pong'}:
        raise RuntimeError(f'RTPengine rejected {payload["command"]}: {status}')
    return status


def sdp(port, payload, codec):
    lines = ['v=0', f'o=lab 1 1 IN IP4 {LOOPBACK}', 's=Luminor', f'c=IN IP4 {LOOPBACK}', 't=0 0',
             f'm=audio {port} RTP/AVP {payload}', f'a=rtpmap:{payload} {codec}/8000', 'a=ptime:20']
    if payload == 18:
        lines.append('a=fmtp:18 annexb=no')
    return '\r\n'.join(lines) + '\r\n'


def media_relay(response, payload):
    lines = response['sdp'].splitlines()
    if any(line.startswith('c=') and line != f'c=IN IP4 {LOOPBACK}' for line in lines):
        raise RuntimeError('RTPengine did not advertise an isolated media address')
    _, port, profile, *types = next(line.split() for line in lines if line.startswith('m=audio '))
    if profile != 'RTP/AVP' or str(payload) not in types or not 30000 <= int(port) <= 30100:
        raise RuntimeError(f'Unexpected media relay for payload {payload}: {response["sdp"]}')
    return LOOPBACK, int(port)


def rtp_payload(packet, expected_type, expected_size):
    flags, payload, sequence, timestamp, _ = RTP.unpack_from(packet)
    data = packet[RTP.size:]
    if flags != 0x80 or payload & 0x7f != expected_type or len(data) != expected_size:
        raise RuntimeError(f'Unexpected RTP header or payload size: {flags:x} {payload:x} {len(data)}')
    return data, sequence, timestamp


def cpu_ticks(pid):
    fields = Path(f'/proc/{pid}/stat').read_text().rpartition(') ')[2].split()
    return int(fields[11]) + int(fields[12])


def exercise(process, encoded, pcma_input, packets):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as control, \
         socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as pcma, \
         socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as g729:
        control.connect(CONTROL)
        control.settimeout(0.1)
        for attempt in range(30):
            if process.poll() is not None:
                raise RuntimeError('RTPengine exited before answering ping')
            try:
                command(control, {'command': 'ping'})
                break
            except (TimeoutError, ConnectionRefusedError):
                time.sleep(0.1)
        else:
            raise RuntimeError('RTPengine failed to answer loopback ping')
        control.settimeout(3)
        for endpoint in (pcma, g729):
            endpoint.bind((LOOPBACK, 0))
            endpoint.settimeout(0.5)

        dialogue = {'call-id': 'luminor-loopback', 'from-tag': 'pcma', 'ICE': 'remove', 'flags': ['trust address']}
        offer = command(control, {**dialogue, 'command': 'offer', 'sdp': sdp(pcma.getsockname()[1], 8, 'PCMA'),
                                  'codec': {'mask': ['PCMA'], 'transcode': ['G729']}})
        answer = command(control, {**dialogue, 'command': 'answer', 'to-tag': 'g729',
                                   'sdp': sdp(g729.getsockname()[1], 18, 'G729')})
        toward_pcma = media_relay(offer, 18)
        toward_g729 = media_relay(answer, 8)
        received = {'pcma': [], 'g729': []}
        started = time.monotonic()
        before = cpu_ticks(process.pid)
        for index in range(packets):
            remaining = started + index * 0.020 - time.monotonic()
            if remaining > 0:
                time.sleep(remaining)
            sequence = 10000 + index
            timestamp = 48000 + index * 160
            payload = pcma_input[160 * index:160 * (index + 1)]
            pcma.sendto(RTP.pack(0x80, 8, sequence, timestamp, 441) + payload, toward_g729)
            g729.sendto(RTP.pack(0x80, 18, sequence, timestamp, 442) + encoded[20 * index:20 * (index + 1)], toward_pcma)
            received['pcma'].append(rtp_payload(pcma.recv(4096), 8, 160))
            received['g729'].append(rtp_payload(g729.recv(4096), 18, 20))
        after = cpu_ticks(process.pid)
        elapsed = time.monotonic() - started

        for name, rows in received.items():
            for (_, seq_a, ts_a), (_, seq_b, ts_b) in zip(rows, rows[1:]):
                if (seq_b - seq_a) & 0xffff != 1 or (ts_b - ts_a) & 0xffffffff != 160:
                    raise RuntimeError(f'{name}: RTP discontinuity {seq_a}/{ts_a} to {seq_b}/{ts_b}')
        command(control, {**dialogue, 'command': 'delete', 'to-tag': 'g729', 'delete delay': 0})
    return {'packets_per_direction': packets, 'wall_s': elapsed, 'cpu_s': (after - before) / os.sysconf('SC_CLK_TCK'),
            'payload_sha256': {name: sha256(b''.join(row[0] for row in rows)).hexdigest() for name, rows in received.items()},
            'packet_sha256': {name: [sha256(row[0]).hexdigest() for row in rows] for name, rows in received.items()}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rtpengine', type=Path, default=Path('/usr/bin/rtpengine'))
    parser.add_argument('--library-dir', type=Path)
    parser.add_argument('--g729-input', type=Path, required=True, help='trusted packed active speech, 20 bytes per packet')
    parser.add_argument('--pcma-input', type=Path, help='raw 8 kHz A-law, 160 bytes per packet')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--packets', type=int, default=100)
    args = parser.parse_args()
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        parser.error('Run the pilot in an isolated container with only loopback, such as Docker --network none')
    encoded = args.g729_input.read_bytes()
    if not 2 <= args.packets <= 6000 or len(encoded) < 20 * args.packets:
        parser.error('Check packet count against the packed speech file')
    if args.pcma_input:
        pcma_input = args.pcma_input.read_bytes()[:160 * args.packets]
    else:
        pcma_input = bytes((sample + sequence) & 255 for sequence in range(10000, 10000 + args.packets)
                           for sample in range(160))
    if len(pcma_input) != 160 * args.packets:
        parser.error('PCMA input does not contain the requested packets')
    selected = args.library_dir.resolve(strict=True) if args.library_dir else None
    env = dict(os.environ)
    env.pop('LD_PRELOAD', None)
    if selected:
        env['LD_LIBRARY_PATH'] = str(selected)
    else:
        env.pop('LD_LIBRARY_PATH', None)
    argv = [str(args.rtpengine), '--config-file=none', '--table=-1', '--interface=' + LOOPBACK,
            '--listen-ng=127.0.0.1:22222', '--port-min=30000', '--port-max=30100', '--foreground', '--log-stderr']
    args.output.mkdir(parents=True)
    with (args.output / 'daemon.log').open('wb') as log:
        proc = subprocess.Popen(argv, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            result = exercise(proc, encoded, pcma_input, args.packets)
            maps = Path(f'/proc/{proc.pid}/maps').read_text().splitlines()
            paths = {Path(line.split()[-1]) for line in maps if '/libbcg729.so.' in line}
            library, = paths
            if selected and library.parent != selected:
                raise RuntimeError(f'Unexpected loaded bcg729: {library}')
            result.update(library=str(library), library_sha256=sha256(library.read_bytes()).hexdigest(),
                          rtpengine_sha256=sha256(args.rtpengine.read_bytes()).hexdigest(),
                          g729_input_sha256=sha256(encoded[:20 * args.packets]).hexdigest(),
                          pcma_input_sha256=sha256(pcma_input).hexdigest(), command=argv)
        finally:
            proc.terminate()
            proc.wait(timeout=10)
    (args.output / 'report.json').write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
