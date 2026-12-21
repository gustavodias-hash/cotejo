import unittest
from unittest.mock import Mock

from core.activity_log import LogLevel
from core.batch_engine import BatchEngine
from core.models import Item
from operations.context import OperationCancelledError, OperationContext
from tests.support import RecordedLog


class FatalError(Exception):
    pass


class StopError(Exception):
    pass


class BatchEngineTests(unittest.TestCase):
    def setUp(self):
        self.resource = Mock()
        self.processor = Mock()
        self.log = RecordedLog()
        self.progress = Mock()
        self.engine = BatchEngine(
            self.resource,
            self.processor,
            self.log,
            self.progress,
            cancel_exceptions=(StopError,),
            fatal_exceptions=(FatalError,),
        )
        self.items = [Item(line=line, sku=str(line)) for line in range(1, 5)]

    def test_processes_everything_in_order_and_closes(self):
        self.engine.run(self.items)
        calls = [call.args[0] for call in self.processor.process.call_args_list]
        self.assertEqual(calls, self.items)
        self.assertEqual(
            [call.args[0] for call in self.progress.call_args_list], [25, 50, 75, 100]
        )
        self.resource.start.assert_called_once_with()
        self.resource.close.assert_called_once_with()
        self.assertIn("Lote concluído: 4 itens.", self.log.text)

    def test_empty_list_does_not_open_the_resource(self):
        self.engine.run([])
        self.resource.start.assert_not_called()
        self.assertEqual(len(self.log.messages(LogLevel.WARNING)), 1)

    def test_stop_between_items_keeps_what_is_done(self):
        self.processor.process.side_effect = lambda item: (
            self.engine.stop() if item.line == 2 else None
        )
        self.engine.run(self.items)
        self.assertEqual(self.engine.processed, 2)
        self.assertIn("Lote interrompido: 2 de 4 itens.", self.log.text)
        self.resource.close.assert_called_once_with()

    def test_stop_before_the_start(self):
        self.engine.stop()
        self.engine.run(self.items)
        self.resource.start.assert_not_called()
        self.processor.process.assert_not_called()

    def test_cancel_exception_ends_quietly(self):
        self.processor.process.side_effect = [None, StopError()]
        self.engine.run(self.items)
        self.assertTrue(self.engine.stop_requested)
        self.assertEqual(self.engine.processed, 1)

    def test_fatal_exception_reaches_the_caller_after_closing(self):
        self.processor.process.side_effect = FatalError
        with self.assertRaises(FatalError):
            self.engine.run(self.items)
        self.resource.close.assert_called_once_with()

    def test_unexpected_failure_skips_one_item_without_details(self):
        self.processor.process.side_effect = [None, ValueError("secret"), None, None]
        self.engine.run(self.items)
        self.assertEqual(self.engine.processed, 4)
        self.assertEqual(
            self.log.messages(LogLevel.ERROR),
            ["Linha 2: item não processado por falha interna."],
        )


class OperationContextTests(unittest.TestCase):
    def test_cancel_reaches_the_engine_in_any_order(self):
        for cancel_first in (True, False):
            with self.subTest(cancel_first=cancel_first):
                context, engine = OperationContext(Mock()), Mock()
                steps = [context.cancel, lambda: context.install_engine(engine)]
                for step in steps if cancel_first else reversed(steps):
                    step()
                engine.stop.assert_called_once_with()
                with self.assertRaises(OperationCancelledError):
                    context.check_cancelled()

    def test_progress_stays_between_0_and_100(self):
        emit = Mock()
        context = OperationContext(emit)
        for value in (-5, 40.7, 180):
            context.progress(value)
        self.assertEqual([call.args[1] for call in emit.call_args_list], [0, 40, 100])


if __name__ == "__main__":
    unittest.main()
