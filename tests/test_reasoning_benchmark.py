"""Benchmark input/exit contracts; no model loading or network access."""
import array
from pathlib import Path
import tempfile
import unittest
import wave

from scripts.p09_reasoning_benchmark import public_pcm, result_code


class ReasoningBenchmarkTests(unittest.TestCase):
    def test_partial_speech_measurement_cannot_exit_success(self):
        report = {'models': [{'status': 'measured', 'speech_contention': {'status': 'unavailable'}}]}
        self.assertEqual(result_code(report, False), 0)
        self.assertEqual(result_code(report, True), 2)
        report['models'][0]['speech_contention']['status'] = 'measured'
        self.assertEqual(result_code(report, True), 0)
        report['models'][0]['status'] = 'failed'
        self.assertEqual(result_code(report, True), 1)

    def test_pcm_input_preserves_duration_and_normalized_mono_samples(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'public.wav'
            with wave.open(str(path), 'wb') as output:
                output.setnchannels(2)
                output.setsampwidth(2)
                output.setframerate(22050)
                output.writeframes(array.array('h', [16384, 16384] * 2205).tobytes())
            pcm = public_pcm(path)
        self.assertEqual(pcm.shape, (1600,))
        self.assertEqual(str(pcm.dtype), 'float32')
        self.assertAlmostEqual(float(pcm.mean()), .5)

    def test_unsupported_pcm_width_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'public.wav'
            with wave.open(str(path), 'wb') as output:
                output.setnchannels(1)
                output.setsampwidth(1)
                output.setframerate(16000)
                output.writeframes(b'\x80' * 100)
            with self.assertRaises(ValueError): public_pcm(path)


if __name__ == '__main__':
    unittest.main()
