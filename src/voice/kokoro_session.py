"""A memory-bounded ONNX Runtime session for Kokoro.

Defaults suit a desktop: one thread per host core (heavily throttled under a
container CPU quota) and an arena that keeps every allocation it ever made.
"""

from typing import Any


class BoundedSession:
    def __init__(self, model_path: str) -> None:
        import onnxruntime as ort

        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        provider = ("CPUExecutionProvider", {"arena_extend_strategy": "kSameAsRequested"})
        self._session = ort.InferenceSession(model_path, options, providers=[provider])
        self._run_options = ort.RunOptions()
        self._run_options.add_run_config_entry("memory.enable_memory_arena_shrinkage", "cpu:0")

    def run(self, output_names: Any, inputs: dict) -> Any:
        return self._session.run(output_names, inputs, self._run_options)

    def __getattr__(self, name: str) -> Any:
        return getattr(self._session, name)
