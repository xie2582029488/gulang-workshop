"""Normalize legacy nested vs current split Blockbench group serialization only."""
import copy
from compare_snapshots import compare
def normalized(m):
 m=copy.deepcopy(m);by={g['uuid']:g for g in m.get('groups',[])};out=[]
 def walk(nodes):
  result=[]
  for node in nodes:
   if isinstance(node,str):result.append(node);continue
   uid=node['uuid'];g={**by.get(uid,{}),**node}
   out.append({'uuid':uid,'name':g.get('name'),'origin':g.get('origin',[0,0,0]),'rotation':g.get('rotation',[0,0,0]),'visibility':g.get('visibility',True),'export':g.get('export',True),'mirror_uv':g.get('mirror_uv',False)})
   result.append({'uuid':uid,'children':walk(node.get('children',[]))})
  return result
 m['outliner']=walk(m.get('outliner',[]));m['groups']=sorted(out,key=lambda g:g['uuid']);return m
def compare_native(a,b):return compare(normalized(a),normalized(b))
