import json
import traceback
import unittest
from unittest.mock import patch

from tools import rtpengine_lab as lab


class StubControl:
    def __init__(self, status):
        self.status = status

    def send(self, packet):
        self.cookie, payload = packet.split(b' ', 1)
        self.payload = json.loads(payload)

    def recv(self, _size):
        return self.cookie + b' ' + json.dumps(self.status).encode()


class LifecycleTests(unittest.TestCase):
    def test_delete_requests_fatal_and_immediate(self):
        control = StubControl({'result': 'ok', 'tags': {}})
        dialogue = {'call-id': 'call-0', 'from-tag': 'pcma', 'flags': ['trust address']}
        lab.delete_dialogue(control, dialogue, sensitive=True)
        self.assertEqual(control.payload, {**dialogue, 'command': 'delete', 'to-tag': 'g729',
                                          'delete delay': 0, 'flags': ['trust address', 'fatal']})
        self.assertEqual(dialogue['flags'], ['trust address'])

    def test_delete_rejects_warning_and_unexpected_status(self):
        marker = 'synthetic-secret-marker'
        for status in ({'result': 'ok', 'warning': f'Unknown call-id {marker}'},
                       {'result': 'error', 'error-reason': f'Unknown to-tag {marker}'},
                       {'result': 'pong', 'extra': marker},
                       {'result': [marker]}):
            with self.subTest(result=status['result']):
                with self.assertRaises(RuntimeError) as caught:
                    lab.delete_dialogue(StubControl(status), {}, sensitive=True)
                self.assertNotIn(marker, ''.join(traceback.format_exception(caught.exception)))
        with self.assertRaisesRegex(RuntimeError, 'warning'):
            lab.delete_dialogue(StubControl({'result': 'ok', 'warning': 'Unknown call-id'}), {})

    def test_list_requires_exact_survivors(self):
        control = StubControl({'result': 'ok', 'calls': ['call-2', 'call-1']})
        self.assertEqual(lab.verify_active_calls(control, ['call-1', 'call-2'], sensitive=True), ['call-1', 'call-2'])
        self.assertEqual(control.payload, {'command': 'list', 'limit': 32})
        for calls in (['call-0', 'call-1', 'call-2'], ['call-1'], ['call-1', 'call-1', 'call-2'], 'call-1', None):
            with self.subTest(calls=calls), self.assertRaises(RuntimeError):
                lab.verify_active_calls(StubControl({'result': 'ok', 'calls': calls}),
                                        ['call-1', 'call-2'], sensitive=True)

    def test_recreation_stops_if_ng_still_lists_old_call(self):
        calls = [lab.MediaCall({'call-id': f'call-{i}'}, {}, 2, i, 0) for i in range(2)]
        with patch.object(lab.socket, 'socket'), patch.object(lab, 'connect_control'), \
                patch.object(lab, 'make_call', side_effect=calls) as make, patch.object(lab, 'pace_phase'), \
                patch.object(lab, 'delete_dialogue') as delete, \
                patch.object(lab, 'command', return_value={'calls': ['call-0', 'call-1']}) as command:
            with self.assertRaisesRegex(RuntimeError, 'expected survivors'):
                lab.exercise_multicall(None, b'', b'', 2, 2, srtp=object())
        self.assertEqual(make.call_count, 2)
        self.assertTrue(delete.call_args.kwargs['sensitive'])
        self.assertTrue(command.call_args.kwargs['sensitive'])


class ReferenceTests(unittest.TestCase):
    def setUp(self):
        output = {'packet_sha256': {'call-0': {'pcma': ['pcma'], 'g729': ['g729']}}}
        self.plain = {'calls': 2, 'packets_per_call_direction_phase': 2, 'recreated_call': 'call-0',
                      'pcma_input_sha256': 'pcma-input', 'g729_input_sha256': 'g729-input',
                      'rtpengine_sha256': 'daemon', 'library_sha256': 'library',
                      'phases': {'before': output, 'after': output}}
        self.secure = {**self.plain, 'srtp': {'profile': lab.SDES_PROFILE}}

    def test_rtp_srtp_comparison_requires_same_components(self):
        lab.compare_multicall(self.secure, self.plain)
        for key in ('rtpengine_sha256', 'library_sha256'):
            for value in ('changed', None):
                with self.subTest(key=key, value=value), self.assertRaisesRegex(RuntimeError, key):
                    lab.compare_multicall(self.secure, {**self.plain, key: value})

    def test_cross_library_comparison_remains_valid_within_a_transport(self):
        for report in (self.plain, self.secure):
            lab.compare_multicall({**report, 'library_sha256': 'another-library'}, report)


if __name__ == '__main__':
    unittest.main()
