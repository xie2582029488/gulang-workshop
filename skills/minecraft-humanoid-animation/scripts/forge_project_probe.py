"""Read-only static project probe; evidence is not resolved runtime compatibility.

Python 3 standard library. No Gradle execution, dependency installation or game access.
An absent dependency in this bounded scan is unknown, not proof of absence.
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path

NAMES = {'build.gradle', 'build.gradle.kts', 'gradle.properties', 'libs.versions.toml',
         'mods.toml', 'neoforge.mods.toml', 'fabric.mod.json', 'pack.mcmeta'}
EXCLUDE = {'.git', '.gradle', 'build', 'out', 'node_modules', '.idea', '__pycache__'}
LIBRARIES = {
    'kosmx_playeranimator': r'(?:dev\.kosmx\.player-anim|dev\.kosmx\.playerAnim|player-animation-lib|playeranimator)',
    'modern_pal': r'(?:com\.zigythebird\.playeranim|playeranimationlib|PlayerAnimationLibrary)',
    'more_rotation': r'(?:more[_-]?rotation|PlayerAnimationLibraryMoreRotation)',
    'epic_fight': r'(?:epicfight|epic-fight)',
    'geckolib': r'(?:geckolib)',
    'emf': r'(?:entity_model_features|entity-model-features)',
}


def analyze(files: dict[str, str]) -> dict:
    """Analyze supplied relative-path -> UTF-8 text snapshots without mutation."""
    evidence = []
    forge_versions, minecraft_versions, loaders = set(), set(), set()
    declarations = {}
    for path, text in sorted(files.items()):
        for no, line in enumerate(text.splitlines(), 1):
            clean = line.strip()
            if not clean or clean.startswith(('#', '//', '/*', '*')):
                continue
            item = {'path': path, 'line': no, 'text': clean[:600]}
            if path.endswith('gradle.properties'):
                prop = re.match(r'(minecraft_version|forge_version)\s*=\s*([^\s#]+)', clean)
                if prop:
                    declarations[prop[1]] = prop[2]
                    evidence.append(dict(item, kind='version_property'))
                    (minecraft_versions if prop[1] == 'minecraft_version' else forge_versions).add(prop[2])
            for mc, forge in re.findall(r'net\.minecraftforge:forge:(\d+\.\d+(?:\.\d+)?)-(\d+(?:\.\d+)*)', line):
                minecraft_versions.add(mc)
                forge_versions.add(forge)
                loaders.add('forge')
                evidence.append(dict(item, kind='forge_coordinate'))
            if 'net.minecraftforge' in line or re.search(r'modLoader\s*=\s*[\"\']javafml', line):
                loaders.add('forge_candidate')
                evidence.append(dict(item, kind='forge_marker'))
            if path.endswith(('neoforge.mods.toml',)) or 'net.neoforged' in line:
                loaders.add('neoforge')
                evidence.append(dict(item, kind='neoforge_marker'))
            for name, pattern in LIBRARIES.items():
                if re.search(pattern, line, re.I):
                    evidence.append(dict(item, kind='library', library=name))
        if path.endswith('fabric.mod.json'):
            loaders.add('fabric')
            evidence.append({'path': path, 'line': 1, 'text': 'fabric.mod.json present', 'kind': 'fabric_marker'})
    libraries = sorted({e['library'] for e in evidence if e['kind'] == 'library'})
    warnings = ['Static bounded scan only: comments, conditional dependencies, version catalogs and runtime mods can differ.',
                'No dependency was resolved, downloaded or executed; absent evidence means unknown.']
    if len(minecraft_versions) > 1 or len(forge_versions) > 1:
        warnings.append('Conflicting version declarations: choose the intended module and resolve its actual configuration.')
    if 'modern_pal' in libraries or 'more_rotation' in libraries:
        warnings.append('Modern PAL/MoreRotation is not a verified Forge 1.20.1 dependency; do not mix com.zigythebird and dev.kosmx APIs.')
    if 'epic_fight' in libraries and 'kosmx_playeranimator' in libraries:
        warnings.append('Multiple player pose owners detected: define ownership; do not blindly stack hooks.')
    matches = minecraft_versions == {'1.20.1'} and bool(forge_versions) and all(v.startswith('47.') for v in forge_versions)
    route = 'forge1201_candidate' if matches and not ({'fabric', 'neoforge'} & loaders) else 'needs_version_confirmation'
    return {'schema': 'mc-humanoid-project-probe/1', 'scope': 'static_declarations_only',
            'minecraft_declared': sorted(minecraft_versions), 'forge_declared': sorted(forge_versions),
            'loader_markers': sorted(loaders), 'libraries_evidenced': libraries,
            'route': route, 'evidence': evidence, 'warnings': warnings,
            'not_verified': ['resolved_dependencies', 'runtime_mods', 'player_renderer_owner', 'build', 'gameplay']}


def collect(project: Path) -> dict[str, str]:
    """Read bounded config files (depth <= 6), skipping symlinks and generated trees."""
    files = {}
    def walk(folder, depth):
        if depth > 6:
            return
        for child in sorted(folder.iterdir()):
            if child.is_symlink():
                continue
            if child.is_dir():
                if child.name not in EXCLUDE:
                    walk(child, depth + 1)
            elif child.name in NAMES:
                if len(files) >= 200 or child.stat().st_size > 1_000_000:
                    raise ValueError('configuration scan limit exceeded; select a smaller module')
                files[child.relative_to(project).as_posix()] = child.read_text(encoding='utf-8-sig')
    walk(project, 0)
    return files


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project', required=True, help='Explicit existing project directory')
    parser.add_argument('--output', help='Exclusive-create report; omit for stdout')
    args = parser.parse_args(argv)
    try:
        project = Path(args.project).resolve(strict=True)
        if not project.is_dir():
            raise ValueError('project must be a directory')
        report = analyze(collect(project))
        report['project'] = str(project)
        text = json.dumps(report, ensure_ascii=False, indent=2) + '\n'
        if args.output:
            with Path(args.output).open('x', encoding='utf-8', newline='\n') as output:
                output.write(text)
        else:
            print(text, end='')
        return 0
    except (OSError, ValueError, UnicodeError) as error:
        print(f'forge_project_probe: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
