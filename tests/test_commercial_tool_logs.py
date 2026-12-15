"""Execute production logging boundaries without paid providers or user files.

These narrow tests cover emitted records, not complete tool executions.
Reintroducing exception text, user text, model names or traceback must fail.
"""
import ast
import logging
from pathlib import Path
import unittest


class ToolLogTests(unittest.TestCase):
    def check_records(self, operations, expected_count, source_name='elo_tools.py'):
        source = Path(__file__).resolve().parents[1] / source_name
        tree = ast.parse(source.read_text(encoding='utf-8'))
        statements = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Expr) or not isinstance(node.value, ast.Call):
                continue
            call = node.value
            if not isinstance(call.func, ast.Attribute) or not isinstance(call.func.value, ast.Name):
                continue
            if call.func.value.id != 'logger' or not call.args:
                continue
            message = call.args[0]
            if isinstance(message, ast.Constant) and isinstance(message.value, str):
                if any(operation in message.value for operation in operations):
                    statements.append(node)
        self.assertEqual(len(statements), expected_count, 'Logging boundary missing')
        secret = 'PRIVATE_TEST_SENTINEL'
        failure = ValueError(secret)
        logger = logging.getLogger('commercial-tool-log-test')
        logger.setLevel(logging.DEBUG)
        namespace = dict(logger=logger, exc=failure, ex=failure, config_exc=failure,
                         headline=secret, clean_reason=secret, m=secret)
        with self.assertLogs(logger, level='DEBUG') as captured:
            try:
                raise failure
            except ValueError:
                # Preserve a live exception context: logger.exception would leak it.
                module = ast.Module(body=statements, type_ignores=[])
                exec(compile(module, str(source), 'exec'), namespace)
        self.assertEqual(len(captured.records), expected_count)
        for record in captured.records:
            self.assertFalse(secret in record.getMessage(), 'Private value leaked into log')
            self.assertIsNone(record.exc_info, 'Traceback leaked into log')
            self.assertIsNone(record.stack_info, 'Stack leaked into log')
            self.assertTrue(record.getMessage().strip(), 'Diagnostic event was lost')

    def test_documents_and_screen_do_not_log_exception_payloads(self):
        self.check_records(['create_document', 'computer_screenshot', 'computer_crop'], 4)

    def test_search_and_news_do_not_log_private_queries_or_errors(self):
        operations = ['image_search', 'news_engine']
        self.check_records(operations, 2)
        self.check_records(operations, 1, 'elo_search_tools.py')

    def test_image_generation_does_not_log_provider_payload_or_model_input(self):
        self.check_records(['generate_image'], 3)

    def test_sports_projection_does_not_log_exception_traceback(self):
        self.check_records(['placar ESPN'], 1)

    def test_conversation_rejections_do_not_log_user_speech(self):
        self.check_records(['end_conversation'], 2)
