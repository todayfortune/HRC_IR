import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from app.services.market.daily import update

def main():
    path = ROOT / "data" / "daily_latest.json"
    existing = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data = update(existing)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding="utf-8")
    temp.replace(path)
    print("Daily sources failed:",len(data["errors"]))

if __name__=="__main__":
    main()
