"""Source-derived, explicitly bounded double-eave reconstruction.

Coordinates are the Shangqing A crop. No source model is read by emit_roof.
This is a decomposed reconstruction, not proof of an independent historic design.
Only the central bay may widen by an even number of blocks; currently tested 0/4.
"""

def block(name): return 'minecraft:'+name
def slab(wood,kind='bottom'): return block(wood+'_slab[type='+kind+',waterlogged=false]')
def stair(wood,face,half='bottom'):
    return block(wood+'_stairs[facing='+face+',half='+half+',shape=straight,waterlogged=false]')

def emit_roof(put, width_delta=0, revision=1):
    if width_delta not in (0,4): raise ValueError('Only measured source and +4 central-bay variant are supported')
    if revision not in (1,2): raise ValueError('revision must be 1 or 2')
    W=36+width_delta; C=W//2
    cells={}
    def p(x,y,z,s,role):
        if y<9: raise ValueError('Roof must not overwrite the lower-body owner')
        cells[(int(x),int(y),int(z))]=(s,role)
    def flip(s,axis):
        a,b=('east','west') if axis=='x' else ('north','south')
        return s.replace(a,'TEMP').replace(b,a).replace('TEMP',b)
    def q(x,y,z,s,role):
        # Four-way mirror includes BlockState, not only coordinates.
        p(x,y,z,s,role)
        if x!=W-x:p(W-x,y,z,flip(s,'x'),role)
        if z!=30-z:
            p(x,y,30-z,flip(s,'z'),role)
            if x!=W-x:p(W-x,y,30-z,flip(flip(s,'x'),'z'),role)
    def front(x0,x1,y,z,s,role):
        for x in range(x0,x1+1):
            p(x,y,z,s,role)
            if z!=15:p(x,y,30-z,flip(s,'z'),role)
    def side(z0,z1,y,x,s,role):
        for z in range(z0,z1+1):
            p(x,y,z,s,role);p(W-x,y,z,flip(s,'x'),role)
    wood=block('dark_oak_planks'); terra=block('red_terracotta')
    trim=block('acacia_planks'); field=block('jungle_planks')
    gray=block('gray_terracotta'); white=block('white_wool')
    blue=block('blue_wool'); green=block('green_wool'); cyan=block('cyan_wool')
    axes=[7,11,15,21+width_delta,25+width_delta,29+width_delta]
    inside=axes[1:-1]
    def color(pos,ax):
        return blue if pos in ax else green if pos%2==0 else cyan
    # Actual upper continuations of the column and beam grid. No floor is inferred.
    for y in (9,10):
        for x in axes:
            for z in (7,11,19,23):
                if y==9 or z in (11,19):p(x,y,z,terra,'column-continuation')
        if y==9:
            for x in (7,W-7):p(x,y,15,terra,'column-continuation')
    for y,z in ((9,5),(10,7),(12,7),(12,11)):
        for x in range(7 if z>=7 else 5,W-(7 if z>=7 else 5)+1):
            front(x,x,y,z,color(x,axes+[5,W-5]),'colored-beam-band')
    for y,x in ((9,5),(10,7),(12,7)):
        for z in range(7 if x==7 else 5,24 if x==7 else 26):
            side(z,z,y,x,color(z,[5,7,11,15,19,23,25]),'colored-beam-band')
    # White drum wall above the low roof, broken at the supporting axes.
    for x in range(7,W-6):front(x,x,11,7,terra if x in axes else white,'upper-drum-wall')
    for z in range(7,24):side(z,z,11,7,terra if z in (7,11,15,19,23) else white,'upper-drum-wall')
    for x in inside:
        for z in range(8,12):
            front(x,x,11,z,color(z,[11]),'transverse-frame')
            front(x,x,13,z,color(z,[11]),'transverse-frame')
    # Lower roof support brackets: alternating overhangs between column axes.
    for x in range(7,W-6,2):
        front(x,x,9,6,wood if x in axes else stair('dark_oak','south'),'lower-inward-support')
        if x not in axes:front(x,x,9,7,stair('dark_oak','north','top'),'lower-inward-support')
    for z in range(7,24,2):
        side(z,z,9,6,wood if z in (7,11,15,19,23) else stair('dark_oak','east'),'lower-side-support')
        if z not in (7,11,15,19,23):side(z,z,9,7,stair('dark_oak','west','top'),'lower-side-support')

    def eave(off,y,upper=False):
        # Three shallow eave rows: colored lip, slope stair, full backing.
        for x in range(off+2,W-off-1):
            odd=x%2
            front(x,x,y-1,off,stair('dark_oak','south','top') if odd else slab('dark_oak','top'),'eave-underlap')
            front(x,x,y-1,off+1,wood if odd else slab('dark_oak','top'),'eave-underlap')
            front(x,x,y-1,off+2,wood if odd else stair('dark_oak','south','top'),'eave-underlap')
            front(x,x,y,off,slab('acacia'),'eave-colored-lip')
            front(x,x,y,off+1,stair('jungle','south'),'eave-surface')
            front(x,x,y,off+2,field,'eave-surface')
            front(x,x,y,off+3,wood if odd else stair('dark_oak','north','top'),'inner-eave-underlap')
            front(x,x,y,off+4,(stair('dark_oak','north','top') if upper else wood) if odd else slab('dark_oak','top'),'inner-eave-underlap')
        for z in range(off+2,29-off):
            odd=z%2
            side(z,z,y-1,off,stair('dark_oak','east','top') if odd else slab('dark_oak','top'),'side-eave-underlap')
            side(z,z,y-1,off+1,wood if odd else slab('dark_oak','top'),'side-eave-underlap')
            side(z,z,y-1,off+2,wood if odd else stair('dark_oak','east','top'),'side-eave-underlap')
            side(z,z,y,off,slab('acacia'),'side-colored-lip')
            side(z,z,y,off+1,stair('jungle','east'),'side-eave-surface')
            side(z,z,y,off+2,field,'side-eave-surface')
            side(z,z,y,off+3,wood if odd else stair('dark_oak','west','top'),'side-inner-underlap')
            side(z,z,y,off+4,(stair('dark_oak','west','top') if upper else wood) if odd else slab('dark_oak','top'),'side-inner-underlap')
        # Small 3x3 eave corner. Its solid diagonal prevents an open seam.
        for dx,dz,s in ((0,0,terra),(1,0,wood),(0,1,wood),(1,1,terra),
                        (2,0,trim),(0,2,trim),(2,1,field),(1,2,field),(2,2,terra)):
            q(off+dx,y,off+dz,s,'hip-corner-core')
        for dx,dz,s in ((1,1,terra),(2,1,slab('dark_oak','top') if upper else wood),
                       (1,2,slab('dark_oak','top') if upper else wood),(2,2,terra)):
            q(off+dx,y-1,off+dz,s,'hip-under-corner')
        q(off-1,y+1,off-1,slab('acacia','top'),'lifted-corner-tip')
        q(off-1,y+2,off-1,slab('acacia'),'lifted-corner-tip')
        for dx,dz,s in ((0,0,trim),(1,0,slab('acacia')),(0,1,slab('acacia')),
                        (1,1,trim),(2,2,trim),(3,3,trim)):
            q(off+dx,y+1,off+dz,s,'hip-cap')

    eave(2,10)
    # Low roof closes against the upper drum rather than becoming a flat deck.
    front(6,W-6,11,5,slab('jungle'),'lower-roof-shoulder')
    front(6,W-6,11,6,trim,'lower-drum-flashing')
    side(6,24,11,5,slab('jungle'),'lower-roof-shoulder')
    side(6,24,11,6,trim,'lower-drum-flashing')
    front(7,W-7,12,6,slab('acacia'),'lower-roof-top-lip')
    side(7,23,12,6,slab('acacia'),'lower-roof-top-lip')
    q(5,12,5,slab('acacia'),'lower-hip-cap')
    q(6,12,6,trim,'lower-hip-cap')

    # Upper bracket band and alternating beam ends.
    for z in (7,11,19,23):
        for x in range(7,W-6):p(x,13,z,blue if x%2 else block('red_wool'),'upper-bracket-band')
    for z in range(7,24):side(z,z,13,7,blue if z%2 else block('red_wool'),'upper-side-band')
    for x in range(7,W-6,2):
        front(x,x,13,6,stair('dark_oak','south','top'),'upper-bracket-projection')
        if x not in axes:
            for z in (8,12):front(x,x,13,z,stair('dark_oak','north','top'),'upper-inward-bracket')
            front(x,x,13,10,stair('dark_oak','south','top'),'upper-inward-bracket')
    for z in range(7,24,2):
        side(z,z,13,6,stair('dark_oak','east','top'),'upper-side-bracket')
        if z not in (7,11,19,23):side(z,z,13,8,stair('dark_oak','west','top'),'upper-inward-side-bracket')
    for x in inside:
        for z in range(12,19):p(x,13,z,color(z,[11,19]) if z in (12,13,17,18) else cyan,'transverse-frame')

    # Colored coffer plane and gray framing, a source-specific expression.
    for z in range(7,24):
        for x in range(7,W-6):
            if x in axes or z in (7,11,19,23):s=gray
            elif z%2==0:s=blue if x%2==0 else green
            else:s=green if x%2==0 else block('sponge')
            p(x,14,z,s,'ceiling-grid-source-expression')
    # Central raised opening is kept separate from the repetitive coffer field.
    for z in range(14,17):
        for x in range(C-1,C+2):p(x,14,z,block('air'),'central-opening-protected-air')
    for x in (C-1,C+1):front(x,x,14,13,stair('dark_oak','north','top'),'central-opening-neck')
    front(C-2,C-2,14,14,stair('dark_oak','west','top'),'central-opening-neck')
    front(C+2,C+2,14,14,stair('dark_oak','east','top'),'central-opening-neck')
    for z in (13,17):
        for x in range(C-2,C+3):p(x,15,z,blue if x%2==C%2 else green,'raised-central-ceiling')
    for z in (14,15,16):
        p(C-2,15,z,blue if z%2 else green,'raised-central-ceiling')
        p(C+2,15,z,blue if z%2 else green,'raised-central-ceiling')
    for x in (C-1,C+1):front(x,x,16,14,cyan,'central-neck')
    front(C,C,16,14,stair('dark_oak','north','top'),'central-neck')
    p(C-1,16,15,stair('dark_oak','west','top'),'central-neck')
    p(C+1,16,15,stair('dark_oak','east','top'),'central-neck')
    p(C,17,15,block('sponge'),'central-crown-source-expression')

    eave(4,15,True)
    # Upper face: two half-rise runs and the four steeper final runs.
    profile=((7,16,'slab'),(8,16,'full'),(9,17,'slab'),(10,17,'full'),
             (11,18,'stairs'),(12,19,'stairs'),(13,20,'stairs'),(14,21,'stairs'))
    for z,y,kind in profile:
        s=slab('jungle') if kind=='slab' else field if kind=='full' else stair('jungle','south')
        front(7 if z>=8 else 8,W-(7 if z>=8 else 8),y,z,s,'upper-main-slope')
    # Underside moves with the slope. Alternate half blocks with full ribs.
    for z,y in ((9,16),(11,17),(12,18),(13,19),(14,20)):
        front(7,7,y,z,terra,'gable-purlin-end')
        front(W-7,W-7,y,z,terra,'gable-purlin-end')
        for x in range(8,W-7):
            front(x,x,y,z,wood if x%2 else stair('dark_oak','north','top'),'slope-underlap-ribs')
    for x in range(8,W-7):front(x,x,16,10,stair('dark_oak','north','top') if x%2 else slab('dark_oak','top'),'slope-underlap-ribs')
    # Horizontal bearing beams plus transverse stacked frame.
    for y,z in ((15,9),(16,11),(18,13),(20,15)):
        front(9,W-9,y,z,gray,'roof-longitudinal-bearing')
    for x in inside:
        for y,z0 in ((15,11),(16,12),(17,13),(18,14),(19,15)):
            for z in range(z0,31-z0):p(x,y,z,gray,'roof-transverse-stack')
    front(10,W-10,21,15,gray,'ridge-bearing')

    # Side roof closes against vertical gable, with a three-row hip shoulder.
    for z in range(8,13):side(z,z,16,6,slab('acacia'),'side-hip-lip');side(30-z,30-z,16,6,slab('acacia'),'side-hip-lip')
    for z in range(13,18):side(z,z,16,7,slab('jungle'),'side-hip-surface')
    for z in range(12,19):side(z,z,16,8,trim,'gable-foot-flashing')
    for z in range(12,19):side(z,z,17,8,slab('acacia'),'gable-foot-lip')
    for z in range(8,13):side(z,z,15,6,trim,'hip-diagonal-band');side(30-z,30-z,15,6,trim,'hip-diagonal-band')
    for z in range(9,22):
        side(z,z,15,9,gray if z in (9,11,19,21) else white,'gable-low-fill')
    for y,z0 in ((16,12),(17,13),(18,14),(19,15)):
        for z in range(z0,31-z0):side(z,z,y,9,terra if y%2==0 or z==13 or z==17 else white,'gable-fill')
    # Exposed left/right purlin ends, gold accents and roofside red core.
    for y,z in ((16,11),(18,13),(20,15)):
        side(z,z,y,7,block('gold_block'),'gable-ornament')
        if z!=15:side(30-z,30-z,y,7,block('gold_block'),'gable-ornament')
        front(8,9,y,z,terra,'gable-beam-core');front(W-9,W-8,y,z,terra,'gable-beam-core')
    for y,z in ((16,9),(16,10),(17,11),(17,13),(18,12),(19,13),(19,15),(20,14),(21,15)):
        q(7,y,z,terra,'side-frame-ends')
    # Raised sloping borders; kept distinct from the tile pitch.
    for x in (9,W-9):
        for z,y in ((7,16),(8,16),(8,17),(9,17),(10,17),(10,18),(11,18),(12,19),(13,20),(14,21)):
            front(x,x,y,z,trim,'rake-raised-border')
        for z,y in ((7,17),(9,18)):front(x,x,y,z,slab('acacia'),'rake-raised-border')
        front(x,x,16,6,stair('acacia','south','top'),'rake-terminal')
        front(x,x,17,6,stair('acacia','north'),'rake-terminal')
        for z in range(11,15):front(x,x,z+8,z,stair('acacia','south'),'rake-steep-cap')
    for x,z,s in ((7,7,trim),(8,8,trim),(7,8,field),(7,9,slab('jungle')),(8,9,slab('jungle'))):
        q(x,16 if z<9 else 17,z,s,'upper-hip-shoulder')
    q(7,17,7,slab('acacia'),'upper-hip-tip-cap')
    # Central source crest and asymmetric main-roof surface ornament.
    front(8,W-8,22,15,trim,'main-ridge')
    for x,face in ((7,'east'),(W-7,'west')):
        p(x,22,15,stair('acacia',face),'ridge-end-finial')
        p(x,23,15,stair('acacia','west' if face=='east' else 'east'),'ridge-end-finial')
        p(x,24,15,stair('acacia',face),'ridge-end-finial')
    p(C-1,23,15,stair('acacia','east'),'ridge-center-crest')
    p(C,23,15,field,'ridge-center-crest')
    p(C+1,23,15,stair('acacia','west'),'ridge-center-crest')
    p(C,24,15,trim,'ridge-center-crest')
    for y,z,offsets,shape in ((16,23,[0],'slab'),(16,22,[-2,-1,1,2],'full'),
                             (17,21,[-4,-3,0,3,4],'slab'),(17,20,[-6,-5,-2,-1,1,2,5,6],'full'),
                             (18,19,[-4,-3,0,3,4],'stairs'),(19,18,[-2,-1,1,2],'stairs'),(20,17,[0],'stairs')):
        s=slab('acacia') if shape=='slab' else trim if shape=='full' else stair('acacia','north')
        for dx in offsets:p(C+dx,y,z,s,'front-roof-inlaid-motif')
    for y in (12,13):p(C,y,25,blue,'source-front-marker-unresolved')
    if revision>=2:
        # Difference-led correction 1: central band is a cyan focus, not the
        # periodic green filler. Its role is ornamental, not another support.
        for y,z in ((9,5),(10,7),(12,7),(12,11)):
            front(C,C,y,z,cyan,'central-bay-color-focus')
        # Correction 2: front surface owns the corner overlap. Blindly drawing
        # the side cornice last had cut holes into the backing and diagonal.
        for off,y in ((2,10),(4,15)):
            q(off+3,y,off+2,field,'corner-surface-priority')
            q(off+4,y,off+2,field,'corner-surface-priority')
            q(off+4,y,off+3,stair('dark_oak','north','top'),'corner-underlap-turn')
        q(5,10,5,terra,'lower-hip-diagonal-core')
        q(6,10,6,terra,'lower-hip-diagonal-core')
        q(7,15,8,terra,'upper-hip-diagonal-core')
        # Correction 3: the upper SIDE cornice has opposite rhythm from the
        # front. Preserve its local axis instead of a global odd/even recipe.
        for z in range(9,22):
            side(z,z,15,7,stair('dark_oak','west','top') if z%2 else wood,'upper-side-specific-underlap')
            side(z,z,15,8,slab('dark_oak','top') if z%2 else stair('dark_oak','west','top'),'upper-side-specific-underlap')
        # Correction 4: short-post levels alternate with horizontal beams.
        # Filling every intervening cell turns a legible frame into thick ribs.
        for x in inside:
            for y,z0 in ((15,12),(17,14)):
                for z in range(z0,31-z0):p(x,y,z,block('air'),'frame-negative-space')
        # Correction 5: local gable closing blocks follow the raised rake,
        # not a solid triangular fill, and meet the side hip at its lip.
        q(7,16,12,trim,'hip-rake-junction')
        q(8,17,8,trim,'hip-rake-junction')
        q(9,17,12,white,'gable-fill-under-rake')
        q(9,19,14,white,'gable-fill-under-rake')
        q(9,19,15,terra,'gable-central-post')
        q(8,21,15,terra,'gable-ridge-bearing')
        q(9,21,15,terra,'gable-ridge-bearing')
    for (x,y,z),(s,role) in sorted(cells.items()):
        put(x,y,z,s,role)
    return {'width':W+1,'depth':30,'height':26,'cells':len(cells),
            'rules':'two eave rings, measured upper slope, gable closure, frame axes, motifs',
            'scope':'source reconstruction and same-depth central bay +4 only'}
