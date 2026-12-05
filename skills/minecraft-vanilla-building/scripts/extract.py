"""Extract above-ground blocks from a 1.21.1 flat display ZIP in the tool's format."""
import argparse
from build import save_scene
from world import read_world
if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("world");p.add_argument("output")
    a=p.parse_args();blocks=read_world(a.world);save_scene(a.output,blocks)
    print(len(blocks),"placements")

