"""Path-local business evidence. Each projection names exactly one effect and decision."""
from dataclasses import dataclass

from .terms import FALSE


@dataclass(frozen=True)
class Projection:
    effect: int
    decision: str
    scope: tuple
    selected: str


@dataclass(frozen=True)
class OperationCertificate:
    host: tuple
    frame: int
    when: tuple
    operation_kind: str
    actor: str
    beneficiary: str
    assets: tuple
    ledger: int | None
    payments: tuple  # None denotes the entry's msg.value
    debit: int | None
    projections: tuple
    evidence: dict

    def record(self, model):
        return dict(host=self.host, frame=self.frame, path_conditions=self.when,
                    operation_kind=self.operation_kind, actor=self.actor, beneficiary=self.beneficiary,
                    payers=['U' if i is None else model.val(model.effects_by_id[i].get('from')) for i in self.payments],
                    assets=self.assets, ledger=self.ledger, supporting_effects=dict(
                        payments=self.payments, debit=self.debit,
                        projections=[vars(p) for p in self.projections]), evidence=self.evidence)


def register(model, anchor, kind, actor, beneficiary, assets, ledger, payments, debit, when, projections, evidence):
    if when == FALSE or not projections:
        return
    entry = model.entry
    certificate = OperationCertificate((entry['host_file'], entry['host'], entry['signature']),
        anchor['f'], when, kind, actor, beneficiary, tuple(assets), ledger, tuple(payments),
        debit, tuple(projections), evidence)
    for p in projections:
        model.exchange_projections.setdefault((p.effect, p.decision), []).append((p, certificate))
