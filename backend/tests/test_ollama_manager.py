import asyncio
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, AsyncMock
import httpx
from app.models import ollama_manager as manager

class OllamaModelManagerTests(unittest.TestCase):
    def test_model_name_validation(self):
        self.assertEqual(manager.validate_model_name('Qwen2.5:7b'), 'qwen2.5:7b')
        with self.assertRaises(ValueError):
            manager.validate_model_name('../bad-model')

    def test_rejects_non_gguf_file(self):
        async def run():
            with tempfile.TemporaryDirectory() as folder:
                source = Path(folder) / 'model.bin'
                source.write_bytes(b'test')
                with self.assertRaisesRegex(ValueError, 'gguf'):
                    await manager.import_gguf(source, 'test-model')
        asyncio.run(run())

    def test_lists_installed_models(self):
        def handler(request):
            return httpx.Response(200, json={'models':[{'name':'qwen2.5:7b','size':123,'digest':'abc'}]})
        transport = httpx.MockTransport(handler)
        original = httpx.AsyncClient
        def factory(**kwargs):
            return original(transport=transport, **kwargs)
        async def run():
            with patch('app.models.ollama_manager.httpx.AsyncClient', side_effect=factory):
                result = await manager.list_installed_models()
            self.assertEqual(result[0]['name'], 'qwen2.5:7b')
            self.assertEqual(result[0]['size'], 123)
        asyncio.run(run())

    def test_pull_records_streamed_progress(self):
        def handler(request):
            return httpx.Response(200, content=b'{"status":"pulling","completed":50,"total":100}\n{"status":"pulling","completed":75,"total":100}\n{"status":"success"}\n')
        transport = httpx.MockTransport(handler)
        original = httpx.AsyncClient
        def factory(**kwargs):
            return original(transport=transport, **kwargs)
        async def run():
            with patch('app.models.ollama_manager.httpx.AsyncClient', side_effect=factory):
                operation_id = await manager.start_pull('qwen2.5:7b')
                await manager._TASKS[operation_id]
            state = manager.get_operation(operation_id)
            self.assertEqual(state['status'], 'completed')
            self.assertEqual(state['completed'], 75)
            self.assertEqual(state['total'], 100)
        asyncio.run(run())

    def test_import_copies_gguf_and_registers_model(self):
        async def run():
            with tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                source = root / 'source.gguf'
                source.write_bytes(b'gguf test bytes')
                with patch.object(manager, 'IMPORT_DIR', root / 'managed'):
                    fake_process = AsyncMock()
                    fake_process.communicate = AsyncMock(return_value=(b'', None))
                    fake_process.returncode = 0
                    with patch('app.models.ollama_manager.asyncio.create_subprocess_exec', new=AsyncMock(return_value=fake_process)):
                        operation_id = await manager.import_gguf(source, 'imported-model')
                        await manager._TASKS[operation_id]
                    state = manager.get_operation(operation_id)
                    self.assertEqual(state['status'], 'completed')
                    self.assertTrue(source.exists())
                    self.assertEqual(len(list((root / 'managed').glob('*.gguf'))), 1)
        asyncio.run(run())

if __name__ == '__main__':
    unittest.main()
