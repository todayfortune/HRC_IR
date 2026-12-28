"""Local scheduler entry point. Keep independent feeds running after a source failure."""
from datetime import datetime
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[1]


def main():
    now = datetime.now(ZoneInfo("Asia/Seoul"))
    scripts = ["update_daily"]
    if (now.hour,now.minute) >= (15,35):
        scripts.insert(0,"update_exchange")
    if now.weekday()<5:
        scripts.append("update_market")
    folder = ROOT/"logs"
    folder.mkdir(exist_ok=True)
    failed = []
    with (folder/"daily-refresh.log").open("a",encoding="utf-8") as log:
        for name in scripts:
            print(now.isoformat(),name,file=log,flush=True)
            try:
                subprocess.run([sys.executable,"-X","utf8",str(ROOT/"scripts"/(name+".py"))],
                               cwd=ROOT, stdout=log,stderr=subprocess.STDOUT,timeout=360,check=True)
            except (subprocess.SubprocessError,OSError) as error:
                print(type(error).__name__,file=log,flush=True)
                failed.append(name)
    return int(bool(failed))


if __name__=="__main__":
    raise SystemExit(main())
