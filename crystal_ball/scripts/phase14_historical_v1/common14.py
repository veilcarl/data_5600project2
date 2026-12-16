"""Phase 14B settings. Only predictor or metadata inputs are opened here."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

CB=Path(__file__).resolve().parents[2]
ROOT=CB.parent
PH5=CB/"scripts/phase5"
P5E=CB/"scripts/phase5_expansion_v1"
P5I=CB/"scripts/phase5_integration_v1"
RAW=CB/"data/raw"
ANCHOR=RAW/"phase14_finalists_v1"
OUT=RAW/"phase14_historical_inputs_v1"
AUDIT=OUT/"audit"
EXP=RAW/"phase5_expansion_v1"
OLD=RAW/"phase5"
KAGGLE=OLD/"kaggle/2026"
V3=ROOT/"data/processed/champion_checklist_v3.csv"
DEV=tuple(y for y in range(2005,2022) if y!=2020)
HIST=tuple(range(2022,2027))
YEARS=DEV+HIST
KEY=["season","team_id"]
CORE=["adj_drb_pct","adj_em","adj_opp_tov_pct","adj_orb_pct","ft_pct","games_played","sos_rank","tournament_seed","wab_z"]
V3_FIELDS=KEY+CORE+["team","team_slug","made_tournament","is_reclassifying","adj_tempo","wab","ap_poll_week6"]
EXPECTED={
    "finalist_protocol.json":("protocol_sha256","ae66421480674d7119616cfb210bfbfac4b2f8cf49a3d29141c05b85748c0921"),
    "fitted_parameters.json":("fitted_parameters_sha256","21f651221b50bd68ea67d298435d688c83595302ab366bfe7356692a5d3f10b3"),
    "historical_input_contract.json":("historical_contract_sha256","8ea5d40768309b58be448859ba84a73796fe0be56db7bebac0910700a89677e0"),
}
sys.path.extend([str(P5E),str(PH5),str(P5I)])
os.environ["MPLCONFIGDIR"]=str(AUDIT/"mpl_cache")
import pandas as pd
from common import normalized, publish, write_json

def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def js(path):
    return json.loads(path.read_text())

def read_projected(path,cols,dtype=None):
    return pd.read_csv(path,usecols=list(cols),dtype=dtype,low_memory=False)

def v3():
    table=read_projected(V3,V3_FIELDS,{"team_id":str})
    assert set(table.season)==set(YEARS) and not table.duplicated(KEY).any()
    return table

def output(path, frame, **kwargs):
    publish(path,frame.to_csv(index=False,lineterminator="\n",**kwargs).encode())

def flag(s):
    return s.astype(str).str.lower().isin({"true","t","1"})

def anchored():
    manifest=js(ANCHOR/"run_manifest.json")
    hashes={name:sha(ANCHOR/name) for name in EXPECTED}
    for name,(field,expected) in EXPECTED.items():
        assert hashes[name]==manifest[field]==expected,(name,"frozen SHA mismatch")
    protocol=js(ANCHOR/"finalist_protocol.json")
    contract=js(ANCHOR/"historical_input_contract.json")
    assert tuple(contract["years"])==tuple(protocol["historical_years"])==HIST
    assert tuple(protocol["train_years"])==DEV
    p5root=CB/"results/phase5_integration_v1"
    p5=js(p5root/"phase5f_manifest.json")
    p6file=CB/"results/phase6_bracket_v1/verification_manifest.json"
    assert sha(p6file)==protocol["phase6_manifest_sha256"]
    assert sha(RAW/"phase5_integration_v1/development_predictors.csv")==protocol["source_hashes"]["team"]
    assert sha(V3)==p5["v3_sha256"]
    # Check reused Phase 5 sources and manifests only. Do not open any label/output file containing outcomes.
    reused={d["path"]:d for part in ("research_source","aggregate") for d in p5["artifacts"][part]}
    for name in ("settings","integrate","supplements","snapshots"):
        p=P5I/f"{name}.py"
        assert sha(p)==reused[str(p.relative_to(CB))]["sha256"]
    assert sha(p5root/"feature_dictionary.csv")==reused["results/phase5_integration_v1/feature_dictionary.csv"]["sha256"]
    return contract,dict(hashes,run_manifest=sha(ANCHOR/"run_manifest.json"),
                         phase5f_manifest=sha(p5root/"phase5f_manifest.json"),phase6_manifest=sha(p6file),v3=sha(V3))

def load(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    m=importlib.util.module_from_spec(spec)
    sys.modules[name]=m
    spec.loader.exec_module(m)
    return m

def metadata_sql(sqlfile):
    args=["psql","-X","-w","-q","-h","/var/run/postgresql","-p","5432","-d","macfax","-f",str(sqlfile)]
    return subprocess.check_output(args,env=dict(os.environ,PGOPTIONS="-c default_transaction_read_only=on"))

def hashes(paths):
    return {str(p.relative_to(CB)):sha(p) for p in paths}

def joined(left,right):
    return left.merge(right,on=KEY,how="left",validate="one_to_one",sort=False)
