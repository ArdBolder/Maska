"""Сравнение версий 1.1 и 1.2 на одних синтетических текстах."""
from argparse import ArgumentParser
from collections import Counter
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
from time import perf_counter
from statistics import mean, median

ROOT = Path(__file__).resolve().parent
if "--previous" in sys.argv:
    sys.path.insert(0,str(ROOT/"previous"))
import engine

TASKS = ("PERSON","ADDRESS","PHONE","DATE","PASSPORT","EMAIL","SNILS","INN","CODE")
EXPECTED = "7591f270dd6784a71f84f9dffe622de6eeafc20821cd5eaff16c8eed6f50baea"
def sha(file):
    return sha256(file.read_bytes()).hexdigest()

def scores(ct):
    tp,fp,fn=ct["tp"],ct["fp"],ct["fn"]
    return dict(tp=tp,fp=fp,fn=fn,precision=round(tp/max(1,tp+fp),6),
                recall=round(tp/max(1,tp+fn),6),f1=round(2*tp/max(1,2*tp+fp+fn),6))

def data(name):
    path=ROOT/"benchmark"/(name+".jsonl")
    if name=="blind" and sha(path)!=EXPECTED:
        raise ValueError("Изменился хеш контрольного набора")
    if name=="test12" and sha(path)!=(ROOT/"benchmark/test12.sha256").read_text().strip():
        raise ValueError("Выборка 1.2 изменилась")
    docs=[json.loads(line) for line in path.read_text("utf-8-sig").splitlines() if line.strip()]
    assert len({d["id"] for d in docs})==len(docs)==len({d["text"] for d in docs})
    if name=="blind":
        assert len(docs)==144 and sum(len(d["spans"]) for d in docs)==232
    if name=="test12":
        prior={d["text"] for key in ("blind","prior","development") for d in data(key)}
        assert not any(d["text"] in prior for d in docs)
    for d in docs:
        last=0
        for x in sorted(d["spans"],key=lambda s:s["start"]):
            assert 0<=last<=x["start"]<x["end"]<=len(d["text"])
            assert x["label"] in TASKS
            last=x["end"]
    return docs

def infer(docs,mode):
    engine.Session("Передайте Петру Иванову: test@example.org.",mode).render()
    rows=[]
    for d in docs:
        t=d["text"]
        begin=perf_counter()
        s=engine.Session(t,mode)
        r=s.render()
        elapsed=(perf_counter()-begin)*1000
        for (i,j,_),(a,b,_) in zip(r.flags,r.source_flags,strict=True):
            assert t[a:b]==r.text[i:j]
        rows.append({"id":d["id"],"spans":s.automatic,"flags":r.source_flags,
                     "ms":elapsed,"priority":getattr(r,"urgent",0)})
    return rows

def rescan(docs,old):
    """Применяем к тем же открытым символам только заменённый модуль подсказок."""
    rows=[]
    for d,base in zip(docs,old,strict=True):
        s=engine.Session(d["text"])
        s.automatic=[tuple(x) for x in base["spans"]]
        r=s.render()
        assert [(x.start,x.end,x.label) for x in r.items]==s.automatic
        rows.append({**base,"flags":r.source_flags,"ms":None,"priority":r.urgent})
    return rows

def csv_out(folder,name,rows):
    with (folder/name).open("w",encoding="utf-8-sig",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),delimiter=";")
        w.writeheader()
        w.writerows(rows)

def measure(docs,rows,version,mode,scope,labels,details):
    c=Counter()
    group={k:Counter() for k in TASKS}
    times=[]
    for d,r in zip(docs,rows,strict=True):
        assert d["id"]==r["id"]
        gold={(s["start"],s["end"],s["label"]) for s in d["spans"]}
        if r["ms"] is not None:
            times.append(r["ms"])
        c['docs']+=1
        c['positive']+=bool(gold)
        pred={tuple(x) for x in r["spans"]}
        hidden={i for a,b,k in pred for i in range(a,b)}
        assert len(hidden)==sum(b-a for a,b,k in pred)
        exposed={i for a,b,_ in gold for i in range(a,b)}-hidden
        alerts={i for a,b,_ in r["flags"] for i in range(a,b)}
        assert not (hidden & alerts)
        c["incomplete_docs"]+=bool(exposed)
        c["no_useful_alert_docs"]+=bool(exposed and not exposed&alerts)
        c["alerts"]+=len(r["flags"])
        c["useful"]+=sum(bool(set(range(a,b))&exposed) for a,b,_ in r["flags"])
        for a,b,k in sorted(gold|pred):
            s=(a,b,k)
            status="tp" if s in gold and s in pred else ("fp" if s in pred else "fn")
            c[status]+=1
            group[k][status]+=1
            coverage=warning=""
            if s in gold:
                visible=set(range(a,b))-hidden
                coverage="full" if not visible else ("open" if len(visible)==b-a else "partial")
                c[coverage]+=1
                group[k][coverage]+=1
                warning=bool(visible & alerts)
                c["warned"]+=warning
                group[k]["warned"]+=warning
            if scope=="all":
                details.append(dict(version=version,mode=mode,id=d["id"],start=a,end=b,label=k,
                                    match=status,coverage=coverage,warning=warning))
    if scope=="all":
        for k,val in group.items():
            labels.append(dict(version=version,mode=mode,label=k,**scores(val),
                               **{m:val[m] for m in ["full","partial","open","warned"]}))
    return dict(scope=scope,version=version,mode=mode,documents=c["docs"],positive=c["positive"],**scores(c),
                **{m:c[m] for m in ["full","partial","open","incomplete_docs","warned","alerts",
                                     "useful","no_useful_alert_docs"]},
                mean_ms=round(mean(times),4) if times else "",median_ms=round(median(times),4) if times else "")

def main():
    ap=ArgumentParser(description=__doc__)
    ap.add_argument("--set",choices=["development","prior","blind","test12"],default="test12")
    ap.add_argument("--previous",action="store_true",help="Внутренний запуск исходников 1.1")
    ap.add_argument("--rules-only",action="store_true")
    ap.add_argument("--out",type=Path,default=ROOT/"runs")
    args=ap.parse_args()
    docs=data(args.set)
    modes="R" if args.rules_only else "RD"
    if args.previous:
        assert Path(engine.__file__).resolve().parent==ROOT/"previous"
        print(json.dumps({m:infer(docs,m) for m in modes},ensure_ascii=True))
        return
    files=list(ROOT.glob("*.py"))+list((ROOT/"previous").glob("*.py"))
    info=dict(dataset=sha(ROOT/"benchmark"/(args.set+".jsonl")),python=platform.python_version(),
              platform=platform.system(),hashes={f.relative_to(ROOT).as_posix():sha(f) for f in sorted(files)})
    if "D" in modes:
        from importlib.metadata import version
        info["packages"]={m:version(m) for m in ("natasha","numpy","slovnet","navec","razdel")}
    cmd=[sys.executable,str(Path(__file__).resolve()),"--previous","--set",args.set]
    if args.rules_only:
        cmd.append("--rules-only")
    old=json.loads(subprocess.check_output(cmd,env=dict(os.environ,PYTHONUTF8="1")))
    rows=[]; labels=[]; details=[]
    for m in modes:
        for version,items in (("1.1",old[m]),("1.1+review12",rescan(docs,old[m])),("1.2",infer(docs,m))):
            entry=measure(docs,items,version,m,"all",labels,details)
            rows.append(entry)
            print(args.set,version,m,entry["f1"],entry["partial"],entry["open"],entry["warned"],entry["alerts"])
    assert all(sha(ROOT/f)==value for f,value in info["hashes"].items())
    folder=args.out/args.set
    folder.mkdir(parents=True,exist_ok=True)
    csv_out(folder,"summary.csv",rows)
    csv_out(folder,"labels.csv",labels)
    csv_out(folder,"spans.csv",details)
    (folder/"run.json").write_text(json.dumps(info,ensure_ascii=False,indent=2),encoding="utf8")

if __name__=="__main__":
    main()
