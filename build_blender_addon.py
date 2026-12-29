"""Create installable Blender addon zip, excludes all workspace data."""
from pathlib import Path
import argparse
import zipfile
ROOT=Path(__file__).resolve().parent
def main():
    p=argparse.ArgumentParser();p.add_argument("output");args=p.parse_args()
    target=Path(args.output)
    with target.open("xb") as f:
        with zipfile.ZipFile(f,"w",compression=zipfile.ZIP_DEFLATED) as z:
            z.write(ROOT/"workflow_studio_blender"/"__init__.py","workflow_studio_blender/__init__.py")
if __name__=="__main__":main()
