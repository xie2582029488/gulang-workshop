"""Bounded source-derived Shangqing A relations; not a generic Chinese building generator.

Pure construction emits local XYZ and
full block states. No source array, renderer, game or file read is used by cells().
"""
from shangqing_roof import emit_roof

def stairs(material,facing,half='bottom'):
    return f'minecraft:{material}_stairs[facing={facing},half={half},shape=straight,waterlogged=false]'

def slab(material,half='bottom'):
    return f'minecraft:{material}_slab[type={half},waterlogged=false]'

def emit_base(put,delta=0,revision=1,entry=False):
    assert delta in (0,4)
    def mx(x):return x+delta if x>18 else x
    def line(x1,x2,y,z,s,r):
        for x in range(mx(x1),mx(x2)+1):put(x,y,z,s,r)
    def rect(x1,x2,z1,z2,y,s,r):
        for z in range(z1,z2+1):line(x1,x2,y,z,s,r)
    # Site substrate is intentionally regularized; hidden random cobble in source
    # is not a reusable structural rule. Preserve actual perimeter and axis paths.
    rect(0,36,0,29,0,'dirt','site-ground')
    rect(0,36,0,29,1,'dirt','site-ground')
    rect(0,2,0,29,1,'cobblestone','site-paving')
    rect(34,36,0,29,1,'cobblestone','site-paving')
    for z in (0,1,29):line(0,36,1,z,'cobblestone','site-paving')
    for x1,x2 in ((0,14),(22,36)):line(x1,x2,1,0,'cracked_stone_bricks','site-paving')
    for z in (28,29):
        for x1,x2 in ((3,5),(31,33)):line(x1,x2,1,z,'cracked_stone_bricks','site-paving')
    rect(2,34,2,28,2,slab('stone_brick','double'),'platform')
    rect(6,30,6,24,2,slab('smooth_stone','double'),'floor')
    for z in (0,1):
        line(15,21,2,z,slab('stone_brick','double'),'axial-path')
        for x in (14,22):put(mx(x),2,z,slab('stone_brick'),'path-edge')
    line(8,28,2,29,slab('stone_brick','double'),'axial-path')
    for x in (7,29):put(mx(x),2,29,slab('stone_brick'),'path-edge')
    # Side walls have an outer red plane and a recessed white inner face.
    for z in range(5,26):
        for x in (4,5,31,32):
            put(mx(x),3,z,'stone','wall-foot')
            for y in range(4,7):put(mx(x),y,z,'red_wool' if x in (4,32) or y==4 else 'white_wool','wall-backing')
    for x1,x2 in ((4,14),(22,32)):
        for y in range(3,7):line(x1,x2,y,4,'stone' if y==3 else 'red_wool','rear-backing')
    for z in (5,25):
        for y in range(3,7):line(5,31,y,z,'stone' if y==3 else ('red_wool' if z==5 and y==4 else 'white_wool'),'wall-infill')
    # Column bases share the floor's full block elevation, without a low slab gap.
    axes=[5,7,11,15,21,25,29,31]
    inside=[7,11,15,21,25,29]
    for z in (5,25):
        for x in axes:
            put(mx(x),3,z,'cobblestone','column-base')
            for y in range(4,7):put(mx(x),y,z,'red_terracotta','lower-column')
    for z in (7,11,15,19,23):
        for x in (5,31):
            put(mx(x),3,z,'cobblestone','column-base')
            for y in range(4,7):put(mx(x),y,z,'red_terracotta','lower-column')
        for x in (inside if z!=15 else (7,29)):
            put(mx(x),3,z,'cobblestone','column-base')
            for y in range(4,9):put(mx(x),y,z,'red_terracotta','inner-column')
    # Existing raised rear floor/screen, not furnishing or invented decoration.
    for z in range(7,12):
        line(12,24,3,z,'chiseled_stone_bricks' if z==11 else 'stone','rear-floor-level')
    for z in (8,9,10):
        for x in (11,25):put(mx(x),3,z,'chiseled_stone_bricks','rear-floor-edge')
    for y in range(4,9):
        for x1,x2 in ((12,14),(16,20),(22,24)):
            line(x1,x2,y,7,'red_wool' if y in (5,8) else 'white_wool','rear-screen')
    # Front and back have distinct functions; never mirror the front fenestration.
    fence='minecraft:oak_fence[east=true,north=false,south=false,waterlogged=false,west=true]'
    for z in (5,25):
        columns=(list(range(6,31+delta,2)) if z==25 else list(range(16,21+delta,2)))
        for x in columns:
            for y in (5,6):put(x,y,z,fence,'window-lattice')
        mullions=([9,13]+list(range(17,20+delta,2))+[23+delta,27+delta] if z==25 else list(range(17,20+delta,2)))
        for x in mullions:
            for y in (5,6):put(x,y,z,'red_wool','window-mullion')
        for x in (list(range(12,25+delta,2)) if z==25 else list(range(16,21+delta,2))):
            facing='north' if z==25 else 'south'
            put(x,3,z,stairs('acacia',facing),'waist-sill-lower')
            put(x,4,z,stairs('acacia',facing,'top'),'waist-sill-upper')
        for x in (list(range(13,24+delta,2)) if z==25 else list(range(17,20+delta,2))):
            for y in (3,4):put(x,y,z,'red_wool','waist-pier')
    # Decorative ties are positioned on column axes, with color roles distinct.
    for z in (5,25):
        for x in range(5,32+delta):
            blue=x in [mx(v) for v in axes]
            s='blue_wool' if blue else ('green_wool' if x%2==0 else 'cyan_wool')
            if 17<=x<=19+delta:s='cyan_wool'
            put(x,7,z,s,'lower-painted-tie')
            put(x,8,z,'blue_wool' if x%2 else 'red_wool','bracket-root-band')
    for x in (5,31):
        for z in range(6,25):
            put(mx(x),7,z,'blue_wool' if z%4==3 else ('green_wool' if z%2==0 else 'cyan_wool'),'side-painted-tie')
            put(mx(x),8,z,'blue_wool' if z%2 else 'red_wool','side-bracket-root')
    for z,facing in ((4,'south'),(26,'north')):
        for x in range(5,32+delta,2):put(x,8,z,stairs('dark_oak',facing,'top'),'external-bracket-toe')
    for x,facing in ((4,'east'),(32,'west')):
        for z in range(5,26,2):put(mx(x),8,z,stairs('dark_oak',facing,'top'),'side-external-bracket-toe')
    for z,facing in ((6,'north'),(24,'south')):
        for x in (6,7,11,15,21,25,29,30):put(mx(x),8,z,'green_wool','inner-beam-contact')
        for x in (9,13,17,19,23,27):put(mx(x),8,z,stairs('dark_oak',facing,'top'),'inner-bracket-toe')
        if delta:
            for x in (19,21):put(x,8,z,stairs('dark_oak',facing,'top'),'inner-bracket-toe')
    for x,facing in ((6,'west'),(30,'east')):
        for z in (7,11,15,19,23):put(mx(x),8,z,'green_wool','side-inner-beam-contact')
        for z in (9,13,17,21):put(mx(x),8,z,stairs('dark_oak',facing,'top'),'side-inner-bracket-toe')
    if entry:
        c=18+delta//2
        for x in (c-2,c+2):
            for y in range(3,7):put(x,y,25,'red_terracotta','variant-door-jamb')
        for x in range(c-1,c+2):
            for y in range(3,6):put(x,y,25,'air','variant-open-portal')
            put(x,6,25,'red_wool','variant-door-lintel')
def cells(width_delta=0,open_entry=False,omit_marker=False):
    """Return ((x,y,z): (full_state,component_role)); only widths 0 and 4 tested."""
    if width_delta not in (0,4):raise ValueError('Only source-width and +4 are tested')
    result={}
    def put(x,y,z,state,role):
        state=state if ':' in state else 'minecraft:'+state
        old=result.get((x,y,z))
        if role in ('rear-floor-level','waist-pier') and old and old[1] in ('column-base','lower-column','inner-column'):return
        result[(x,y,z)]=(state,role)
    emit_base(put,width_delta,2,open_entry)
    emit_roof(put,width_delta,2)
    if omit_marker:
        c=18+width_delta//2
        for y in (12,13):put(c,y,25,'minecraft:air','intentional-marker-omission')
    return result

def emit_recipe(**parameters):
    """Construction-session adapter; preserve the direct cells() dictionary API."""
    return [{'xyz':list(q),'state':s,'owner':role} for q,(s,role) in sorted(cells(**parameters).items())]

def main():
    import argparse,json
    from pathlib import Path
    p=argparse.ArgumentParser();p.add_argument('--width-delta',type=int,choices=[0,4],default=0)
    p.add_argument('--open-entry',action='store_true');p.add_argument('--omit-marker',action='store_true')
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    model=cells(a.width_delta,a.open_entry,a.omit_marker)
    payload={'schema':'architecture-cells/1','source':'SQ-A source-derived relations',
      'parameters':{'width_delta':a.width_delta,'open_entry':a.open_entry,'omit_marker':a.omit_marker},
      'bounds':[[0,0,0],[36+a.width_delta,25,29]],
      'cells':[{'xyz':list(q),'state':s,'owner':r} for q,(s,r) in sorted(model.items())]}
    a.output.parent.mkdir(parents=True,exist_ok=True)
    a.output.write_text(json.dumps(payload,ensure_ascii=False,separators=(',',':')),'utf-8')
    print(json.dumps({'file':str(a.output),'emitted':len(model)}))

if __name__=='__main__':main()
