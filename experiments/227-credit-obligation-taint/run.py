"""Run the ten frozen archival reviews using the experiment 225 transport."""
from batch import EXP, HERE, load, verify

if __name__ == "__main__":
    verify()
    runner = load(EXP / "223-order-ir-shared-taint/run.py", "credit_review_transport")
    runner.HERE = HERE
    runner.run(HERE, 5)
