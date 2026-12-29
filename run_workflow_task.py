"""Canonical DCC task launcher (mayapy, Blender --python, or ordinary Python)."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from workflow_studio.runtime.cli import main

def launch():
    main(sys.argv[sys.argv.index("--")+1:] if "--" in sys.argv else None)

if __name__=="__main__":
    launch()
