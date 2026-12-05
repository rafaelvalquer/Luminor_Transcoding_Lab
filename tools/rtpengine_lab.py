"""Exercise PCMA/G.729 calls on an isolated userspace RTPengine daemon."""

import argparse
from contextlib import ExitStack
from dataclasses import dataclass, field
from hashlib import sha256
import json
import os
from pathlib import Path
from selectors import EVENT_READ, DefaultSelector
import socket
import struct
import subprocess
import time
from uuid import uuid4


LOOPBACK = '127.0.0.1'
CONTROL = (LOOPBACK, 22222)
RTP = struct.Struct('!BBHII')
MEDIA = {'pcma': (8, 160), 'g729': (18, 20)}
PACKET_INTERVAL_NS = 20_000_000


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


def connect_control(control, process):
    control.connect(CONTROL)
    control.settimeout(0.1)
    for attempt in range(30):
        if process.poll() is not None:
            raise RuntimeError('RTPengine exited before answering ping')
        try:
            command(control, {'command': 'ping'})
            control.settimeout(3)
            return
        except (TimeoutError, ConnectionRefusedError):
            time.sleep(0.1)
    raise RuntimeError('RTPengine failed to answer loopback ping')


def offer_answer(control, dialogue, pcma, g729):
    offer = command(control, {**dialogue, 'command': 'offer', 'sdp': sdp(pcma.getsockname()[1], 8, 'PCMA'),
                              'codec': {'mask': ['PCMA'], 'transcode': ['G729']}})
    answer = command(control, {**dialogue, 'command': 'answer', 'to-tag': 'g729',
                               'sdp': sdp(g729.getsockname()[1], 18, 'G729')})
    return media_relay(answer, 8), media_relay(offer, 18)


def delete_dialogue(control, dialogue):
    command(control, {**dialogue, 'command': 'delete', 'to-tag': 'g729', 'delete delay': 0})


def exercise(process, encoded, pcma_input, packets):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as control, \
         socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as pcma, \
         socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as g729:
        connect_control(control, process)
        for endpoint in (pcma, g729):
            endpoint.bind((LOOPBACK, 0))
            endpoint.settimeout(0.5)

        dialogue = {'call-id': 'luminor-loopback', 'from-tag': 'pcma', 'ICE': 'remove', 'flags': ['trust address']}
        toward_g729, toward_pcma = offer_answer(control, dialogue, pcma, g729)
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
        delete_dialogue(control, dialogue)
    return {'packets_per_direction': packets, 'wall_s': elapsed, 'cpu_s': (after - before) / os.sysconf('SC_CLK_TCK'),
            'payload_sha256': {name: sha256(b''.join(row[0] for row in rows)).hexdigest() for name, rows in received.items()},
            'packet_sha256': {name: [sha256(row[0]).hexdigest() for row in rows] for name, rows in received.items()}}


@dataclass
class MediaCall:
    dialogue: dict
    endpoints: dict
    packets: int
    index: int
    generation: int
    last_received: dict = field(default_factory=dict)
    next_index: int = 0

    @property
    def name(self):
        return self.dialogue['call-id']


def make_call(stack, control, index, generation, packets):
    endpoints = {name: stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) for name in MEDIA}
    for endpoint in endpoints.values():
        endpoint.bind((LOOPBACK, 0))
    dialogue = {'call-id': f'luminor-loopback-{index:02d}', 'from-tag': 'pcma',
                'ICE': 'remove', 'flags': ['trust address']}
    relays = offer_answer(control, dialogue, endpoints['pcma'], endpoints['g729'])
    for endpoint, relay in zip(endpoints.values(), relays, strict=True):
        endpoint.connect(relay)
        endpoint.setblocking(False)
    return MediaCall(dialogue, endpoints, packets, index, generation)


def send_pair(call, corpus, ordinal):
    media_index = call.next_index
    for lane, (name, (payload_type, size)) in enumerate(MEDIA.items()):
        start = (call.index * call.packets + ordinal) * size
        payload = corpus[name][start:start + size]
        ssrc = 441 + 4 * call.index + 2 * call.generation + lane
        packet = RTP.pack(0x80, payload_type, 10000 + media_index, 48000 + media_index * 160, ssrc) + payload
        call.endpoints[name].send(packet)
    call.next_index += 1


def receive_ready(socket_, call, name, received):
    payload_type, size = MEDIA[name]
    while True:
        try:
            packet = socket_.recv(4096)
        except BlockingIOError:
            return
        data, sequence, timestamp = rtp_payload(packet, payload_type, size)
        if len(received) >= call.packets:
            raise RuntimeError(f'{call.name}/{name}: RTP packet beyond the expected phase')
        if name in call.last_received:
            prev_sequence, prev_timestamp = call.last_received[name]
            if (sequence - prev_sequence) & 0xffff != 1 or (timestamp - prev_timestamp) & 0xffffffff != 160:
                raise RuntimeError(f'{call.name}/{name}: RTP discontinuity at ordinal {len(received)}')
        call.last_received[name] = (sequence, timestamp)
        received.append(sha256(data).hexdigest())


def pace_phase(process, calls, corpus, packets):
    received = {call.name: {name: [] for name in MEDIA} for call in calls}
    n = len(calls)
    sent = 0
    send_lateness_ns = 0
    with DefaultSelector() as selector:
        for call in calls:
            for name, endpoint in call.endpoints.items():
                selector.register(endpoint, EVENT_READ, (call, name))
        cpu_before = cpu_ticks(process.pid)
        started = time.monotonic_ns()
        timeout = started + packets * PACKET_INTERVAL_NS + 1_000_000_000
        quiet_until = None
        while True:
            now = time.monotonic_ns()
            if quiet_until is not None and now >= quiet_until:
                break
            if quiet_until is None and now >= timeout:
                counts = {call: {name: len(rows) for name, rows in streams.items()} for call, streams in received.items()}
                raise RuntimeError(f'Incomplete RTP phase: sent {sent} pairs; received {counts}')
            if sent < n * packets:
                ordinal, index = divmod(sent, n)
                due = started + ordinal * PACKET_INTERVAL_NS + index * PACKET_INTERVAL_NS // n
                if now >= due:
                    send_pair(calls[index], corpus, ordinal)
                    send_lateness_ns = max(send_lateness_ns, now - due)
                    sent += 1
            if sent < n * packets:
                ordinal, index = divmod(sent, n)
                wake = started + ordinal * PACKET_INTERVAL_NS + index * PACKET_INTERVAL_NS // n
            else:
                if quiet_until is None and all(len(rows) == packets for streams in received.values() for rows in streams.values()):
                    finished = now
                    cpu_elapsed = (cpu_ticks(process.pid) - cpu_before) / os.sysconf('SC_CLK_TCK')
                    quiet_until = now + 2 * PACKET_INTERVAL_NS
                wake = quiet_until if quiet_until is not None else timeout
            seconds = max(0, min(wake, quiet_until or timeout) - time.monotonic_ns()) / 1_000_000_000
            for event, _ in selector.select(seconds):
                call, name = event.data
                receive_ready(event.fileobj, call, name, received[call.name][name])
    return {'wall_s': (finished - started) / 1_000_000_000, 'cpu_s': cpu_elapsed,
            'max_send_lateness_ms': send_lateness_ns / 1_000_000,
            'packet_sha256': received}


def exercise_multicall(process, encoded, pcma_input, packets, number):
    corpus = {'pcma': pcma_input, 'g729': encoded}
    with ExitStack() as stack:
        control = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
        connect_control(control, process)
        calls = [make_call(stack, control, i, 0, packets) for i in range(number)]
        before = pace_phase(process, calls, corpus, packets)
        original = calls[0]
        delete_dialogue(control, original.dialogue)
        # Keep the old ports bound until the replacement has bound distinct endpoints.
        calls[0] = make_call(stack, control, original.index, 1, packets)
        for endpoint in original.endpoints.values():
            endpoint.close()
        after = pace_phase(process, calls, corpus, packets)
        for call in calls:
            delete_dialogue(control, call.dialogue)
        if before['packet_sha256'][original.name] != after['packet_sha256'][original.name]:
            raise RuntimeError(f'{original.name}: recreated call produced different payloads')
    return {'calls': number, 'packets_per_call_direction_phase': packets, 'recreated_call': original.name,
            'phases': {'before': before, 'after': after}}


def compare_multicall(result, reference):
    for key in ('calls', 'packets_per_call_direction_phase', 'recreated_call', 'pcma_input_sha256', 'g729_input_sha256'):
        if result[key] != reference.get(key):
            raise RuntimeError(f'Reference differs in {key}')
    for phase, output in result['phases'].items():
        expected = reference['phases'][phase]['packet_sha256']
        if output['packet_sha256'].keys() != expected.keys():
            raise RuntimeError(f'Reference has different calls in {phase}')
        for call, streams in output['packet_sha256'].items():
            for name in MEDIA:
                expected_rows = expected[call][name]
                rows = streams[name]
                if len(rows) != len(expected_rows):
                    raise RuntimeError(f'{phase}/{call}/{name}: reference has different packet count')
                for ordinal, (a, b) in enumerate(zip(rows, expected_rows, strict=True)):
                    if a != b:
                        raise RuntimeError(f'{phase}/{call}/{name}: payload differs at ordinal {ordinal}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--rtpengine', type=Path, default=Path('/usr/bin/rtpengine'))
    parser.add_argument('--library-dir', type=Path)
    parser.add_argument('--g729-input', type=Path, required=True, help='trusted packed active speech, 20 bytes per packet')
    parser.add_argument('--pcma-input', type=Path, help='raw 8 kHz A-law, 160 bytes per packet')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--packets', type=int, default=100)
    parser.add_argument('--calls', type=int, default=1,
                        help='1 for the original pilot, or 2–16 paced calls with one delete/recreate')
    parser.add_argument('--reference-report', type=Path,
                        help='compare multicall payload hashes by phase, call, direction and ordinal')
    args = parser.parse_args()
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        parser.error('Run the pilot in an isolated container with only loopback, such as Docker --network none')
    if not 1 <= args.calls <= 16:
        parser.error('Call count must be between 1 and 16')
    if args.reference_report and args.calls == 1:
        parser.error('--reference-report requires multicall pacing')
    reference = args.reference_report.read_bytes() if args.reference_report else None
    total = args.calls * args.packets
    encoded = args.g729_input.read_bytes()
    if not 2 <= args.packets <= 6000 or len(encoded) < 20 * total:
        parser.error('Check packet count per call against the packed speech file')
    encoded = encoded[:20 * total]
    if args.pcma_input:
        pcma_input = args.pcma_input.read_bytes()[:160 * total]
    else:
        pcma_input = bytes((sample + index + 10000 + call) & 255 for call in range(args.calls)
                           for index in range(args.packets) for sample in range(160))
    if len(pcma_input) != 160 * total:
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
            if args.calls == 1:
                result = exercise(proc, encoded, pcma_input, args.packets)
            else:
                result = exercise_multicall(proc, encoded, pcma_input, args.packets, args.calls)
            maps = Path(f'/proc/{proc.pid}/maps').read_text().splitlines()
            paths = {Path(line.split()[-1]) for line in maps if '/libbcg729.so.' in line}
            library, = paths
            if selected and library.parent != selected:
                raise RuntimeError(f'Unexpected loaded bcg729: {library}')
            result.update(library=str(library), library_sha256=sha256(library.read_bytes()).hexdigest(),
                          rtpengine_sha256=sha256(args.rtpengine.read_bytes()).hexdigest(),
                          g729_input_sha256=sha256(encoded).hexdigest(),
                          pcma_input_sha256=sha256(pcma_input).hexdigest(), command=argv)
        finally:
            proc.terminate()
            proc.wait(timeout=10)
    report = args.output / 'report.json'
    if reference is not None:
        result['reference_report_sha256'] = sha256(reference).hexdigest()
        try:
            compare_multicall(result, json.loads(reference))
        except RuntimeError as exc:
            result['reference_exact'] = False
            result['reference_error'] = str(exc)
            report.write_text(json.dumps(result, indent=2), encoding='utf-8')
            raise
        result['reference_exact'] = True
    report.write_text(json.dumps(result, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
