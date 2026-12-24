"""Construct a blinded panel from local benchmark records. Never fetch or publish the splits."""
from collections import defaultdict
from hashlib import sha256
import argparse
import json
from pathlib import Path
import re

import models

ROOT = Path(__file__).resolve().parent / "results" / "external"
# Compact schema cards, manually transcribed. An uppercase type suffix is a local
# SQLite affinity. This is a projection, not a dump of the source databases.
CARDS = {
    "concert_singer": """
stadium: Stadium_ID:i,Location,Name,Capacity:i,Highest:i,Lowest:i,Average:i
singer: Singer_ID:i,Name,Country,Song_Name,Song_release_year,Age:i,Is_male:i
concert: concert_ID:i,concert_Name,Theme,Stadium_ID:i,Year
singer_in_concert: concert_ID:i,Singer_ID:i""",
    "pets_1": """
Student: StuID:i,LName,Fname,Age:i,Sex,Major:i,Advisor:i,city_code
Has_Pet: StuID:i,PetID:i
Pets: PetID:i,PetType,pet_age:i,weight:r""",
    "car_1": """
continents: ContId:i,Continent
countries: CountryId:i,CountryName,Continent:i
car_makers: Id:i,Maker,FullName,Country:i
model_list: ModelId:i,Maker:i,Model
car_names: MakeId:i,Model,Make
cars_data: Id:i,MPG:r,Cylinders:i,Edispl:r,Horsepower:r,Weight:i,Accelerate:r,Year:i""",
    "flight_2": """
airlines: uid:i,Airline,Abbreviation,Country
airports: City,AirportCode,AirportName,Country,CountryAbbrev
flights: Airline:i,FlightNo:i,SourceAirport,DestAirport""",
    "california_schools": """
frpm: CDSCode,Academic Year,County Code,District Code,School Code,County Name,District Name,School Name,District Type,School Type,Educational Option Type,NSLP Provision Status,Charter School (Y/N):i,Charter School Number,Charter Funding Type,IRC,Low Grade,High Grade,Enrollment (K-12):r,Free Meal Count (K-12):r,Percent (%) Eligible Free (K-12):r,FRPM Count (K-12):r,Percent (%) Eligible FRPM (K-12):r,Enrollment (Ages 5-17):r,Free Meal Count (Ages 5-17):r,Percent (%) Eligible Free (Ages 5-17):r,FRPM Count (Ages 5-17):r,Percent (%) Eligible FRPM (Ages 5-17):r,2013-14 CALPADS Fall 1 Certification Status:i
satscores: cds,rtype,sname,dname,cname,enroll12:i,NumTstTakr:i,AvgScrRead:i,AvgScrMath:i,AvgScrWrite:i,NumGE1500:i
schools: CDSCode,NCESDist,NCESSchool,StatusType,County,District,School,Street,StreetAbr,City,Zip,State,MailStreet,MailStrAbr,MailCity,MailZip,MailState,Phone,Ext,Website,OpenDate,ClosedDate,Charter:i,CharterNum,FundingType,DOC,DOCTYPE,SOC,SOCType,EdOpsCode,EdOpsName,EILCode,EILName,GSoffered,GSserved,Virtual,Magnet:i,Latitude:r,Longitude:r,AdmFName1,AdmLName1,AdmEmail1,AdmFName2,AdmLName2,AdmEmail2,AdmFName3,AdmLName3,AdmEmail3,LastUpdate""",
    "financial": """
account: account_id:i,district_id:i,frequency,date
card: card_id:i,disp_id:i,type,issued
client: client_id:i,gender,birth_date,district_id:i
disp: disp_id:i,client_id:i,account_id:i,type
district: district_id:i,A2,A3,A4:i,A5:i,A6:i,A7:i,A8:i,A9:i,A10:r,A11:i,A12:r,A13:r,A14:i,A15:i,A16:i
loan: loan_id:i,account_id:i,date,amount:i,duration:i,payments:r,status
order: order_id:i,account_id:i,bank_to,account_to:i,amount:r,k_symbol
trans: trans_id:i,account_id:i,date,type,operation,amount:i,balance:i,k_symbol,bank,account:i""",
    "toxicology": """
molecule: molecule_id,label
atom: atom_id,molecule_id,element
bond: bond_id,molecule_id,bond_type
connected: atom_id,atom_id2,bond_id""",
    "debit_card_specializing": """
customers: CustomerID:i,Segment,Currency
gasstations: GasStationID:i,ChainID:i,Country,Segment
products: ProductID:i,Description
transactions_1k: TransactionID:i,Date,Time,CustomerID:i,CardID:i,GasStationID:i,ProductID:i,Amount:i,Price:r
yearmonth: CustomerID:i,Date,Consumption:r"""
}
LINKS = {
    "concert_singer": "concert.Stadium_ID=stadium.Stadium_ID, singer_in_concert links singer and concert",
    "pets_1": "Has_Pet links Student.StuID and Pets.PetID",
    "car_1": ("countries.Continent=continents.ContId, car_makers.Country=countries.CountryId, "
              "model_list.Maker=car_makers.Id, car_names.Model=model_list.Model, cars_data.Id=car_names.MakeId"),
    "flight_2": "flights.Airline=airlines.uid, SourceAirport and DestAirport reference airports.AirportCode",
    "california_schools": "frpm.CDSCode=schools.CDSCode=satscores.cds",
    "financial": "Same-named *_id fields link tables",
    "toxicology": "connected.atom_id and atom_id2 reference atom.atom_id. Same-named IDs link tables",
    "debit_card_specializing": "Same-named IDs link tables"
}


def columns(db):
    tables = {}
    for line in CARDS[db].strip().splitlines():
        name, fields = line.split(": ")
        tables[name] = {f.partition(":")[0]: {"i": "INTEGER", "r": "REAL", "": "TEXT"}[f.partition(":")[2]]
                        for f in fields.split(",")}
    return tables


def prompt(r):
    if set(r) != {"task", "db", "question", "evidence"}:
        raise ValueError("Only blinded inputs are allowed")
    db = r["db"]
    schema = "\n".join('"' + t + '"(' + ", ".join(f'"{c}" {tp}' for c, tp in cols.items()) + ")"
                       for t, cols in columns(db).items())
    return (f"SQLite database schema:\n{schema}\nRelationships: {LINKS[db]}\n"
            f"Question: {r['question']}\nGiven evidence: {r['evidence']}\n"
            'Answer with a JSON object containing only "sql", one read-only SQLite SELECT. '
            "Return only requested columns. Use single quotes for values. No explanation.")


def digest(obj):
    return sha256(json.dumps(obj, ensure_ascii=True, separators=(",", ":"), sort_keys=True).encode()).hexdigest()


def read_lines(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def write_new(path, content):
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.exists():
        if path.read_text(encoding="utf-8") == content:
            return
        raise FileExistsError(f"Preserving existing artifact {path}")
    with path.open("x", encoding="utf-8", newline="\n") as f:
        f.write(content)


def normalized(row):
    return {k: " ".join(v.split()) for k, v in row.items()}


def prepare(data, folder, lock):
    eligible = defaultdict(list)
    for r in data:
        if r["db"] in CARDS:
            eligible[r["db"]].append(normalized(r))
    if lock.is_file():
        selected = json.loads(lock.read_text(encoding="utf-8"))["tasks"]
        index = {r["task"]: r for rows in eligible.values() for r in rows}
        items = [index[s["task"]] for s in selected]
    else:
        items = []
        for db in CARDS:
            ranked = sorted(eligible[db], key=lambda r: models.fingerprint("rr-external-v1|" + r["task"]))
            if len(ranked) < 24:
                raise ValueError(f"Missing inputs for {db}")
            items += ranked[:24]
    assert len({r["task"] for r in items}) == len(items) == 192
    public, audit, tasks = [], [], []
    for item in items:
        r = dict(item)
        ref = r.pop("sql")
        public.append(r)
        audit.append({"task": r["task"], "sql": ref})
        tasks.append({"task": r["task"], "db": r["db"], "prompt_hash": models.fingerprint(prompt(r)),
                      "ref_hash": models.fingerprint(ref)})
    spec = dict(tasks=tasks, models=models.DIGESTS, options=models.OPTIONS, format=models.SQL_FORMAT,
                qwen3_think=False, schema_hash=digest(CARDS))
    if lock.exists() and spec != json.loads(lock.read_text(encoding="utf-8")):
        bad = [a["task"] for a, b in zip(tasks, selected) if a != b]
        raise ValueError(f"Benchmark version or prompt drift. Check {bad}")
    write_new(lock, json.dumps(spec, indent=2) + "\n")
    for name, rows in (("blind", public), ("references", audit)):
        write_new(folder / (name + ".jsonl"), "".join(json.dumps(row) + "\n" for row in rows))


def import_dev(spider, bird):
    for path, tag in ((spider, "spider"), (bird, "bird")):
        for n, r in enumerate(json.loads(path.read_text(encoding="utf-8-sig"))):
            i = n if tag == "spider" else int(r["question_id"])
            yield dict(task=f"{tag}:{i}", db=r["db_id"], question=r["question"],
                       evidence=r.get("evidence") or "", sql=r["query" if tag == "spider" else "SQL"])


def collect(blind_path, target, port):
    inputs = read_lines(blind_path)
    plan = json.loads((ROOT / "panel.json").read_text(encoding="utf-8"))
    if [(r["task"], models.fingerprint(prompt(r))) for r in inputs] != [
            (r["task"], r["prompt_hash"]) for r in plan["tasks"]]:
        raise ValueError("Unrecognized prompt sequence")
    if models.OPTIONS != plan["options"] or models.DIGESTS != plan["models"]:
        raise ValueError("Changed local settings")
    records = read_lines(target) if target.exists() else []
    order = [(model, r) for model in models.MODELS for r in inputs]
    for result, (model, r) in zip(records, order, strict=False):
        if (result["task"], result["model"], result["digest"], result["prompt_hash"]) != (
                r["task"], model, models.DIGESTS[model], models.fingerprint(prompt(r))):
            raise ValueError("Collection does not match input manifest")
    if len(records) >= len(order):
        if len(records) != len(order):
            raise ValueError("Unexpected records")
        return
    target.parent.mkdir(exist_ok=True, parents=True)
    with models.private_server(port), target.open("a", encoding="utf-8", newline="\n") as sink:
        for i, (model, r) in enumerate(order[len(records):], len(records) + 1):
            out = models.generate(port, model, prompt(r))
            sink.write(json.dumps(dict(task=r["task"], **out)) + "\n")
            sink.flush()
            if i % 16 == 0 or i == 1:
                print(f"{i}/{len(order)} calls recorded", flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("operation", choices=("prepare", "collect"))
    p.add_argument("folder", type=Path)
    p.add_argument("--spider", type=Path)
    p.add_argument("--bird", type=Path)
    p.add_argument("--port", type=int, default=21682)
    a = p.parse_args()
    if a.operation == "prepare":
        if not (a.spider and a.bird):
            p.error("Supply both dev JSON files")
        prepare(import_dev(a.spider, a.bird), a.folder, ROOT / "panel.json")
    else:
        collect(a.folder / "blind.jsonl", a.folder / "calls.jsonl", a.port)
