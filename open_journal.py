"""Open the verified local Studio research page on a free loopback port."""
import argparse
import json
import webbrowser
from urllib.request import urlopen
from deploy import listener
from studio import create_app


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check",action="store_true")
    args=parser.parse_args()
    with listener(create_app(":memory:" if args.check else None),"127.0.0.1",0) as (url,thread):
        with urlopen(url+"/api/research",timeout=12) as response:
            data=json.load(response)
        if not data["events"]:
            raise RuntimeError("Journal unreadable. Run python research_log.py show")
        with urlopen(url+"/api/experiment",timeout=12) as response:
            status=json.load(response)
        print("Release study 1",status["state"],status.get("completed",0),"of 3130",flush=True)
        print("Studio ready.",data["mode"],len(data["events"]),"snapshots",flush=True)
        if not args.check:
            print(url+"/#research","   Keep this window open. Ctrl+C stops Studio.",flush=True)
            webbrowser.open(url+"/#research")
            try:
                while thread.is_alive():
                    thread.join(1)
            except KeyboardInterrupt:
                pass


if __name__=="__main__":
    main()
