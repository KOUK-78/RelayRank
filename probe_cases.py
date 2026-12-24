"""Locally authored transfer cases. One visible instance and two withheld perturbations."""
import sqlite3
from contextlib import closing

# Arguments for each table are columns followed by three lists of rows.
CASES={
    "kiln":({
        "firings":("batch_id INTEGER PRIMARY KEY, glaze TEXT, kiln_no INTEGER",
                   [(1,"ash",1),(2,"salt",2),(3,"ash",2)],
                   [(0,"ash",3),(-1,"ash",1),(2,"salt",3),(5,"ash",1)],
                   [(1,"salt",3),(2,"cobalt",2)]),
        "cones":("batch_id INTEGER, peak_c INTEGER, cracked INTEGER",
                 [(1,910,0),(2,960,1),(3,930,0)],
                 [(0,950,1),(0,950,1),(-1,890,0),(2,930,None),(None,940,1)],
                 [(1,None,0),(1,955,1),(1,965,0)])
    },[
        ("How many firing batches use glaze 'ash'?", "SELECT COUNT(*) FROM firings WHERE glaze='ash'"),
        ("Return the distinct kiln numbers used, in increasing order.", "SELECT DISTINCT kiln_no FROM firings ORDER BY kiln_no"),
        ("What is the largest recorded peak_c?", "SELECT MAX(peak_c) FROM cones"),
        ("List the batch IDs of firings with no cone records, smallest first.", "SELECT batch_id FROM firings f WHERE NOT EXISTS (SELECT 1 FROM cones c WHERE c.batch_id=f.batch_id) ORDER BY batch_id"),
        ("Give the number of distinct firing batches with at least one cracked cone (cracked=1).", "SELECT COUNT(DISTINCT f.batch_id) FROM firings f JOIN cones USING(batch_id) WHERE cracked=1"),
        ("Return each firing batch ID and number of cone records, including batches with zero records.", "SELECT f.batch_id, COUNT(c.batch_id) FROM firings f LEFT JOIN cones c USING(batch_id) GROUP BY f.batch_id"),
        ("Which firing batch IDs have a cone above 940 peak_c and no cone marked cracked=1? Return each once.", "SELECT f.batch_id FROM firings f JOIN cones c USING(batch_id) GROUP BY f.batch_id HAVING MAX(c.peak_c)>940 AND SUM(CASE WHEN c.cracked=1 THEN 1 ELSE 0 END)=0"),
        ("For each glaze return the glaze and the mean peak_c across its cones, omitting glazes without cone records.", "SELECT glaze,AVG(peak_c) FROM firings JOIN cones USING(batch_id) GROUP BY glaze")
    ]),
    "reed":({
        "reed_log":("pond TEXT, day_no INTEGER, shoots INTEGER, PRIMARY KEY(pond,day_no)",
                    [("A",1,2),("A",2,5),("B",1,3),("B",2,7)],
                    [("B",2,0),("B",3,None),("C",1,2),("C",3,2),("D",2,4),("D",5,4)],
                    [("A",2,None),("A",3,7),("C",1,0),("E",1,7),("E",2,5)])
    },[
        ("How many different ponds have entries?", "SELECT COUNT(DISTINCT pond) FROM reed_log"),
        ("List pond names having any missing (NULL) shoot count, without duplicates.", "SELECT DISTINCT pond FROM reed_log WHERE shoots IS NULL"),
        ("What is the total number of shoots on day 2?", "SELECT SUM(shoots) FROM reed_log WHERE day_no=2"),
        ("Return pond and day number for all records tied at the highest shoot count.", "SELECT pond,day_no FROM reed_log WHERE shoots=(SELECT MAX(shoots) FROM reed_log)"),
        ("Return each pond and its shoot count on its own latest day, including NULL counts.", "SELECT pond,shoots FROM reed_log a WHERE day_no=(SELECT MAX(day_no) FROM reed_log b WHERE a.pond=b.pond)"),
        ("How many ponds have observations on both day 1 and day 2, even when shoots is NULL?", "SELECT COUNT(*) FROM (SELECT pond FROM reed_log WHERE day_no IN (1,2) GROUP BY pond HAVING COUNT(*)=2)"),
        ("Which ponds had a higher shoot count on day 2 than on day 1? Return names only.", "SELECT a.pond FROM reed_log a JOIN reed_log b USING(pond) WHERE a.day_no=1 AND b.day_no=2 AND b.shoots>a.shoots"),
        ("For each pond with at least two non-NULL counts give its name and the range (max minus min) of shoots.", "SELECT pond,MAX(shoots)-MIN(shoots) FROM reed_log GROUP BY pond HAVING COUNT(shoots)>=2")
    ]),
    "tow":({
        "tow_legs":("tug TEXT, depart TEXT, arrive TEXT, nautical_miles INTEGER",
                    [("K","Pier","Bay",6),("K","Bay","Pier",6),("L","Bay","Lock",3)],
                    [("K","Pier","Bay",8),("L","Bay","Pier",3),("K","Pier","Bay",8),("M","Lock","Lock",0)],
                    [("R","Lock","Pier",7),("R","Pier","Lock",9),("R","Bay","Pier",1),("S","Bay","Lock",17)])
    },[
        ("How many legs departed from 'Pier'?", "SELECT COUNT(*) FROM tow_legs WHERE depart='Pier'"),
        ("Return distinct arrival places sorted alphabetically.", "SELECT DISTINCT arrive FROM tow_legs ORDER BY arrive"),
        ("Which tugs have travelled more than ten nautical miles in total? Return tug names.", "SELECT tug FROM tow_legs GROUP BY tug HAVING SUM(nautical_miles)>10"),
        ("Give the total nautical miles for tug 'K', or 0 if absent.", "SELECT COALESCE(SUM(nautical_miles),0) FROM tow_legs WHERE tug='K'"),
        ("Return each departure place and its count of distinct destinations.", "SELECT depart,COUNT(DISTINCT arrive) FROM tow_legs GROUP BY depart"),
        ("Which tugs sailed between two different places in both directions? List each once.", "SELECT DISTINCT a.tug FROM tow_legs a JOIN tow_legs b ON a.tug=b.tug AND a.depart=b.arrive AND a.arrive=b.depart WHERE a.depart<>a.arrive"),
        ("Return every tug tied for the largest total nautical miles, names only.", "SELECT tug FROM tow_legs GROUP BY tug HAVING SUM(nautical_miles)=(SELECT MAX(n) FROM (SELECT SUM(nautical_miles) AS n FROM tow_legs GROUP BY tug))"),
        ("How many distinct ordered departure and arrival pairs occur?", "SELECT COUNT(*) FROM (SELECT DISTINCT depart,arrive FROM tow_legs)")
    ]),
    "loom":({
        "rolls":("roll_no INTEGER PRIMARY KEY, metres INTEGER",
                 [(1,30),(2,20),(3,40)],[(0,10),(1,20),(2,20),(3,30)],[(1,10),(2,30)]),
        "cuts":("roll_no INTEGER, pattern TEXT, metres_used INTEGER",
                [(1,"wave",10),(2,"grid",20),(3,"wave",15)],
                [(0,"grid",4),(0,"wave",6),(1,"grid",7),(1,"grid",7),(3,"wave",3)],
                [(2,"grid",30),(2,"wave",0)]),
        "returns_log":("roll_no INTEGER, metres_back INTEGER",
                       [(1,2),(2,0),(3,5)],[(0,1),(0,3),(1,2)],[(1,0)])
    },[
        ("How many rolls are longer than 20 metres?", "SELECT COUNT(*) FROM rolls WHERE metres>20"),
        ("Return all distinct pattern names in alphabetical order.", "SELECT DISTINCT pattern FROM cuts ORDER BY pattern"),
        ("Give the total metres used for pattern 'wave'.", "SELECT SUM(metres_used) FROM cuts WHERE pattern='wave'"),
        ("Which roll numbers have cuts but no returns_log row? Return distinct numbers.", "SELECT DISTINCT roll_no FROM cuts EXCEPT SELECT roll_no FROM returns_log"),
        ("Return roll numbers that had cuts for exactly one distinct pattern.", "SELECT roll_no FROM cuts GROUP BY roll_no HAVING COUNT(DISTINCT pattern)=1"),
        ("Give each roll number and its unused metres before returns (original length minus total cuts), including uncut rolls.", "SELECT r.roll_no,metres-COALESCE(SUM(metres_used),0) FROM rolls r LEFT JOIN cuts USING(roll_no) GROUP BY r.roll_no"),
        ("For every roll give its number and remaining length (original metres minus total cuts plus total returns). Treat missing totals as zero.", "SELECT r.roll_no, metres-COALESCE((SELECT SUM(metres_used) FROM cuts c WHERE c.roll_no=r.roll_no),0)+COALESCE((SELECT SUM(metres_back) FROM returns_log l WHERE l.roll_no=r.roll_no),0) FROM rolls r"),
        ("How many rolls had all original metres cut before returns? Sum the cuts per roll.", "SELECT COUNT(*) FROM (SELECT roll_no FROM rolls JOIN cuts USING(roll_no) GROUP BY roll_no HAVING SUM(metres_used)=metres)")
    ])
}


def populate(con,name,variant):
    if variant not in (0,1,2):
        raise ValueError(variant)
    with con:
        for table,blocks in CASES[name][0].items():
            con.execute(f"CREATE TABLE {table}({blocks[0]})")
            rows=blocks[variant+1]
            con.executemany("INSERT INTO "+table+" VALUES("+",".join("?"*len(rows[0]))+")",rows)


def card(name):
    from release_study import card as schema
    with closing(sqlite3.connect(":memory:")) as db:
        populate(db,name,0)
        return schema(db)
