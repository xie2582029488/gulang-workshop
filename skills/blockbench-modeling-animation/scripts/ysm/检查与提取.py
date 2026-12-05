"""只读检查 Bedrock 几何；显式选取子树并写入一个不存在的新文件。Python 3.10+。"""
import argparse
import copy
import json
from pathlib import Path
import struct


def read_geometry(path, identifier=None):
    if Path(path).suffix.lower() == '.ysm':
        raise ValueError('禁止直接解密 .ysm 总文件；请使用 YSMParser 自行解密，再提供明文几何 JSON 与贴图。')
    data = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    geometries = data.get('minecraft:geometry', [])
    if identifier is not None:
        geometries = [g for g in geometries if g.get('description', {}).get('identifier') == identifier]
    if len(geometries) != 1:
        raise ValueError('需唯一 minecraft:geometry；多几何时指定 --geometry identifier')
    return data, geometries[0]


def hierarchy(geometry):
    bones = geometry.get('bones', [])
    names = [b['name'] for b in bones]
    if len(names) != len(set(names)):
        raise ValueError('骨骼名重复，无法安全提取')
    by_name = dict(zip(names, bones))
    for name in names:
        seen = set()
        current = name
        while current is not None:
            if current in seen:
                raise ValueError(f'父子循环: {name}')
            if current not in by_name:
                raise ValueError(f'父骨骼不存在: {current}')
            seen.add(current)
            current = by_name[current].get('parent')
    return by_name


def descendants(by_name, roots):
    unknown = set(roots) - by_name.keys()
    if unknown:
        raise ValueError(f'未知骨骼: {sorted(unknown)}')
    selected = set(roots)
    while True:
        expanded = selected | {n for n, b in by_name.items() if b.get('parent') in selected}
        if expanded == selected:
            return selected
        selected = expanded


def extract(data, geometry, roots, excludes=()):
    if not roots:
        raise ValueError('提取必须显式指定至少一个根骨骼')
    by_name = hierarchy(geometry)
    selected = descendants(by_name, roots) - descendants(by_name, excludes)
    if not selected:
        raise ValueError('排除后无骨骼可提取')
    keep = set(selected)
    for name in selected:
        parent = by_name[name].get('parent')
        while parent is not None:
            keep.add(parent)
            parent = by_name[parent].get('parent')
    result_geometry = copy.deepcopy(geometry)
    result_geometry['bones'] = []
    for name, bone in by_name.items():
        if name in keep:
            item = copy.deepcopy(bone)
            if name not in selected:
                item.pop('cubes', None)
                # Preserve pivot/default/rotation data, but omit unrelated ancestor render meshes.
                item.pop('poly_mesh', None)
            result_geometry['bones'].append(item)
    result = copy.deepcopy(data)
    result['minecraft:geometry'] = [result_geometry]
    return result


def write_new(path, data):
    # Exclusive create: never replaces input, existing outputs or symlink targets.
    with Path(path).open('x', encoding='utf-8') as stream:
        json.dump(data, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def inspect(geometry, texture=None):
    by_name = hierarchy(geometry)
    desc = geometry.get('description', {})
    counts = {n: len(b.get('cubes', [])) for n, b in by_name.items()}
    totals = dict(counts)
    for n, count in counts.items():
        parent = by_name[n].get('parent')
        while parent is not None:
            totals[parent] += count
            parent = by_name[parent].get('parent')
    report = {
        'identifier': desc.get('identifier'), 'bones': len(by_name),
        'cubes': sum(counts.values()),
        'declared_uv_size': [desc.get('texture_width'), desc.get('texture_height')],
        'bone_details': [{'name': n, 'parent': b.get('parent'), 'cubes': counts[n],
                          'subtree_cubes': totals[n]} for n, b in by_name.items()],
        'warnings': [],
    }
    cubes = [c for b in by_name.values() for c in b.get('cubes', [])]
    if any('poly_mesh' in b for b in by_name.values()):
        report['warnings'].append('存在 poly_mesh；不属于纯 Cube，需要单独确认')
    if any('mirror' in b for b in by_name.values()) or any('mirror' in c for c in cubes):
        report['warnings'].append('存在 mirror 字段；使用原生 codec 核对镜像 UV')
    if texture:
        with Path(texture).open('rb') as stream:
            header = stream.read(24)
        if len(header) != 24 or header[:8] != b'\x89PNG\r\n\x1a\n' or header[12:16] != b'IHDR':
            raise ValueError('--texture 需为 PNG；本脚本只读取 PNG 尺寸，不解码图像')
        width, height = struct.unpack('>II', header[16:24])
        uv_width, uv_height = report['declared_uv_size']
        if not uv_width or not uv_height or uv_width < 0 or uv_height < 0:
            raise ValueError('UV 声明尺寸无效')
        report['png_size'] = [width, height]
        report['image_pixels_per_uv_unit'] = [width / uv_width, height / uv_height]
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('geometry_file', type=Path)
    parser.add_argument('--geometry', help='description.identifier')
    parser.add_argument('--texture', type=Path)
    parser.add_argument('--root', action='append', default=[], help='子树根，可重复')
    parser.add_argument('--exclude', action='append', default=[], help='排除子树，可重复')
    parser.add_argument('--output', type=Path, help='不存在的新文件；父文件夹需已存在')
    args = parser.parse_args()
    try:
        data, geometry = read_geometry(args.geometry_file, args.geometry)
        if args.output and not args.root:
            raise ValueError('--output 需配合 --root，避免无意导出整模')
        if args.exclude and not args.root:
            raise ValueError('--exclude 需配合 --root')
        if args.root:
            data = extract(data, geometry, args.root, args.exclude)
            geometry = data['minecraft:geometry'][0]
        report = inspect(geometry, args.texture)
        if args.output:
            write_new(args.output, data)
            report['new_output'] = str(args.output.resolve())
        print(json.dumps(report, ensure_ascii=False, indent=2))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(2, f'检查失败: {exc}\n')


if __name__ == '__main__':
    main()
