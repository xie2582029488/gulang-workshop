"""已验证简单 Bedrock 坐标规则及逐面有符号 UV 采样。仅标准库，无文件写入。"""
import math


def reflect_pivot(p):
    return [-p[0], p[1], p[2]]


def reflect_rotation(r):
    return [-r[0], -r[1], r[2]]


def cube_bounds(origin, size):
    x, y, z = origin
    sx, sy, sz = size
    return [-x-sx, y, z], [-x, y+sy, z+sz]


def matmul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def matvec(a, p):
    return [sum(row[i] * p[i] for i in range(3)) for row in a]


def rotation(degrees):
    x, y, z = map(math.radians, degrees)
    cx, cy, cz = math.cos(x), math.cos(y), math.cos(z)
    sx, sy, sz = math.sin(x), math.sin(y), math.sin(z)
    rx = [[1, 0, 0], [0, cx, -sx], [0, sx, cx]]
    ry = [[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]]
    rz = [[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]]
    return matmul(matmul(rz, ry), rx)


def pivot_transform(pivot, degrees):
    r = rotation(degrees)
    rp = matvec(r, pivot)
    return r, [pivot[i] - rp[i] for i in range(3)]


def compose(parent, child):
    rp, tp = parent
    rc, tc = child
    rt = matvec(rp, tc)
    return matmul(rp, rc), [rt[i] + tp[i] for i in range(3)]


def transform_point(transform, point):
    r, t = transform
    p = matvec(r, point)
    return [p[i] + t[i] for i in range(3)]


def interior_pixel(start, end, position, uv_extent, image_extent):
    """UV 轴 start→end 的 position∈[0,1] 对应的源 PNG 索引。

    先缩放到实际图像坐标再取严格内部点；负向端点也不会读到相邻图集岛。
    拒绝退化/越界矩形，不暗中实现平铺。无抗锯齿，适合最近邻像素采样。
    """
    if not all(math.isfinite(x) for x in (start, end, position, uv_extent, image_extent)):
        raise ValueError('采样参数必须有限')
    if uv_extent <= 0 or image_extent <= 0 or int(image_extent) != image_extent:
        raise ValueError('UV 尺寸需为正、图像尺寸需为正整数')
    if not 0 <= position <= 1:
        raise ValueError('面内采样位置必须在 [0,1]')
    lo, hi = sorted((start, end))
    if lo < 0 or hi > uv_extent or lo == hi:
        raise ValueError('UV 区间退化或超出图像；平铺需单独实现')
    scale = image_extent / uv_extent
    a, b = start * scale, end * scale
    lower = math.nextafter(min(a, b), math.inf)
    upper = math.nextafter(max(a, b), -math.inf)
    if lower > upper:
        raise ValueError('UV 区间太窄，浮点数无法表示内部点')
    value = a * (1-position) + b * position
    value = min(upper, max(lower, value))
    return min(int(image_extent)-1, max(0, math.floor(value)))


def sample_indices(rect, local_uv, declared_size, image_size):
    """rect 为已确定方向的 [u0,v0,u1,v1]；返回 (x,y)，不负责面朝向转换。"""
    u0, v0, u1, v1 = rect
    return (interior_pixel(u0, u1, local_uv[0], declared_size[0], image_size[0]),
            interior_pixel(v0, v1, local_uv[1], declared_size[1], image_size[1]))
