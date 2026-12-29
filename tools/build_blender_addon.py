"""Create installable Blender addon zip, excludes all workspace data."""
from pathlib import Path
import argparse
import zipfile
ROOT=Path(__file__).resolve().parents[1]
def main():
    p=argparse.ArgumentParser();p.add_argument("output");args=p.parse_args()
    target=Path(args.output)
    with target.open("xb") as f:
        with zipfile.ZipFile(f,"w",compression=zipfile.ZIP_DEFLATED) as z:
            for name in ("__init__.py","bridge_panel.py","LICENSE.txt","NOTICE.txt"):
                z.write(ROOT/"workflow_studio_blender"/name,"workflow_studio_blender/"+name)
if __name__=="__main__":main()
