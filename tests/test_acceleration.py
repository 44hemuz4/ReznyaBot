import unittest
from unittest.mock import patch, Mock
from clipbot.acceleration import speech_retry, speech_devices

class AccelerationTests(unittest.TestCase):
    @patch('clipbot.acceleration.get_gpu_info', return_value={'memory_free_mib':'1000'})
    def test_low_memory(self, gpu):
        self.assertEqual(speech_devices('medium'), ['cpu'])
    def test_cpu_preference(self):
        self.assertEqual(speech_devices('medium','cpu'), ['cpu'])
    @patch('clipbot.acceleration.speech_devices', return_value=['cuda','cpu'])
    def test_retry(self, devices):
        attempt=Mock(side_effect=[RuntimeError('CUDA OOM'), ['ok']])
        self.assertEqual(speech_retry('medium','auto',attempt,lambda:None,lambda _:None), ['ok'])
        self.assertEqual([x.args[0] for x in attempt.call_args_list], ['cuda','cpu'])
    @patch('clipbot.acceleration.speech_devices', return_value=['cuda','cpu'])
    def test_no_retry_after_cancel(self, devices):
        check=Mock(side_effect=[None, ValueError('cancel')]); attempt=Mock(side_effect=RuntimeError('CUDA'))
        with self.assertRaisesRegex(ValueError,'cancel'):
            speech_retry('medium','auto',attempt,check,lambda _:None)
        attempt.assert_called_once_with('cuda')
