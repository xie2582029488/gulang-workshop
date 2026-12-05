"""Read-only comparison of an approved Cube group and its used texture pixels.

Checks recursive membership, ancestor transforms, geometry, face/UV data and RGBA
within enabled UV rectangles. Does not prove neighboring neck contact or silhouette.
Does not connect to MCP. Requires Pillow and numpy. Report must be a new path.
"""
import argparse, base64, copy, hashlib, io, json, math
from pathlib import Path
import numpy as np
from PIL import Image


def region(model, group):
    registry = {g['uuid']: g for g in model.get('groups', [])}
    matches = []
    def walk(nodes, chain):
        for node in nodes:
            if isinstance(node, str):
                continue
            g = {**registry.get(node.get('uuid'), {}), **node}
            path = chain + [g]
            if g.get('uuid') == group or g.get('name') == group:
                matches.append((g, path))
            walk(g.get('children', []), path)
    walk(model.get('outliner', []), [])
    if len(matches) != 1:
        raise ValueError(f'Group must resolve uniquely: {group}, matches={len(matches)}')
    root, chain = matches[0]
    ids = []; transforms = []
    def collect(g):
        transforms.append({k:g.get(k) for k in ['uuid','origin','rotation','scale']})
        for node in g.get('children', []):
            if isinstance(node, str): ids.append(node)
            else: collect({**registry.get(node.get('uuid'), {}), **node})
    collect(root)
    ancestor = [{k:g.get(k) for k in ['uuid','origin','rotation','scale']} for g in chain[:-1]]
    byid = {e['uuid']: e for e in model['elements']}
    if len(ids) != len(set(ids)) or not set(ids) <= byid.keys():
        raise ValueError('Repeated or missing group member')
    textures = model.get('textures', []); decoded = {}
    def texture(ref):
        matches = [i for i,t in enumerate(textures) if t.get('uuid') == ref]
        idx = matches[0] if len(matches) == 1 else int(ref)
        if idx < 0 or idx >= len(textures): raise ValueError('Invalid texture reference')
        t = textures[idx]
        if idx not in decoded:
            if not t.get('source','').startswith('data:image/png;base64,'):
                raise ValueError('Protected pixels require embedded PNG')
            decoded[idx] = np.asarray(Image.open(io.BytesIO(base64.b64decode(t['source'].split(',')[1]))).convert('RGBA'))
        return t, decoded[idx]
    elements = {}; pixels = {}; full = {}
    for uid in ids:
        e = copy.deepcopy(byid[uid])
        if e.get('type','cube') != 'cube': raise ValueError('This tool supports Cube regions')
        for side, face in e.get('faces', {}).items():
            ref = face.get('texture')
            if ref is None: continue
            t, a = texture(ref)
            uw = t.get('uv_width', model.get('resolution',{}).get('width',a.shape[1]))
            uh = t.get('uv_height', model.get('resolution',{}).get('height',a.shape[0]))
            if uw <= 0 or uh <= 0: raise ValueError('Invalid UV dimensions')
            x,y,u,v = face['uv']; xs = sorted([x*a.shape[1]/uw,u*a.shape[1]/uw]); ys = sorted([y*a.shape[0]/uh,v*a.shape[0]/uh])
            if xs[0]<0 or ys[0]<0 or xs[1]>a.shape[1]+1e-6 or ys[1]>a.shape[0]+1e-6: raise ValueError('UV out of bounds')
            tile = a[math.floor(ys[0]):math.ceil(ys[1]-1e-9),math.floor(xs[0]):math.ceil(xs[1]-1e-9)]
            if not tile.size: raise ValueError('Empty protected UV rectangle')
            key = uid+'/'+side
            pixels[key] = [list(tile.shape),hashlib.sha256(tile.tobytes()).hexdigest()]
            full[key] = hashlib.sha256(t['source'].encode()).hexdigest()
            face['texture'] = 'enabled'  # Permit index relocation, not changes in pixels/UV.
        for k in ['selected','locked','color']: e.pop(k,None)
        elements[uid] = e
    return {'ids':ids,'transforms':ancestor+transforms,'elements':elements,'pixels':pixels,'full_atlases':full}


def compare(baseline, candidate, group, strict_atlas=False):
    a = region(baseline, group); b = region(candidate, group)
    added = sorted(set(b['ids'])-set(a['ids'])); removed = sorted(set(a['ids'])-set(b['ids']))
    changed = sorted(u for u in set(a['ids'])&set(b['ids']) if a['elements'][u]!=b['elements'][u])
    pixels = sorted(k for k in set(a['pixels'])|set(b['pixels']) if a['pixels'].get(k)!=b['pixels'].get(k))
    atlas_equal = a['full_atlases']==b['full_atlases']
    transforms_equal = a['transforms']==b['transforms']
    valid = not (added or removed or changed or pixels) and transforms_equal and (atlas_equal or not strict_atlas)
    return {'valid':valid,'protected_cubes':len(a['ids']),'added':added,'removed':removed,
            'changed_elements':changed,'changed_face_pixels':pixels,'group_transforms_equal':transforms_equal,
            'full_atlases_equal':atlas_equal,'strict_atlas':strict_atlas,
            'limits':'Does not validate adjacent support blocks, contact, animation or silhouette.'}


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('baseline',type=Path);p.add_argument('candidate',type=Path);p.add_argument('--group',required=True);p.add_argument('--strict-atlas',action='store_true');p.add_argument('--report',type=Path);a=p.parse_args()
    if a.report and (a.report.exists() or a.report.resolve() in [a.baseline.resolve(),a.candidate.resolve()]):p.error('Report must be a new separate file')
    try:r=compare(json.loads(a.baseline.read_text('utf-8-sig')),json.loads(a.candidate.read_text('utf-8-sig')),a.group,a.strict_atlas)
    except (ValueError,KeyError,TypeError) as e:p.error(str(e))
    text=json.dumps(r,ensure_ascii=False,indent=2)
    if a.report:a.report.write_text(text,encoding='utf8')
    print(text);raise SystemExit(0 if r['valid'] else 1)


if __name__=='__main__':main()
