"""Research-only inference on two already observed candidates. No label or model server access."""
from dataclasses import dataclass
import math
import numpy as np

import release_eval as base
from router2_data import OUT, witnessed
from release_study import features
from adaptive_router import Logistic


@dataclass(frozen=True)
class Decision:
    release: bool
    reason: str
    score: float | None
    calls: int = 2


class WitnessGate:
    """Use the simpler logistic gate in shadow evaluations, with an optional TabPFN veto."""

    def __init__(self,model,cutoff,tabpfn_cutoff=None):
        self.model=model
        self.cutoff=cutoff
        self.tabpfn_cutoff=tabpfn_cutoff

    @classmethod
    def load(cls,both=False):
        selector=base.read(base.RUN/"selector.json")
        if base.digest(selector)!=base.read(base.REPORT/"commitment.json")["selector"]:
            raise ValueError("Selector digest changed")
        seal=base.read(OUT/"seal.json")
        if both and not seal["enabled"]:
            raise ValueError("Intersection disabled during calibration")
        model=Logistic()
        for k in ("mu","sd","w"):
            setattr(model,k,np.array(selector[k]))
        model.b=selector["b"]
        return cls(model,seal["cuts"]["gated_logistic"],seal["cuts"]["gated_tabpfn"] if both else None)

    def decide(self,question,draft,second,tabpfn_score=None):
        if draft.signature is None or second.signature is None:
            return Decision(False,"invalid execution",None)
        if draft.signature!=second.signature:
            return Decision(False,"answers differ",None)
        if not witnessed(draft.signature):
            return Decision(False,"no informative cell",None)
        score=self.model.predict(features(question,draft,second))
        if not math.isfinite(score) or not 0<=score<=1 or not score>=self.cutoff:
            return Decision(False,"logistic gate",score)
        if self.tabpfn_cutoff is not None and (tabpfn_score is None or not 0<=tabpfn_score<=1
                                              or not tabpfn_score>=self.tabpfn_cutoff):
            return Decision(False,"TabPFN gate",score)
        return Decision(True,"return draft",score)


def verify():
    """Replay both public decision paths against their seals without opening grades."""
    from router2 import RUN
    rows,pairs=base.material()
    public=base.inputs(rows,{"evaluate"})
    expected=base.read(RUN/"decisions.json")
    if base.digest(expected)!=base.read(OUT/"seal.json")["decision_hash"]:
        raise ValueError("Decision digest changed")
    pfn=base.read(RUN/"pfn.json")
    if base.digest(pfn)!=base.read(OUT/"seal.json")["pfn_hash"]:
        raise ValueError("TabPFN scores changed")
    gates={"gated_logistic":WitnessGate.load(),"intersection":WitnessGate.load(True)}
    counts={k:0 for k in gates}
    for con,block in base.batches(rows,{"evaluate"}):
        for row in block:
            k=row["task"]
            a,b,_=base.observe(con,public[k],pairs[k])
            for name,gate in gates.items():
                decision=gate.decide(public[k],a,b,pfn["scores"].get(k))
                if decision.release!=expected[k][name]:
                    raise ValueError("Mismatch between live decision and replay")
                counts[name]+=1
    if set(counts.values())!={1169}:
        raise ValueError("Incomplete policy check")
    print("Matched all sealed decisions",counts)


if __name__=="__main__":
    verify()
