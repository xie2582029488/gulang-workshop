"""Generate read-only Blockbench color-helper status code; never install or set lights."""
import argparse
from pathlib import Path
CODE="""(()=>{const p=Plugins.all.find(x=>x.id==='k4_color'),studio=!!window.K4PixelWorkbench;return {
 plugin:p?{id:p.id,version:p.version,installed:p.installed,disabled:p.disabled}:null,
 gray_mode_available:!!(BarItems.view_mode&&BarItems.view_mode.options&&BarItems.view_mode.options.gray),
 current_view:Project?Project.view_mode:null,
 capabilities:['grayscale-preview','value-readout','hue-shift-picker','palette-groups',...(studio?['interactive-3d-lighting','preset-palettes','normal-map-shading','protected-texture-bake']:[])],
 not_capabilities:['reference-image-light-recovery','automatic-uv-density-repair','multi-bounce-path-tracing'],
 note:'Screen grayscale may not be present in exported screenshots.'};})()"""
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--output',required=True,type=Path);a=p.parse_args()
 with a.output.open('x',encoding='utf8') as f:f.write(CODE)
 print(a.output)
if __name__=='__main__':main()
