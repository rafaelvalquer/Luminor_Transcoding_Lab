"""Exercise PCMA/G.729 calls on an isolated userspace RTPengine daemon."""

import argparse
from base64 import b64decode, b64encode
from binascii import Error as Base64Error
from contextlib import ExitStack
from dataclasses import dataclass, field
from hashlib import sha256
from heapq import heappop, heappush
import json
import os
from pathlib import Path
from random import Random
import re
from secrets import token_bytes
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
SOURCE = {'pcma': 'g729', 'g729': 'pcma'}
PACKET_INTERVAL_NS = 20_000_000
DEFAULT_PACING = {'stagger_ns': PACKET_INTERVAL_NS, 'jitter_ns': 0, 'jitter_seed': 174}
SDES_SUITE = 'AES_CM_128_HMAC_SHA1_80'
SDES_KEY_LEN = 30  # 16-byte master key followed by a 14-byte master salt
SDES_TAG_LEN = 10
SDES_PROFILE = 'RTP/SAVP'
SDES_LIBRARY_VERSION = '0.12.0'
SDES_CRYPTO = re.compile(rf'a=crypto:([1-9][0-9]{{0,8}}) {SDES_SUITE} inline:([A-Za-z0-9+/]{{40}})')


def command(control, payload, sensitive=False):
    name = payload['command']
    cookie = uuid4().hex.encode()
    control.send(cookie + b' ' + json.dumps(payload).encode())
    response = control.recv(65536)
    echoed, _, result = response.partition(b' ')
    if echoed != cookie:
        raise RuntimeError('Mismatched RTPengine control response')
    try:
        status = json.loads(result)
    except ValueError:
        if sensitive:
            raise RuntimeError('Invalid RTPengine SDES response') from None
        raise
    expected = 'pong' if name == 'ping' else 'ok'
    if not isinstance(status, dict) or status.get('result') != expected:
        if sensitive:
            raise RuntimeError(f'RTPengine rejected the SDES {name}')
        raise RuntimeError(f'RTPengine rejected {name}: {status}')
    if 'warning' in status and (sensitive or name in {'delete', 'list'}):
        raise RuntimeError(f'RTPengine returned a warning for {name}')
    return status


def sdp(port, payload, codec, key=None, tag=1):
    profile = SDES_PROFILE if key is not None else 'RTP/AVP'
    lines = ['v=0', f'o=lab 1 1 IN IP4 {LOOPBACK}', 's=Luminor', f'c=IN IP4 {LOOPBACK}', 't=0 0',
             f'm=audio {port} {profile} {payload}', f'a=rtpmap:{payload} {codec}/8000', 'a=ptime:20']
    if payload == 18:
        lines.append('a=fmtp:18 annexb=no')
    if key is not None:
        lines.append(f'a=crypto:{tag} {SDES_SUITE} inline:{b64encode(key).decode("ascii")}')
    return '\r\n'.join(lines) + '\r\n'


def media_relay(lines, payload, profile):
    connections = [line for line in lines if line.startswith('c=')]
    if not connections or any(line != f'c=IN IP4 {LOOPBACK}' for line in connections):
        raise RuntimeError('RTPengine did not advertise an isolated media address')
    media = [line.split() for line in lines if line.startswith('m=')]
    if (len(media) != 1 or len(media[0]) < 4 or media[0][0] != 'm=audio'
            or not media[0][1].isascii() or not media[0][1].isdecimal()):
        raise RuntimeError('Expected a single RTPengine audio media description')
    _, port, offered_profile, *types = media[0]
    if offered_profile != profile or str(payload) not in types or not 30000 <= int(port) <= 30100:
        raise RuntimeError(f'Unexpected {profile} media relay for payload {payload}')
    return LOOPBACK, int(port)


def sdes_parameters(lines, expected_tag=None):
    crypto = [line for line in lines if line.startswith('a=crypto:')]
    if any(line.startswith(('a=fingerprint:', 'a=setup:')) for line in lines):
        raise RuntimeError('Unexpected DTLS attributes in RTPengine SDES response')
    match = SDES_CRYPTO.fullmatch(crypto[0]) if len(crypto) == 1 else None
    if match is None:
        raise RuntimeError(f'Expected one {SDES_SUITE} inline key with no SDES session parameters')
    tag = int(match[1])
    if expected_tag is not None and tag != expected_tag:
        raise RuntimeError('RTPengine SDES answer did not accept the offered crypto tag')
    try:
        key = b64decode(match[2], validate=True)
    except Base64Error:
        raise RuntimeError('Invalid RTPengine SDES key encoding') from None
    if len(key) != SDES_KEY_LEN:
        raise RuntimeError('Invalid RTPengine SDES key length')
    return tag, key


class SrtpAuthenticationError(RuntimeError):
    """A packet failed SRTP verification, including libSRTP replay checks."""


class SrtpLeg:
    def __init__(self, binding, send_key, receive_key):
        policy = binding.Policy
        profile = policy.SRTP_PROFILE_AES128_CM_SHA1_80
        self.send = binding.Session(policy(key=send_key, ssrc_type=policy.SSRC_ANY_OUTBOUND, srtp_profile=profile))
        self.receive = binding.Session(policy(key=receive_key, ssrc_type=policy.SSRC_ANY_INBOUND, srtp_profile=profile))
        self.error = binding.Error

    def protect(self, packet):
        return self.send.protect(packet)

    def unprotect(self, packet, payload_size):
        if len(packet) != RTP.size + payload_size + SDES_TAG_LEN:
            raise SrtpAuthenticationError('Unexpected SRTP datagram length')
        try:
            return self.receive.unprotect(packet)
        except self.error:
            raise SrtpAuthenticationError('SRTP authentication or replay check failed') from None


def rtp_payload(packet, expected_type, expected_size):
    flags, payload, sequence, timestamp, _ = RTP.unpack_from(packet)
    data = packet[RTP.size:]
    if flags != 0x80 or payload & 0x7f != expected_type or len(data) != expected_size:
        raise RuntimeError(f'Unexpected RTP header or payload size: {flags:x} {payload:x} {len(data)}')
    return data, sequence, timestamp


def cpu_ticks(pid):
    fields = Path(f'/proc/{pid}/stat').read_text().rpartition(') ')[2].split()
    return int(fields[11]) + int(fields[12])


def connect_control(control, process, sensitive=False):
    control.connect(CONTROL)
    control.settimeout(0.1)
    for attempt in range(30):
        if process.poll() is not None:
            raise RuntimeError('RTPengine exited before answering ping')
        try:
            command(control, {'command': 'ping'}, sensitive=sensitive)
            control.settimeout(3)
            return
        except (TimeoutError, ConnectionRefusedError):
            time.sleep(0.1)
    raise RuntimeError('RTPengine failed to answer loopback ping')


def offer_answer(control, dialogue, pcma, g729, srtp=None):
    secure = srtp is not None
    profile = SDES_PROFILE if secure else 'RTP/AVP'
    options = {'transport protocol': profile, 'DTLS': 'off', 'SDES': [f'only-{SDES_SUITE}']} if secure else {}
    pcma_key = token_bytes(SDES_KEY_LEN) if secure else None
    g729_key = token_bytes(SDES_KEY_LEN) if secure else None
    offer = command(control, {**dialogue, **options, 'command': 'offer',
                              'sdp': sdp(pcma.getsockname()[1], 8, 'PCMA', pcma_key),
                              'codec': {'mask': ['PCMA'], 'transcode': ['G729']}}, sensitive=secure)
    offer_lines = offer['sdp'].splitlines()
    toward_pcma = media_relay(offer_lines, 18, profile)
    tag, g729_receive_key = sdes_parameters(offer_lines) if secure else (1, None)
    answer = command(control, {**dialogue, **options, 'command': 'answer', 'to-tag': 'g729',
                               'sdp': sdp(g729.getsockname()[1], 18, 'G729', g729_key, tag)}, sensitive=secure)
    answer_lines = answer['sdp'].splitlines()
    toward_g729 = media_relay(answer_lines, 8, profile)
    security = {}
    if secure:
        _, pcma_receive_key = sdes_parameters(answer_lines, expected_tag=1)
        if pcma_key == pcma_receive_key or g729_key == g729_receive_key:
            raise RuntimeError('RTPengine reflected an outbound SRTP key on the same leg')
        security = {'pcma': SrtpLeg(srtp, pcma_key, pcma_receive_key),
                    'g729': SrtpLeg(srtp, g729_key, g729_receive_key)}
    return (toward_g729, toward_pcma), security


def delete_dialogue(control, dialogue, sensitive=False):
    flags = [*dialogue.get('flags', []), 'fatal']
    command(control, {**dialogue, 'command': 'delete', 'to-tag': 'g729', 'delete delay': 0, 'flags': flags},
            sensitive=sensitive)


def verify_active_calls(control, expected, sensitive=False):
    # This dedicated daemon has at most 16 calls. The limit leaves room to detect extras.
    result = command(control, {'command': 'list', 'limit': 32}, sensitive=sensitive)
    calls = result.get('calls')
    if not isinstance(calls, list) or any(not isinstance(call, str) for call in calls):
        raise RuntimeError('Invalid RTPengine active-call list')
    active = sorted(calls)
    if active != sorted(expected):
        raise RuntimeError('RTPengine active calls differ from expected survivors after delete')
    return active


def exercise(process, encoded, pcma_input, packets, srtp=None):
    sensitive = srtp is not None
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as control, \
         socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as pcma, \
         socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as g729:
        connect_control(control, process, sensitive=sensitive)
        for endpoint in (pcma, g729):
            endpoint.bind((LOOPBACK, 0))
            endpoint.settimeout(0.5)

        dialogue = {'call-id': 'luminor-loopback', 'from-tag': 'pcma', 'ICE': 'remove', 'flags': ['trust address']}
        (toward_g729, toward_pcma), security = offer_answer(control, dialogue, pcma, g729, srtp)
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
            pcma_packet = RTP.pack(0x80, 8, sequence, timestamp, 441) + payload
            g729_packet = RTP.pack(0x80, 18, sequence, timestamp, 442) + encoded[20 * index:20 * (index + 1)]
            pcma.sendto(security['pcma'].protect(pcma_packet) if security else pcma_packet, toward_g729)
            g729.sendto(security['g729'].protect(g729_packet) if security else g729_packet, toward_pcma)
            for name, endpoint in (('pcma', pcma), ('g729', g729)):
                payload_type, size = MEDIA[name]
                packet = endpoint.recv(4096)
                if security:
                    packet = security[name].unprotect(packet, size)
                received[name].append(rtp_payload(packet, payload_type, size))
        after = cpu_ticks(process.pid)
        elapsed = time.monotonic() - started

        for name, rows in received.items():
            for (_, seq_a, ts_a), (_, seq_b, ts_b) in zip(rows, rows[1:]):
                if (seq_b - seq_a) & 0xffff != 1 or (ts_b - ts_a) & 0xffffffff != 160:
                    raise RuntimeError(f'{name}: RTP discontinuity {seq_a}/{ts_a} to {seq_b}/{ts_b}')
        delete_dialogue(control, dialogue, sensitive=sensitive)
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
    next_header: dict = field(default_factory=dict)
    next_index: int = 0
    security: dict = field(default_factory=dict, repr=False)

    @property
    def name(self):
        return self.dialogue['call-id']


def make_call(stack, control, index, generation, packets, srtp=None):
    endpoints = {name: stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM)) for name in MEDIA}
    for endpoint in endpoints.values():
        endpoint.bind((LOOPBACK, 0))
    dialogue = {'call-id': f'luminor-loopback-{index:02d}', 'from-tag': 'pcma',
                'ICE': 'remove', 'flags': ['trust address']}
    relays, security = offer_answer(control, dialogue, endpoints['pcma'], endpoints['g729'], srtp)
    for endpoint, relay in zip(endpoints.values(), relays, strict=True):
        endpoint.connect(relay)
        endpoint.setblocking(False)
    return MediaCall(dialogue, endpoints, packets, index, generation, security=security)


def send_pair(call, corpus, ordinal, traces):
    media_index = call.next_index
    for lane, (name, (payload_type, size)) in enumerate(MEDIA.items()):
        start = (call.index * call.packets + ordinal) * size
        payload = corpus[name][start:start + size]
        ssrc = 441 + 4 * call.index + 2 * call.generation + lane
        sequence = (10000 + media_index) & 0xffff
        timestamp = (48000 + media_index * 160) & 0xffffffff
        packet = RTP.pack(0x80, payload_type, sequence, timestamp, ssrc) + payload
        if call.security:
            packet = call.security[name].protect(packet)
        if traces is not None:
            traces[SOURCE[name]][ordinal] = time.monotonic_ns()
        call.endpoints[name].send(packet)
    call.next_index += 1


@dataclass
class PhaseStream:
    hashes: list
    anchor: tuple | None
    arrivals: list | None
    unique: int = 0
    duplicates: int = 0
    reordered: int = 0
    unexpected: int = 0
    authentication_failures: int = 0
    highest: int = -1

    def counts(self, secure):
        counts = {'received': self.unique, 'missing': len(self.hashes) - self.unique,
                  'duplicates': self.duplicates, 'reordered': self.reordered, 'unexpected': self.unexpected}
        if secure:
            counts['authentication_failures'] = self.authentication_failures
        return counts


def receive_ready(socket_, name, stream, security=None):
    payload_type, size = MEDIA[name]
    while True:
        try:
            packet = socket_.recv(4096)
        except BlockingIOError:
            return
        arrival = time.monotonic_ns() if stream.arrivals is not None else None
        try:
            if security is not None:
                packet = security.unprotect(packet, size)
            data, sequence, timestamp = rtp_payload(packet, payload_type, size)
        except SrtpAuthenticationError:
            stream.authentication_failures += 1
            continue
        except (RuntimeError, struct.error):
            stream.unexpected += 1
            continue
        # The daemon can select the initial RTP header. Continuing streams
        # already have an anchor derived from the preceding phase.
        if stream.anchor is None:
            stream.anchor = sequence, timestamp
        base_sequence, base_timestamp = stream.anchor
        ordinal = (sequence - base_sequence) & 0xffff
        if ordinal >= len(stream.hashes) or (timestamp - base_timestamp) & 0xffffffff != ordinal * 160:
            stream.unexpected += 1
            continue
        if stream.hashes[ordinal] is not None:
            stream.duplicates += 1
            continue
        if ordinal < stream.highest:
            stream.reordered += 1
        stream.highest = max(stream.highest, ordinal)
        stream.hashes[ordinal] = sha256(data).hexdigest()
        stream.unique += 1
        if stream.arrivals is not None:
            stream.arrivals[ordinal] = arrival


def pace_phase(process, calls, corpus, packets, pacing, record_timestamps):
    streams = {call.name: {name: PhaseStream([None] * packets, call.next_header.get(name),
                                            [None] * packets if record_timestamps else None)
                           for name in MEDIA} for call in calls}
    sends = ({call.name: {name: [None] * packets for name in MEDIA} for call in calls}
             if record_timestamps else {})
    rng = Random(pacing['jitter_seed'])
    stagger = pacing['stagger_ns']
    jitter = pacing['jitter_ns']

    def due_offset(index, ordinal):
        delay = rng.randrange(jitter + 1) if jitter else 0
        return ordinal * PACKET_INTERVAL_NS + index * stagger // len(calls) + delay

    pending = [(due_offset(call.index, 0), call.index, 0) for call in calls]
    pending.sort()
    sent = 0
    send_lateness_ns = 0
    with DefaultSelector() as selector:
        for call in calls:
            for name, endpoint in call.endpoints.items():
                selector.register(endpoint, EVENT_READ, (call, name))
        cpu_before = cpu_ticks(process.pid)
        started = time.monotonic_ns()
        timeout = started + packets * PACKET_INTERVAL_NS + stagger + jitter + 1_000_000_000
        quiet_until = None
        while True:
            now = time.monotonic_ns()
            if quiet_until is not None and now >= quiet_until:
                break
            if quiet_until is None and now >= timeout:
                finished = now
                cpu_elapsed = (cpu_ticks(process.pid) - cpu_before) / os.sysconf('SC_CLK_TCK')
                break
            if pending:
                offset, index, ordinal = pending[0]
                due = started + offset
                if now >= due:
                    heappop(pending)
                    send_pair(calls[index], corpus, ordinal, sends.get(calls[index].name))
                    send_lateness_ns = max(send_lateness_ns, now - due)
                    sent += 1
                    if ordinal + 1 < packets:
                        heappush(pending, (due_offset(index, ordinal + 1), index, ordinal + 1))
            if pending:
                wake = started + pending[0][0]
            else:
                if quiet_until is None and all(stream.unique == packets for lanes in streams.values() for stream in lanes.values()):
                    finished = now
                    cpu_elapsed = (cpu_ticks(process.pid) - cpu_before) / os.sysconf('SC_CLK_TCK')
                    quiet_until = now + 2 * PACKET_INTERVAL_NS
                wake = quiet_until if quiet_until is not None else timeout
            seconds = max(0, min(wake, quiet_until or timeout) - time.monotonic_ns()) / 1_000_000_000
            for event, _ in selector.select(seconds):
                call, name = event.data
                receive_ready(event.fileobj, name, streams[call.name][name], call.security.get(name))
    for call in calls:
        for name, stream in streams[call.name].items():
            if stream.anchor is not None:
                sequence, timestamp = stream.anchor
                call.next_header[name] = ((sequence + packets) & 0xffff, (timestamp + packets * 160) & 0xffffffff)
    counts = {call.name: {name: stream.counts(bool(call.security)) for name, stream in streams[call.name].items()}
              for call in calls}
    phase = {'wall_s': (finished - started) / 1_000_000_000, 'cpu_s': cpu_elapsed,
             'max_send_lateness_ms': send_lateness_ns / 1_000_000, 'sent_pairs': sent, 'rtp_counts': counts,
             'rtp_exact': sent == len(calls) * packets and all(
                 value == 0 for lanes in counts.values() for row in lanes.values()
                 for key, value in row.items() if key != 'received'),
             'packet_sha256': {call: {name: stream.hashes for name, stream in lanes.items()}
                               for call, lanes in streams.items()}}
    if record_timestamps:
        phase['timing_ns'] = {call: {name: stream_timing(started, sends[call][name], stream.arrivals,
                                                        phase['rtp_exact'])
                                     for name, stream in lanes.items()} for call, lanes in streams.items()}
    return phase


def stream_timing(started, sends, arrivals, complete):
    # Offsets on incomplete phases may use a shifted receive anchor.
    return {'send_offset': [sent - started if sent is not None else None for sent in sends],
            'receive_offset': [arrival - started if arrival is not None else None for arrival in arrivals],
            'latency': [arrival - sent for sent, arrival in zip(sends, arrivals, strict=True)] if complete else None}


def exercise_multicall(process, encoded, pcma_input, packets, number, pacing=DEFAULT_PACING, record_timestamps=False,
                       srtp=None):
    corpus = {'pcma': pcma_input, 'g729': encoded}
    sensitive = srtp is not None
    with ExitStack() as stack:
        control = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
        connect_control(control, process, sensitive=sensitive)
        calls = [make_call(stack, control, i, 0, packets, srtp) for i in range(number)]
        before = pace_phase(process, calls, corpus, packets, pacing, record_timestamps)
        original = calls[0]
        delete_dialogue(control, original.dialogue, sensitive=sensitive)
        survivors = verify_active_calls(control, [call.name for call in calls[1:]], sensitive=sensitive)
        # Keep the old ports bound until the replacement has bound distinct endpoints.
        calls[0] = make_call(stack, control, original.index, 1, packets, srtp)
        for endpoint in original.endpoints.values():
            endpoint.close()
        original.security.clear()
        after = pace_phase(process, calls, corpus, packets, pacing, record_timestamps)
        for call in calls:
            delete_dialogue(control, call.dialogue, sensitive=sensitive)
        reset_exact = (before['rtp_exact'] and after['rtp_exact']
                       and before['packet_sha256'][original.name] == after['packet_sha256'][original.name])
    return {'calls': number, 'packets_per_call_direction_phase': packets, 'recreated_call': original.name,
            'active_calls_before_recreation': survivors,
            'pacing': pacing, 'recreation_exact': reset_exact, 'phases': {'before': before, 'after': after}}


def compare_multicall(result, reference):
    for key in ('calls', 'packets_per_call_direction_phase', 'recreated_call', 'pcma_input_sha256', 'g729_input_sha256'):
        if result[key] != reference.get(key):
            raise RuntimeError(f'Reference differs in {key}')
    if result.get('pacing', DEFAULT_PACING) != reference.get('pacing', DEFAULT_PACING):
        raise RuntimeError('Reference differs in pacing')
    if ('srtp' in result) != ('srtp' in reference):
        for component in ('rtpengine_sha256', 'library_sha256'):
            if not result.get(component) or result[component] != reference.get(component):
                raise RuntimeError(f'RTP/SRTP comparison requires matching {component}')
    if not result.get('recreation_exact', True) or not reference.get('recreation_exact', True):
        raise RuntimeError('Reference comparison requires two complete RTP phases with exact recreation')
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
    parser.add_argument('--packets', type=int, default=100,
                        help='packets per call, direction and phase (up to 30000 with multicall pacing)')
    parser.add_argument('--calls', type=int, default=1,
                        help='1 for the original pilot, or 2–16 paced calls with one delete/recreate')
    parser.add_argument('--reference-report', type=Path,
                        help='compare multicall payload hashes by phase, call, direction and ordinal')
    parser.add_argument('--srtp', action='store_true',
                        help=f'authenticate and encrypt both legs using SDES {SDES_SUITE}')
    parser.add_argument('--record-timestamps', action='store_true',
                        help='record per-ordinal monotonic send/receive offsets and loopback latency')
    parser.add_argument('--stagger-ms', type=int, default=20, help='multicall stagger window, 0–20 ms')
    parser.add_argument('--jitter-ms', type=int, default=0, help='add a seeded 0–N ms delay, N in 0–19')
    parser.add_argument('--jitter-seed', type=int, default=174, help='seed for the multicall scheduling delay')
    args = parser.parse_args()
    if {name for _, name in socket.if_nameindex()} != {'lo'}:
        parser.error('Run the pilot in an isolated container with only loopback, such as Docker --network none')
    if not 1 <= args.calls <= 16:
        parser.error('Call count must be between 1 and 16')
    if not 0 <= args.stagger_ms <= 20 or not 0 <= args.jitter_ms <= 19:
        parser.error('Stagger must be 0–20 ms and jitter must be 0–19 ms')
    pacing = {'stagger_ns': args.stagger_ms * 1_000_000, 'jitter_ns': args.jitter_ms * 1_000_000,
              'jitter_seed': args.jitter_seed if args.jitter_ms else DEFAULT_PACING['jitter_seed']}
    if args.calls == 1 and (args.reference_report or args.record_timestamps or pacing != DEFAULT_PACING):
        parser.error('Reference, timing, stagger and jitter options require multicall pacing')
    srtp = None
    if args.srtp:
        try:
            import pylibsrtp as srtp
        except ImportError:
            parser.error('Use the SRTP laboratory Docker image with python3-pylibsrtp=0.12.0-1')
        if srtp.__version__ != SDES_LIBRARY_VERSION:
            parser.error(f'SRTP requires pylibsrtp {SDES_LIBRARY_VERSION}')
        import resource
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    reference = args.reference_report.read_bytes() if args.reference_report else None
    total = args.calls * args.packets
    encoded = args.g729_input.read_bytes()
    packet_limit = 6000 if args.calls == 1 else 30000
    if not 2 <= args.packets <= packet_limit or len(encoded) < 20 * total:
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
    with ExitStack() as stack:
        # The daemon may log NG messages verbatim. Never retain its output in SDES mode.
        log = subprocess.DEVNULL if srtp is not None else stack.enter_context((args.output / 'daemon.log').open('wb'))
        proc = subprocess.Popen(argv, env=env, stdout=log, stderr=subprocess.STDOUT)
        try:
            if args.calls == 1:
                result = exercise(proc, encoded, pcma_input, args.packets, srtp)
            else:
                result = exercise_multicall(proc, encoded, pcma_input, args.packets, args.calls,
                                            pacing, args.record_timestamps, srtp)
            maps = Path(f'/proc/{proc.pid}/maps').read_text().splitlines()
            paths = {Path(line.split()[-1]) for line in maps if '/libbcg729.so.' in line}
            library, = paths
            if selected and library.parent != selected:
                raise RuntimeError(f'Unexpected loaded bcg729: {library}')
            result.update(library=str(library), library_sha256=sha256(library.read_bytes()).hexdigest(),
                          rtpengine_sha256=sha256(args.rtpengine.read_bytes()).hexdigest(),
                          g729_input_sha256=sha256(encoded).hexdigest(),
                          pcma_input_sha256=sha256(pcma_input).hexdigest(), command=argv)
            if srtp is not None:
                result['srtp'] = {'profile': SDES_PROFILE, 'suite': SDES_SUITE, 'pylibsrtp': SDES_LIBRARY_VERSION,
                                  'daemon_log': 'discarded', 'payload_hashes': 'authenticated and decrypted'}
        finally:
            proc.terminate()
            proc.wait(timeout=10)
    report = args.output / 'report.json'
    failure = None
    if reference is not None:
        result['reference_report_sha256'] = sha256(reference).hexdigest()
        try:
            compare_multicall(result, json.loads(reference))
        except RuntimeError as exc:
            result['reference_exact'] = False
            result['reference_error'] = str(exc)
            failure = exc
        else:
            result['reference_exact'] = True
    elif args.calls > 1 and not result['recreation_exact']:
        failure = RuntimeError(f'Incomplete RTP phases or payload mismatch after recreation; see {report}')
    with report.open('w', encoding='utf-8') as output:
        json.dump(result, output, indent=2)
    if failure is not None:
        raise failure


if __name__ == '__main__':
    main()
