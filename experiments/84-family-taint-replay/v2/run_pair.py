"""Use the frozen transport for the second arm, including its original credential lookup."""
from pathlib import Path
import sys

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parents[1]/"82-external-identity-taint"))
import run

if __name__=="__main__":
    import os
    os.environ.setdefault("OPENAI_API_KEY", run.api_key())
    run.HERE = here
    run.main()
