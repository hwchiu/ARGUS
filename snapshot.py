"""Create a private offline reader, without server credentials."""

from web import catalog, report
from agent import connect
from pathlib import Path
import json, sys

db = connect()
c = catalog(db)
day = sys.argv[1] if len(sys.argv) > 1 else c["days"][0]
c["days"] = [day]
r = report(day, False, db)
c["reviews"] = {}
raw = json.dumps([c, r], ensure_ascii=False).replace("<", r"\u003c")
s = Path(__file__).with_name("index.html").read_text()
s = s.replace("<script>", "<script>window.snapshot=" + raw + ";", 1).replace(
    "半導體產業情報", "半導體產業情報 · 離線快照"
)
Path("state").mkdir(exist_ok=True)
Path(f"state/ARGUS-{day}.html").write_text(s)
