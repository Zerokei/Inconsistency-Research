"""Send only this experiment's frozen tool-free batch."""
from batch import BASE, HERE, bind, artifacts
from importlib.util import module_from_spec, spec_from_file_location

if __name__ == "__main__":
    for name, raw in artifacts().items():
        bind((HERE/name).read_bytes() == raw,name)
    spec = spec_from_file_location("archived_bound_runner", BASE/"run.py")
    runner = module_from_spec(spec)
    spec.loader.exec_module(runner)
    runner.HERE = HERE
    runner.run(HERE,5)
