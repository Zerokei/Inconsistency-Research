"""Run experiment 185's pinned corpus driver with the experiment 190 frontend."""
import argparse
import importlib.util
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("front185", HERE.parent / "185-aggregate-address-writes/run.py")
driver = importlib.util.module_from_spec(spec)
spec.loader.exec_module(driver)
driver.HERE = HERE

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["freeze", "verify"])
    driver.run(parser.parse_args().action == "freeze")
