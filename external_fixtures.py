"""Independent synthetic rows for eight projected SQLite schemas.

Question vocabulary is represented by hand. Neither gold programs nor candidates
enter these generators. The seeds identify different draws, not different populations.
"""
import random
from external_inputs import columns


def rows(db, seed):
    rng = random.Random(f"rr-transfer1:{db}:{seed}")
    ri, pick = rng.randint, rng.choice
    tables = columns(db)
    data = {t: [] for t in tables}

    def add(t, *values, **row):
        fields = tables[t]
        if values:
            if len(values) != len(fields) or row:
                raise AssertionError(t)
            data[t].append(tuple(values))
        else:
            if row.keys() - fields.keys():
                raise AssertionError(row.keys() - fields.keys())
            data[t].append(tuple(row.get(k) for k in fields))

    n = ri(11, 23)
    if db == "concert_singer":
        for k in range(1, n+1):
            capacity = pick([5000, 10000, ri(1000, 18000)])
            add("stadium", k, f"Area {ri(1,4)}", f"Hall {k}", capacity, capacity-5, 300, ri(400, capacity-10))
            add("singer", k+50, f"Artist {k}", pick(["France", "US", "India"]),
                pick(["Hey you", "Say Hey", f"Track {k}"]), str(ri(1980, 2020)), ri(17, 57), k%2)
        for k in range(1, n+5):
            add("concert", k+20, f"Show {k}", f"Topic {k%4}", ri(1, n-3), str(ri(2012, 2016)))
            for j in rng.sample(range(51, n+51), ri(0, 6)):
                add("singer_in_concert", k+20, j)
    elif db == "pets_1":
        for k in range(1, n+1):
            add("Student", k, "Smith" if k==2 else f"Last {k}", f"First {k%9}", ri(18, 26),
                pick("FM"), ri(1, 5), ri(1, n), "ABC")
        species = ["dog", "cat"] + rng.sample(["bird", "fish", "rabbit"], ri(0, 3))
        for k in range(1, n+4):
            add("Pets", k+20, pick(species), ri(1, 13), ri(4, 18))
            add("Has_Pet", ri(1, n-3), k+20)
    elif db == "car_1":
        for i, c in enumerate(["europe", "america", "asia", "africa"], 1):
            add("continents", i, c)
        for i in range(10, 10+n):
            add("countries", i, f"Country {i}", ri(1, 4))
        for i in range(10):
            add("car_makers", i+40, f"m{i}", ["Ford Motor Company", "American Motor Company"][i]
                if i<2 else f"Company {i}", ri(10, 15))
        for i in range(n):
            add("model_list", i+90, ri(40, 46), "volvo" if i == 0 else f"line{i}")
        for i in range(3*n):
            m = ri(0, n-1)
            add("car_names", 200+i, "volvo" if m==0 else f"line{m}", f"Edition {i}")
            add("cars_data", 200+i, ri(10, 60), pick([3, 4, 6, 8]), ri(90, 300), ri(55, 300),
                ri(2000, 4500), ri(7, 20), ri(1970, 1984))
    elif db == "flight_2":
        for i in range(ri(4, 8)):
            add("airlines", i+10, "United Airlines" if i==0 else f"Air {i}",
                "UAL" if i==0 else f"A{i}", "USA")
        cities = ["Aberdeen", "Aberdeen", "Anthony", "Ashley", "Abilene", "Rome", "Dublin"]
        airport = ["ABR", "ZZZ", "ANY", "ASY", "ATO", "APG", "CVO"]
        for code, city in zip(airport, cities):
            add("airports", city, code, f"Terminal {code}", "USA", "US")
        for i in range(ri(32, 71)):
            s, d = rng.sample(airport, 2)
            add("flights", ri(10, 13), 1100+i, s, d)
    elif db == "california_schools":
        # Include databases large enough to distinguish deep OFFSET queries.
        for i in range(ri(336, 362)):
            key = f"9{seed:04}{i:06}"
            county = pick(["Los Angeles", "Fresno", "Orange", "Lake", "San Francisco"])
            city = pick(["Fresno", "Lakeport", "San Francisco", "Redding"])
            closed = pick([None, f"{ri(1980,1993)}-04-05"])
            code = pick(["00D2", "0040", None, str(1000+i)]) if i<17 else None
            school = f"Campus {i}"
            district = f"District {i%19}"
            k12 = ri(100, 2000)
            younger = int(k12*0.85)
            free = ri(0, younger)
            frpm = ri(free, younger)
            takers = ri(10, 870)
            add("schools", CDSCode=key, NCESDist="0613360" if i<7 else f"D{i}", NCESSchool=f"X{seed}-{i}",
                StatusType="Closed" if closed else "Active", County=county, City=city, State="CA",
                District=district, School=school, Street=f"Site {i}", MailStreet=f"Mail {i}", Zip=str(90000+i),
                MailCity=pick([city, "Fresno", "Lakeport"]), Phone=f"P{i}", Ext=str(i+31), OpenDate=f"{ri(1940,1979)}-07-01",
                ClosedDate=closed, Charter=int(bool(code)), CharterNum=code, SOC=pick(["11", "31", "66"]),
                DOCTYPE=pick(["Community College District", "Other"]), EdOpsCode=pick(["SPECON", "STD"]),
                EILName=pick(["Primary", "High"]), Virtual=pick(["F", "N"]), Magnet=ri(0, 1),
                AdmFName1=pick(["A", "B", "C", "D"]), AdmLName1=f"One{i}", AdmFName2="E",
                AdmLName2=f"Two{i}", AdmFName3="G" if i%5 else None, AdmLName3=f"Three{i}" if i%5 else None)
            add("frpm", CDSCode=key, **{"County Name": county, "District Name": district, "School Name": school,
                "School Code": str(i), "Low Grade": str(ri(0, 10)), "High Grade": "12",
                "NSLP Provision Status": pick(["Breakfast Provision 2", "Other"]), "County Code": pick(["37", "06"]),
                "Free Meal Count (K-12)": free, "Enrollment (K-12)": k12, "FRPM Count (K-12)": frpm,
                "Free Meal Count (Ages 5-17)": free-1 if free else 0, "Enrollment (Ages 5-17)": younger,
                "FRPM Count (Ages 5-17)": frpm, "Charter School (Y/N)": int(bool(code)),
                "Percent (%) Eligible Free (K-12)": free/k12})
            add("satscores", key, "S", school, district, county, k12, takers, ri(300, 750),
                ri(300, 750), ri(300, 750), ri(0, takers))
    elif db == "financial":
        for i in range(1, 14):
            label = {1: "Jesenik", 2: "Sokolov"}.get(i, f"Town {i}")
            add("district", i, label, pick(["east Bohemia", "north Bohemia", "Prague"]),
                *[ri(50, 600) for _ in range(7)], ri(4800, 12500), 1.2, 2.3, 200, ri(1000, 8500), ri(700, 9000))
        for i in range(1, 3*n+1):
            add("account", i, ri(1, 13), pick(["POPLATEK TYDNE", "POPLATEK MESICNE", "POPLATEK PO OBRATU"]),
                f"{ri(1992,1997)}-04-01")
            add("loan", i+300, i, "1994-08-25" if i==1 else f"{ri(1995,1999)}-07-03",
                ri(2000, 55000), pick([12, 24, 36]), ri(210, 1450), pick("ABCD"))
            add("order", 400+i, i, "AB", 200+i, 200, "X")
        for i in range(1, 4*n+1):
            cid = {1: 9, 2: 3541, 3: 130}.get(i, i+600)
            add("client", cid, pick("FM"), f"{ri(1920,1975)}-06-11", ri(1, 13))
            add("disp", i+100, cid, i if i<=3*n else ri(1, 3*n), "OWNER" if i<=3*n else "DISPONENT")
            add("card", i+1000, i+100, pick(["gold", "classic"]), f"{ri(1995,1999)}-10-08")
        for i in range(8*n):
            add("trans", i+2000, ri(1, 3*n), f"{ri(1995,1998)}-01-11", "VYDAJ", pick(["VYBER KARTOU", "VYBER"]),
                ri(150, 15000), ri(-1000, 2000), "X", "XY", 2)
    elif db == "toxicology":
        for i in [*range(n), 151]:
            mid = f"TR{i:03}"
            add("molecule", mid, pick("+-"))
            for j in range(1, 14):
                add("atom", f"{mid}_{j}", mid, pick(["c", "c", "s", "cl", "h", "o"]))
            pairs = [(j, j+1) for j in range(1, 13)] + [(6, 9), (1, 8), (2, 4)]
            for a, b in pairs:
                if (a,b) not in ((1,2),(6,9),(1,8)) and rng.random()<0.23:
                    continue
                key = f"{mid}_{a}_{b}"
                add("bond", key, mid, pick(["-", "=", "#", "-"]))
                add("connected", f"{mid}_{a}", f"{mid}_{b}", key)
    elif db == "debit_card_specializing":
        for i in range(1, 8):
            add("products", i, "Product " + str(i))
            add("gasstations", i+50, ri(1, 4), pick(["CZE", "SVK"]), pick(["Premium", "Other"]))
        ids = [38508, *range(201, 201+n)]
        for i, cid in enumerate(ids):
            add("customers", cid, pick(["SME", "LAM", "KAM"]), pick(["EUR", "CZK"]))
            for ym in ("201111", "201201", "201202", "201206", "201208", "201306", "201309", "201310"):
                val = 214582.17 if i==1 and ym=="201306" else ri(150, 140000)/100
                add("yearmonth", cid, ym, val)
        for i in range(7*n):
            date, tm = [("2012-08-23", "21:20:00"), ("2012-08-24", "16:25:00")][i] if i<2 else (
                pick(["2012-01-11", "2013-06-14", "2013-09-23", "2011-05-02"]), "13:00:00")
            add("transactions_1k", 1000+i, date, tm, pick(ids), 667467 if i==1 else 8000+i, ri(51,57),
                ri(1,7), ri(1,60), ri(50, 190000)/100)
    return data
