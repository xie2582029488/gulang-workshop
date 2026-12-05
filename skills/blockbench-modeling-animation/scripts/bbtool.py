"""Discover unified tools and dispatch an explicit operation with original arguments."""
import argparse,json,subprocess,sys
from pathlib import Path

TOOLS={
 'options':('project_options.py','01 工程'), 'mcp':('mcp_client.py','01 工程'),
 'diff':('compare_snapshots.py','01 工程'), 'materials':('material_inventory.py','03 外观'),
 'manual-guard':('manual_edit_guard.py','01 工程'),
 'surface':('surface_tools.py','02 几何'), 'hidden':('prune_hidden_cubes.py','02 几何'),
 'pixel':('pixel_material.py','03 外观'), 'compact':('compact_model.py','03 外观'),
 'atlas':('bbmodel_tools.py','03 外观'), 'protect':('check_protected_region.py','04 绑定'),
 'audit':('model_audit.py','06 核验'), 'weapon-audit':('weapon_audit.py','06 核验'),
 'creature-audit':('creature_audit.py','06 核验'), 'style-audit':('style_audit.py','06 核验'),
 'palette':('palette_audit.py','03 外观'), 'ysm':('ysm/检查与提取.py','01 工程'),
 'lighting':('lighting_plan.py','03 默认绘制'), 'reference':('reference_templates.py','02 只读教学'),
 'color-helper':('color_helper.py','03 默认绘制'),
 'package':('package_skill.py','06 交付')}

def main():
 p=argparse.ArgumentParser(description=__doc__);sp=p.add_subparsers(dest='op',required=True)
 sp.add_parser('list');q=sp.add_parser('run',add_help=False);q.add_argument('tool',choices=TOOLS);q.add_argument('args',nargs=argparse.REMAINDER)
 a=p.parse_args()
 if a.op=='list':
  print(json.dumps({'commands':{k:{'script':v[0],'module':v[1]} for k,v in TOOLS.items()},
    'libraries':['cube_math.py','wing_surface_utils.py','compare_native.py','motion_math.py'],
    'blender_only':['simplify_mesh_regions.py']},ensure_ascii=False,indent=2));return
 args=a.args[1:] if a.args[:1]==['--'] else a.args
 raise SystemExit(subprocess.call([sys.executable,'-X','utf8','-B',str(Path(__file__).parent/TOOLS[a.tool][0]),*args]))
if __name__=='__main__':main()
