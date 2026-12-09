"""Send only the two hash-bound archived payment packets through the tool-free specialist."""
import importlib.util
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "223-order-ir-shared-taint"
spec = importlib.util.spec_from_file_location("archived_order_runner", OLD / "run.py")
runner = importlib.util.module_from_spec(spec)
sys.path.insert(0, str(OLD))
spec.loader.exec_module(runner)
runner.HERE = HERE
if __name__ == "__main__":
    runner.run(HERE, 2)
