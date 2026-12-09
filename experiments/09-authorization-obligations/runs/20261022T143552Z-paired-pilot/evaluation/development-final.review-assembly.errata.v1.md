# Development assembly correction

v1 assembly did not recognize the `candidate_reviews` key used by the completed taxonomy C second review. Its conservative fallback left 8 actually second-reviewed candidates unresolved. No first/second review or raw detection changed. v2 supports that schema and is the effective development assembly. v1 is preserved as an intermediate accounting artifact and is not used for final metrics or prompt decisions.
