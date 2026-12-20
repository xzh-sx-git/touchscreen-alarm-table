#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
根据项目 Alarm.h + iodefine.h 自动生成 baojin.xml 报警文件。

==== 用法 ====
    python generate_baojin_xml.py [项目根目录] [-o 输出]
    python generate_baojin_xml.py . --dry-run       # 预览

==== 移植 ====
    拷贝本脚本到任意同类项目根目录，执行即可。
    要求: 项目中存在 Alarm.h（报警宏）和 iodefine.h（轴定义）。

==== 地址映射 ====
    ErrorCode[u32;20] @ Modbus 390, 每个 u32 = 2 个寄存器。
      Level 1 → ErrorCode[0..3]   390..397
      Level 2 → ErrorCode[4..7]   398..405
      Level 3 → ErrorCode[8..11]  406..413
      Level 4 → ErrorCode[12..15] 414..421
    公式: addr = 390 + ((level-1)*4 + word) * 2
    变量名: D{addr}_{bit}  (bit≥16 进位到 addr+1)

==== 轴报警 bit 溢出 ====
    ALM3_NLimit_E(a) 的 a 是轴号，直接填入 bit 位。
    a > 31 时脚本自动进位 word+1, bit-32，并给出警告。

==== 轴报警自动补充 ====
    Alarm.h 未定义轴限位/轴报警参数化宏时，按标准排布自动补出:
      ALM3_NLimit_E(a)     3, 0, a    负限位报警  bit=轴号（1 起）
      ALM3_PLimit_E(a)     3, 1, a-1  正限位报警  bit=轴号-1（轴1→L3.1.0）
      ALM4_Axis_Alarm_E(a) 4, 0, a    轴报警      bit=轴号（1 起）
    bit 基准与固件 AlarmSetBit(3,0,i+1) / (3,1,i) / (4,0,i+1) 调用一致。
    已显式定义（任一同族宏存在）的族不会重复生成。
"""

import hashlib
import os, re, sys, argparse, shutil, tempfile
import xml.etree.ElementTree as ET
from typing import List, Dict, Tuple, Optional, Callable
from collections import Counter, defaultdict
from dataclasses import dataclass, field


# ╔══════════════════════════════════════════════════════════════╗
# ║              可配置：参数化宏 → 报警描述映射                  ║
# ╚══════════════════════════════════════════════════════════════╝
#
# 键 = 宏名去掉 "ALMx_" 前缀后的部分 (如 ALM3_NLimit_E → NLimit_E)
# 值 = 对应中文报警描述（不含轴名，轴名由脚本自动从 iodefine.h 提取并拼接）
#
# 移植到其他项目时，按实际宏名修改此表即可。

PARAM_MACRO_DESC = {
    # 限位类
    'NLimit_E':      '负限位报警',
    'PLimit_E':      '正限位报警',
    # 复位类
    'RESET_E':       '复位超时',
    # 轴驱动器报警
    'Axis_Alarm_E':  '轴报警',
}

# 模糊匹配：宏名包含这些关键词时自动推断描述（不区分大小写）
PARAM_MACRO_FUZZY = [
    ('nlimit',    '负限位报警'),
    ('plimit',    '正限位报警'),
    ('neglimit',  '负限位报警'),
    ('poslimit',  '正限位报警'),
    ('reset',     '复位超时'),
    ('axis_alarm','轴报警'),
    ('axalarm',   '轴报警'),
    ('servo',     '伺服报警'),
]

# ╔══════════════════════════════════════════════════════════════╗
# ║           自动补充：缺失的轴报警族 → 标准排布生成             ║
# ╚══════════════════════════════════════════════════════════════╝
#
# Alarm.h 没有定义某族轴报警宏时（也没有同族的固定宏），
# 按标准排布自动补出参数化宏，再随其他宏一起展开。
#
# bit 基准按族区分（与固件调用点一致）:
#   NLimit_E / Axis_Alarm_E: bit = 轴号（1 起，bit0 被 ShouldRst/Reboot 占用）
#   PLimit_E:                bit = 轴号-1（轴1→L3.1.0，32 轴刚好占满该字）
#
# 已有宏命中 name_keys（宏名）或 desc_keys（描述）任一关键词时，
# 视为该族已显式定义（手写固定宏或参数化宏均可），跳过自动生成。
#
# 注意: RESET_E（轴找零点超时）不自动生成——
#       多个工程在 L3 word 2 段手写了急停/锁机等固定宏，自动补必撞地址。

AUTO_AXIS_MACRO_FAMILIES = [
    dict(key='NLimit_E', macro='ALM3_NLimit_E', level=3, word=0,
         desc='负限位报警',
         name_keys=('nlimit', 'neglimit'),
         desc_keys=('负限位',)),
    dict(key='PLimit_E', macro='ALM3_PLimit_E', level=3, word=1,
         desc='正限位报警', bit_offset=-1,
         name_keys=('plimit', 'poslimit'),
         desc_keys=('正限位',)),
    dict(key='Axis_Alarm_E', macro='ALM4_Axis_Alarm_E', level=4, word=0,
         desc='轴报警',
         name_keys=('axis_alarm', 'axalarm', 'servo'),
         desc_keys=('轴报警', '伺服')),
]


# ============================================================
# 1. 工具函数
# ============================================================

def find_file(root: str, name: str) -> Optional[str]:
    """递归搜索文件（精确匹配）。"""
    for dirpath, _, filenames in os.walk(root):
        for f in filenames:
            if f == name:
                return os.path.join(dirpath, f)
    return None


def find_alarm_headers(root: str) -> List[str]:
    """不区分大小写搜索所有报警头文件 (alarm*.h)。按文件名排序。"""
    results = []
    pattern = re.compile(r'^alarm.*\.h$', re.IGNORECASE)
    for dirpath, _, filenames in os.walk(root):
        for f in filenames:
            if pattern.match(f):
                results.append(os.path.join(dirpath, f))
    return sorted(results, key=lambda p: os.path.basename(p).lower())


def read_file_with_encoding(filepath: str) -> Tuple[str, str]:
    """读取文本并返回 ``(内容, 编码名称)``。"""
    with open(filepath, 'rb') as f:
        data = f.read()

    if data.startswith(b'\xef\xbb\xbf'):
        return data.decode('utf-8-sig'), 'UTF-8 BOM'
    if data.startswith((b'\xff\xfe', b'\xfe\xff')):
        return data.decode('utf-16'), 'UTF-16'
    if not data or all(b < 0x80 for b in data):
        return data.decode('ascii'), 'ASCII'

    for enc, label in [('utf-8', 'UTF-8'), ('gb18030', 'GB2312/GBK')]:
        try:
            return data.decode(enc), label
        except UnicodeDecodeError:
            continue
    raise RuntimeError(f"无法识别文件编码: {filepath}")


def read_file(filepath: str) -> str:
    """按检测到的实际编码读取文本。"""
    return read_file_with_encoding(filepath)[0]


def file_fingerprint(path: str) -> Dict:
    """返回可用于预览复核的稳定文件指纹。"""
    absolute = os.path.abspath(path)
    if not os.path.exists(absolute):
        return {'exists': False}
    if not os.path.isfile(absolute):
        return {'exists': True, 'is_file': False}
    digest = hashlib.sha256()
    with open(absolute, 'rb') as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b''):
            digest.update(chunk)
    stat = os.stat(absolute)
    return {
        'exists': True,
        'is_file': True,
        'size': stat.st_size,
        'mtime_ns': stat.st_mtime_ns,
        'sha256': digest.hexdigest(),
    }


def clean_comment(comment: str) -> str:
    """
    从注释中提取纯报警描述文本。
    移除 Modbus 地址标记 (390.00, 406.0a)、临时标记 (--xxx)、尾部编号 (---1)。
    """
    c = comment.strip()
    c = re.sub(r'\d{3}\s*\.\s*[0-9a-fA-F]{1,2}', '', c)   # 地址 (含 hex bit 如 0a)
    c = re.sub(r'\s*-{2,}\s*.*$', '', c)                # --临时修改 等
    c = re.sub(r'\s+', ' ', c)
    return c.strip(' \t-—，,。.')


def addr_from_comment(comment: str) -> Optional[Tuple[int, int]]:
    """从注释解析 Modbus 地址 (如 "412.15"→(412,15), "406.0a"→(406,0))。"""
    m = re.search(r'(\d{3})\s*\.\s*([0-9a-fA-F]{1,2})', comment)
    if m:
        addr = int(m.group(1))
        bit_str = m.group(2)
        # 含 a-f 按 hex 解析 (0a→10), 否则按十进制
        bit = int(bit_str, 16) if re.search(r'[a-fA-F]', bit_str) else int(bit_str)
        return (addr, bit)
    return None


# ============================================================
# 2. 解析 Alarm.h
# ============================================================

RE_PARAM = re.compile(
    r'#define\s+(\w+)\((\w+)\)\s+(\d+)\s*,\s*(\d+)\s*,\s*'
    r'(.+?)'          # bit expression (non-greedy): n / a / 9 + a
    r'\s*(?://\s*(.*))?$'
)
RE_FIXED = re.compile(
    r'#define\s+(\w+)\s+(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*'
    r'(?://\s*(.*))?'
)


def _infer_param_desc(macro_name: str, comment: str) -> str:
    """
    为参数化宏推断报警描述。

    优先级: 精确匹配表 > 模糊匹配 > 注释文本 > 宏名本身
    """
    # 去掉 ALMx_ 前缀得到 base
    base = re.sub(r'^ALM\d_', '', macro_name)

    # 1) 精确匹配
    if base in PARAM_MACRO_DESC:
        return PARAM_MACRO_DESC[base]

    # 2) 模糊匹配
    base_lower = base.lower()
    for keyword, desc in PARAM_MACRO_FUZZY:
        if keyword in base_lower:
            return desc

    # 3) 使用注释
    cleaned = clean_comment(comment)
    if cleaned:
        return cleaned

    # 4) 宏名美化
    return base.replace('_', ' ')


def parse_alarm_macros(path: str) -> List[Dict]:
    """解析 Alarm.h，返回报警宏列表。"""
    macros = []
    content = read_file(path)

    for line_no, line in enumerate(content.split('\n'), 1):
        s = line.strip()
        if not s or s.startswith('//'):
            continue

        # 参数化宏
        m = RE_PARAM.match(s)
        if m:
            name, pname = m.group(1), m.group(2)
            level, word = int(m.group(3)), int(m.group(4))
            raw_bit_expr = m.group(5).strip()
            raw = (m.group(6) or '').strip()

            # 解析 bit 表达式: 可能是 'param' 或 '9 + param'
            bit_offset = 0
            if raw_bit_expr == pname:
                bit_offset = 0
            else:
                offset_m = re.match(
                    r'(\d+)\s*\+\s*' + re.escape(pname), raw_bit_expr)
                if offset_m:
                    bit_offset = int(offset_m.group(1))

            macros.append(dict(
                name=name, level=level, word=word,
                bit='param', param=pname, is_param=True,
                bit_offset=bit_offset,
                desc=_infer_param_desc(name, raw),
                comment_addr=addr_from_comment(raw),
                source_file=os.path.abspath(path),
                source_line=line_no,
            ))
            continue

        # 固定宏
        m = RE_FIXED.match(s)
        if m:
            name = m.group(1)
            level, word, bit = int(m.group(2)), int(m.group(3)), int(m.group(4))
            raw = (m.group(5) or '').strip()
            desc = clean_comment(raw) or name
            macros.append(dict(
                name=name, level=level, word=word,
                bit=bit, param=None, is_param=False,
                desc=desc,
                comment_addr=addr_from_comment(raw),
                source_file=os.path.abspath(path),
                source_line=line_no,
            ))

    return macros


def analyze_alarm_header(path: str) -> Dict:
    """返回状态区所需的编码、宏类型和未识别定义摘要。"""
    content, encoding = read_file_with_encoding(path)
    macros = parse_alarm_macros(path)
    parsed_names = Counter(m['name'] for m in macros)
    skipped_names = []

    for line in content.splitlines():
        s = line.strip()
        m = re.match(r'#define\s+(ALM\w*)', s, re.IGNORECASE)
        if not m:
            continue
        name = m.group(1)
        if parsed_names[name] > 0:
            parsed_names[name] -= 1
        else:
            skipped_names.append(name)

    return {
        'encoding': encoding,
        'macros': len(macros),
        'fixed': sum(1 for m in macros if not m['is_param']),
        'param': sum(1 for m in macros if m['is_param']),
        'skipped': len(skipped_names),
        'skipped_names': skipped_names,
        'missing_axis_families': missing_axis_families(macros),
    }


# ---- 轴报警族自动补充 ----

def _macro_in_family(m: Dict, fam: Dict) -> bool:
    """已有宏是否属于该报警族（宏名或描述包含族关键词）。"""
    name = (m.get('name') or '').lower()
    if any(key in name for key in fam['name_keys']):
        return True
    desc = m.get('desc') or ''
    return any(key_str in desc for key_str in fam['desc_keys'])


def missing_axis_families(macros: List[Dict]) -> List[str]:
    """返回 Alarm.h 中未定义的轴报警族 key 列表。"""
    return [fam['key'] for fam in AUTO_AXIS_MACRO_FAMILIES
            if not any(_macro_in_family(m, fam) for m in macros)]


def synthesize_axis_macros(macros: List[Dict],
                           axes: List[Tuple[str, str]],
                           axis_count: Optional[int],
                           explicit_axis_count: Optional[int],
                           ) -> Tuple[List[Dict], List[str], List[str]]:
    """
    为缺失的轴报警族自动补充参数化宏（与手写宏同格式，随后统一展开）。

    补充条件: 轴数 > 0，且轴来源可靠（iodefine.h 识别到轴，或手动指定轴数）。
    返回 (宏列表, 日志行, 已补充的族 key 列表)。
    """
    notes: List[str] = []
    added_keys: List[str] = []
    if not axis_count or axis_count <= 0:
        notes.append("[自动] 未识别到轴数，跳过轴报警宏自动补充")
        return macros, notes, added_keys
    if not axes and not explicit_axis_count:
        notes.append("[自动] iodefine.h 未识别到轴，跳过轴报警宏自动补充"
                     "（可手动指定轴数后启用）")
        return macros, notes, added_keys

    result = list(macros)
    for fam in AUTO_AXIS_MACRO_FAMILIES:
        existing = next((m for m in macros if _macro_in_family(m, fam)), None)
        if existing is not None:
            notes.append(f"[自动] {fam['key']} 已定义（{existing['name']}），不重复生成")
            continue
        result.append(dict(
            name=fam['macro'], level=fam['level'], word=fam['word'],
            bit='param', param='a', is_param=True,
            bit_offset=fam.get('bit_offset', 0),
            desc=fam['desc'], comment_addr=None,
            source_file=None, source_line=None,
            auto=True, auto_key=fam['key'],
        ))
        added_keys.append(fam['key'])
        offset = fam.get('bit_offset', 0)
        bit_expr = 'a' if offset == 0 else (
            f'a{offset}' if offset < 0 else f'{offset}+a')
        _, bit1, word1 = calc_address(fam['level'], fam['word'], offset + 1)
        bit_hint = f'轴号{offset:+d}' if offset else '轴号'
        notes.append(
            f"[自动] Alarm.h 未定义 {fam['key']}，生成 "
            f"{fam['macro']}(a) = {fam['level']}, {fam['word']}, {bit_expr}  "
            f"// {fam['desc']} × {axis_count} 轴"
            f"（bit={bit_hint}，轴1→L{fam['level']}.{word1}.{bit1}）")
    return result, notes, added_keys


# ============================================================
# 3. 解析 iodefine.h
# ============================================================

def parse_axis_info(path: str) -> List[Tuple[str, str]]:
    """
    解析 AxisNum 枚举，提取 (枚举名, 中文名)。

    支持格式:
      Axis_RotateTin,  // AXIS1 旋转沾锡
      Axis_ACut,       // AXIS4 前剥皮切
    """
    content = read_file(path)
    enum_pattern = re.compile(
        r'typedef\s+enum(?:\s+\w+)?\s*\{(?P<body>.*?)\}'
        r'\s*(?P<type_name>\w+)\s*;',
        re.DOTALL | re.IGNORECASE,
    )
    blocks = list(enum_pattern.finditer(content))
    if not blocks:
        return []

    # 优先使用明确命名为 AxisNum 的枚举；兼容同类项目中的其他轴枚举名。
    blocks.sort(key=lambda m: m.group('type_name').lower() != 'axisnum')
    for block in blocks:
        axes = []
        for line in block.group('body').splitlines():
            s = line.strip()
            if not s or s.startswith(('//', '/*', '*', '#', '[')):
                continue

            m = re.match(
                r'(\w+)\s*(?:=\s*[^,]+)?\s*,?\s*'
                r'(?:(?://|/\*)\s*(.*?)(?:\*/)?\s*)?$',
                s,
            )
            if not m:
                continue
            name = m.group(1)
            if not (name.lower().startswith('axis_')
                    or 'axis' in name.lower()):
                continue

            comment = (m.group(2) or '').strip()
            # 去掉 "AXIS1"、"Axis 8" 或对齐用裸编号前缀。
            cn = re.sub(
                r'^(?:AXIS)\s*\d+\s*|^\d+\s{2,}',
                '', comment,
                flags=re.IGNORECASE,
            ).strip()
            if not cn:
                cn = re.sub(r'^Axis_?', '', name, flags=re.IGNORECASE)
                cn = cn.replace('_', ' ')
            axes.append((name, cn))

        if axes:
            return axes
    return []


# ============================================================
# 4. 地址计算
# ============================================================

def calc_address(level: int, word: int, bit: int) -> Tuple[int, int, int]:
    """
    (modbus_addr, display_bit, actual_word)

    bit ≥ 32 自动进位到下一 word。
    """
    overflow = bit // 32
    bit = bit % 32
    word = word + overflow
    idx = (level - 1) * 4 + word
    return (390 + idx * 2), bit, word


def var_name_str(addr: int, bit: int) -> str:
    """D{addr}_{bit}, bit≥16 用 addr+1."""
    return f"D{addr + 1}_{bit - 16}" if bit >= 16 else f"D{addr}_{bit}"


# ============================================================
# 5. 描述组装
# ============================================================

def make_desc_line(level: int, word: int, bit: int, text: str) -> str:
    """L{level}.{word}.{bit} {text}"""
    return f"L{level}.{word}.{bit} {text}"


def axis_alarm_desc(base_desc: str, axis_cn: str, axis_idx: int) -> str:
    """
    "{轴中文名}轴{报警基础描述}"，例如:
      旋转沾锡 + 负限位报警 → 旋转沾锡轴负限位报警
      后平移   + 轴报警     → 后平移轴报警
    """
    if not base_desc:
        return f"第{axis_idx}轴报警"
    if base_desc.startswith('轴'):
        result = f"{axis_cn}{base_desc}"
    else:
        result = f"{axis_cn}轴{base_desc}"
    while '轴轴' in result:
        result = result.replace('轴轴', '轴')
    return result


# ============================================================
# 6. XML 生成 / 合并 / 冲突解决 / 报告
# ============================================================

def _render_alarm_element(alarm_id: int, e: Dict, ml_id: int) -> ET.Element:
    """构造单个结构化的 ``<报警项>`` 节点。"""
    item = ET.Element('报警项', {'ID': str(alarm_id)})
    fields = [
        ('变量名称', e['var_name']),
        ('变量类型', '整数'),
        ('报警类型', '开关量'),
        ('可用性', '1'),
        ('基准值', '1'),
        ('触发误差', '-'),
        ('解除误差', '-'),
        ('报警分组', str(e['level'])),
        ('报警级别', str(e['level'])),
        ('多语言ID', str(ml_id)),
        ('多语言类型名称', '中文'),
        ('报警描述', e['desc']),
    ]
    for tag, value in fields:
        ET.SubElement(item, tag).text = value
    return item


def _render_alarm_block(i: int, e: Dict, ml_id_base: int) -> str:
    """渲染单个报警块，保留原有内部调用接口。"""
    item = _render_alarm_element(i + 1, e, ml_id_base + i)
    ET.indent(item, space='\t')
    return ET.tostring(item, encoding='unicode', short_empty_elements=False)


# ---- 旧 XML 解析 ----

def _new_xml_parser() -> ET.XMLParser:
    return ET.XMLParser(
        target=ET.TreeBuilder(insert_comments=True, insert_pis=True))


def _parse_xml_root(xml_data, source: str = 'XML') -> ET.Element:
    try:
        root = ET.fromstring(xml_data, parser=_new_xml_parser())
    except (ET.ParseError, ValueError) as e:
        raise ValueError(f"{source} 格式无效: {e}") from e
    if root.tag != 'root':
        raise ValueError(f"{source} 根节点必须是 <root>，实际为 <{root.tag}>")
    return root


def _parse_old_alarms(xml_data, diagnostics=None) -> Dict[str, Tuple[str, str]]:
    """结构化提取旧报警项，并兼容厂商导出的空白预留模板。"""
    root = _parse_xml_root(xml_data, '旧 XML')
    old = {}
    blank_templates = 0
    for item in root.iter('报警项'):
        var_name = (item.findtext('变量名称') or '').strip()
        if not var_name:
            alarm_id = (item.get('ID') or '').strip()
            has_content = bool(alarm_id) or any(
                (node.text or '').strip() or
                any((value or '').strip() for value in node.attrib.values())
                for node in item.iter()
            )
            if not has_content:
                blank_templates += 1
                continue
            raise ValueError("旧 XML 中存在缺少 <变量名称> 的报警项")
        if var_name in old:
            raise ValueError(f"旧 XML 中变量名称重复: {var_name}")
        block = ET.tostring(
            item, encoding='unicode', short_empty_elements=False).strip()
        old[var_name] = (block, item.findtext('报警描述') or '')
    if diagnostics is not None:
        diagnostics['blank_alarm_templates'] = blank_templates
    return old


# ---- 冲突解决 ----

def _resolve_conflicts(entries: List[Dict], interactive: bool) -> List[Dict]:
    """
    检测并解决地址冲突（两个宏 → 同一 D{addr}_{bit}）。

    interactive=True:  终端逐条菜单选择
    interactive=False: 保留第一条，跳过后续，打印警告
    """
    seen = {}
    conflicts = []

    for e in entries:
        vn = e['var_name']
        if vn in seen:
            conflicts.append((vn, seen[vn], e))
        else:
            seen[vn] = e

    if not conflicts:
        return entries, []

    print(f"\n{'='*60}")
    print(f"  !! 地址冲突 {len(conflicts)} 处")
    print(f"{'='*60}")

    removed_sources = set()
    decisions = []

    for i, (vn, a, b) in enumerate(conflicts):
        print(f"\n  冲突 [{i + 1}/{len(conflicts)}]: {vn}")
        print(f"    [1] {a['desc']}")
        print(f"        来源: {a.get('source', '?')}")
        print(f"    [2] {b['desc']}")
        print(f"        来源: {b.get('source', '?')}")

        if interactive and sys.stdin.isatty():
            choice = input(
                f"  选择: [1]第1条  [2]第2条  [S]都跳过 (默认=1): "
            ).strip().lower()
            if choice == '2':
                removed_sources.add(a['source'])
                decisions.append((vn, 'kept_2', b['desc']))
            elif choice == 's':
                removed_sources.add(a['source'])
                removed_sources.add(b['source'])
                decisions.append((vn, 'skipped_both', ''))
            else:  # default: keep 1
                removed_sources.add(b['source'])
                decisions.append((vn, 'kept_1', a['desc']))
        else:
            removed_sources.add(b['source'])
            decisions.append((vn, 'auto_kept_1', a['desc']))
            print(f"    → 自动保留第1条（非交互模式）")

    result = [e for e in entries if e['source'] not in removed_sources]
    return result, decisions


# ---- 孤儿处理 ----

def _resolve_orphans(old_alarms: Dict, new_entries: List[Dict],
                     prune: bool) -> Dict[str, Tuple[str, str]]:
    """
    检测旧 XML 中未被当前 Alarm.h 覆盖的孤儿报警。

    默认保留全部孤儿。
    prune=True 时弹出终端菜单让用户选择删除。
    返回应保留的 {var_name: (block_text, desc)}。
    """
    new_vars = {e['var_name'] for e in new_entries}
    orphans = {
        vn: info for vn, info in old_alarms.items() if vn not in new_vars
    }
    if not orphans:
        return {}

    print(f"\n  原始 XML 有 {len(orphans)} 条报警未匹配当前 Alarm.h，默认保留:")
    for vn, (_, desc) in sorted(orphans.items()):
        print(f"    {vn} → {desc}")

    if not prune:
        return orphans  # 默认保留全部

    # --prune-orphans 模式：交互删除
    if not sys.stdin.isatty():
        print(f"  → 非交互模式，无法逐条确认，保留全部")
        return orphans

    choice = input(
        f"\n  [K] 保留全部  [D] 删除全部  [S] 逐个选择 (默认=K): "
    ).strip().lower()

    if choice == 'd':
        return {}
    if choice == 's':
        keep = {}
        for vn, (block, desc) in sorted(orphans.items()):
            c = input(f"    保留 {vn} → {desc}? [Y/n]: ").strip().lower()
            if c in ('', 'y'):
                keep[vn] = (block, desc)
        return keep
    return orphans


# ---- 变更对比 ----

def _detect_changes(old_alarms: Dict, new_entries: List[Dict]):
    """返回 (updated, added, unchanged)。"""
    updated, added, unchanged = [], [], []
    for e in new_entries:
        vn = e['var_name']
        if vn in old_alarms:
            _, old_desc = old_alarms[vn]
            if old_desc != e['desc']:
                updated.append((vn, old_desc, e['desc']))
            else:
                unchanged.append(vn)
        else:
            added.append((vn, e['desc']))
    return updated, added, unchanged


# ---- 变更报告 ----

def _print_report(entries: List[Dict], old_alarms: Dict,
                  addr_warnings: List[str],
                  conflict_decisions: List,
                  orphans_kept: int, orphans_deleted: int):
    """打印变更摘要报告。"""
    updated, added, unchanged = _detect_changes(old_alarms, entries)
    total = len(entries) + orphans_kept

    print(f"\n{'='*60}")
    print(f"  变更报告")
    print(f"{'='*60}")
    print(f"  总条目: {total}")
    if added:
        print(f"  新增:    {len(added)} 条")
    if updated:
        print(f"  更新:    {len(updated)} 条（描述变化）")
    if unchanged:
        print(f"  未变:    {len(unchanged)} 条")
    if orphans_kept:
        print(f"  孤儿保留:{orphans_kept} 条（旧XML有，Alarm.h无）")
    if orphans_deleted:
        print(f"  孤儿删除:{orphans_deleted} 条")
    if conflict_decisions:
        print(f"  冲突解决:{len(conflict_decisions)} 处")
    if addr_warnings:
        print(f"\n  --- 地址不一致警告 ({len(addr_warnings)} 处) ---")
        for w in addr_warnings:
            print(f"  * {w}")

    # 预览少量变更
    show_n = 12
    if updated and len(updated) <= show_n:
        print(f"\n  --- 描述变更 ---")
        for vn, old_d, new_d in updated:
            print(f"  ~ {vn}: \"{old_d}\" → \"{new_d}\"")
    if added and len(added) <= show_n:
        print(f"\n  --- 新增条目 ---")
        for vn, desc in added:
            print(f"  + {vn} → {desc}")


# ---- XML 输出 ----

def _alarm_element_from_block(block: str) -> ET.Element:
    try:
        item = ET.fromstring(block, parser=_new_xml_parser())
    except (ET.ParseError, ValueError) as e:
        raise ValueError(f"旧报警项格式无效: {e}") from e
    if item.tag != '报警项':
        raise ValueError(f"旧报警块根节点不是 <报警项>: <{item.tag}>")
    return item


def _preferred_ml_id(info: Optional[Tuple[str, str]]) -> Optional[int]:
    if not info:
        return None
    text = (_alarm_element_from_block(info[0]).findtext('多语言ID') or '').strip()
    try:
        value = int(text)
        return value if value > 0 else None
    except ValueError:
        return None


def _allocate_ml_ids(preferred_ids: List[Optional[int]],
                     ml_id_base: int) -> List[int]:
    used = set()
    reserved = {value for value in preferred_ids if value is not None}
    assigned = []
    next_id = max(1, ml_id_base)
    for preferred in preferred_ids:
        if preferred is not None and preferred not in used:
            value = preferred
        else:
            while next_id in used or next_id in reserved:
                next_id += 1
            value = next_id
            next_id += 1
        used.add(value)
        assigned.append(value)
    return assigned


def _remove_alarm_nodes(root: ET.Element):
    for parent in root.iter():
        for child in list(parent):
            if child.tag == '报警项':
                parent.remove(child)


def _validate_alarm_tree(root: ET.Element):
    seen_ids = set()
    seen_vars = set()
    seen_ml_ids = set()
    for item in root.iter('报警项'):
        alarm_id = (item.get('ID') or '').strip()
        var_name = (item.findtext('变量名称') or '').strip()
        ml_id = (item.findtext('多语言ID') or '').strip()

        if not alarm_id.isdigit() or int(alarm_id) <= 0:
            raise ValueError(f"报警项 ID 无效: {alarm_id or '(空)'}")
        if alarm_id in seen_ids:
            raise ValueError(f"报警项 ID 重复: {alarm_id}")
        if not var_name:
            raise ValueError(f"报警项 ID={alarm_id} 缺少变量名称")
        if var_name in seen_vars:
            raise ValueError(f"报警变量名称重复: {var_name}")
        if not ml_id.isdigit() or int(ml_id) <= 0:
            raise ValueError(f"{var_name} 的多语言 ID 无效: {ml_id or '(空)'}")
        if ml_id in seen_ml_ids:
            raise ValueError(f"多语言 ID 重复: {ml_id}")

        seen_ids.add(alarm_id)
        seen_vars.add(var_name)
        seen_ml_ids.add(ml_id)


def _atomic_write_xml(tree: ET.ElementTree, output_path: str):
    output_path = os.path.abspath(output_path)
    output_dir = os.path.dirname(output_path)
    if not os.path.isdir(output_dir):
        raise ValueError(f"输出目录不存在: {output_dir}")

    ET.indent(tree, space='\t')
    fd, temp_path = tempfile.mkstemp(
        prefix='.__baojin_', suffix='.tmp', dir=output_dir)
    os.close(fd)
    try:
        tree.write(temp_path, encoding='utf-8', xml_declaration=True,
                   short_empty_elements=False)
        with open(temp_path, 'rb') as f:
            check_root = _parse_xml_root(f.read(), '生成的 XML')
        _validate_alarm_tree(check_root)
        os.replace(temp_path, output_path)
    finally:
        if os.path.exists(temp_path):
            os.remove(temp_path)


def generate_xml(entries: List[Dict], output_path: str,
                  ml_id_base: int = 2608, merge: bool = False,
                  old_alarms: Optional[Dict] = None,
                  keep_orphans: Optional[Dict] = None):
    """结构化生成 XML，校验通过后原子替换目标文件。"""
    keep_orphans = keep_orphans or {}

    if merge and os.path.isfile(output_path):
        with open(output_path, 'rb') as f:
            old_xml = f.read()
        root = _parse_xml_root(old_xml, '旧 XML')
        if old_alarms is None:
            old_alarms = _parse_old_alarms(old_xml)
    elif merge and os.path.exists(output_path):
        raise ValueError(f"输出路径不是文件: {output_path}")
    else:
        root = ET.Element('root')
    old_alarms = old_alarms or {}

    _remove_alarm_nodes(root)

    records = []
    seen_vars = set()
    for entry in entries:
        var_name = entry['var_name']
        if var_name in seen_vars:
            raise ValueError(f"待生成报警变量名称重复: {var_name}")
        seen_vars.add(var_name)
        records.append(('new', entry, old_alarms.get(var_name)))

    for var_name, info in sorted(keep_orphans.items()):
        if var_name in seen_vars:
            raise ValueError(f"孤儿报警与新报警变量名称重复: {var_name}")
        seen_vars.add(var_name)
        records.append(('orphan', var_name, info))

    if not records:
        raise ValueError("没有可写入的报警条目，已停止")

    preferred_ids = []
    for kind, _, info in records:
        preferred_ids.append(_preferred_ml_id(info))
    ml_ids = _allocate_ml_ids(preferred_ids, ml_id_base)

    for alarm_id, (record, ml_id) in enumerate(zip(records, ml_ids), 1):
        kind, payload, info = record
        if kind == 'new':
            item = _render_alarm_element(alarm_id, payload, ml_id)
        else:
            item = _alarm_element_from_block(info[0])
            item.set('ID', str(alarm_id))
            ml_node = item.find('多语言ID')
            if ml_node is None:
                ml_node = ET.SubElement(item, '多语言ID')
            ml_node.text = str(ml_id)
        item.tail = None
        root.append(item)

    _validate_alarm_tree(root)
    _atomic_write_xml(ET.ElementTree(root), output_path)

    if merge:
        print(f"\n已合并 {len(entries)} 条 + {len(keep_orphans)} 孤儿"
              f" → {output_path} (保留原有非报警内容)")
    else:
        print(f"\n已生成 {len(entries)} 条报警项 → {output_path}")


# ============================================================
# 7. GenerationJob — 核心流程封装（CLI 和 GUI 共用）
# ============================================================

@dataclass
class GenerationConfig:
    """生成配置，对应所有 CLI 参数。"""
    root: str = '.'
    alarm_h: Optional[str] = None
    iodefine_h: Optional[str] = None
    output: Optional[str] = None
    axis_count: Optional[int] = None
    ml_id_base: int = 2608
    merge: bool = False
    prune_orphans: bool = False
    dry_run: bool = False
    no_backup: bool = False
    non_interactive: bool = False
    check_only: bool = False       # 纯诊断模式，不生成文件
    expected_fingerprints: Optional[Dict[str, Dict]] = None


class GenerationCancelled(Exception):
    """用户主动取消当前只读扫描或生成流程。"""


class GenerationJob:
    """封装报警 XML 生成全流程。

    on_log(msg)        — 日志输出
    on_conflict(vn, a, b) → 'keep_1'|'keep_2'|'skip'
    on_orphans(orphans, prune) → {var_name: (block, desc)}  保留的孤儿
    """

    def __init__(self, config: GenerationConfig):
        self.cfg = config
        self.on_log: Callable[[str], None] = lambda msg: None
        self.on_conflict: Optional[Callable] = None
        self.on_conflicts: Optional[Callable] = None
        self.on_orphans: Optional[Callable] = None
        self.on_progress: Callable[[str, int], None] = lambda stage, value: None
        self.is_cancelled: Callable[[], bool] = lambda: False
        self._last_conflict_details = []

    def log(self, msg: str = ''):
        self.on_log(msg)

    def _stage(self, name: str, value: int):
        self.on_progress(name, value)
        if self.is_cancelled():
            raise GenerationCancelled()

    def run(self) -> dict:
        try:
            return self._run_impl()
        except GenerationCancelled:
            self.log("[注意] 操作已由用户取消，未写入输出文件")
            return {
                'success': False,
                'cancelled': True,
                'error': '操作已取消',
            }

    def _run_impl(self) -> dict:
        """执行生成或检测，返回结果字典供外部使用。"""
        cfg = self.cfg
        self._stage("准备检查输入...", 5)
        if cfg.check_only:
            return self._run_check()

        root = os.path.abspath(cfg.root)

        # ---- 查找文件 ----
        if cfg.alarm_h:
            alarm_h = cfg.alarm_h
        else:
            candidates = find_alarm_headers(root)
            if not candidates:
                self.log("[错误] 未找到报警头文件 (alarm*.h)")
                return {'success': False, 'error': 'Alarm.h not found'}
            alarm_h = candidates[0]
            if len(candidates) > 1:
                self.log(f"[注意] 找到 {len(candidates)} 个报警头文件，使用第一个: {os.path.basename(alarm_h)}")
                for p in candidates:
                    self.log(f"  - {p}")

        iodefine_h = cfg.iodefine_h or find_file(root, 'iodefine.h')
        self._stage("已定位输入文件", 18)

        self.log(f"Alarm.h    : {alarm_h}")
        self.log(f"iodefine.h : {iodefine_h or '(未找到)'}")
        self.log()

        # ---- 解析宏 ----
        macros = parse_alarm_macros(alarm_h)
        if not macros:
            msg = "报警头文件中未解析到任何报警宏，已停止，未写入文件"
            self.log(f"[错误] {msg}")
            return {'success': False, 'error': msg, 'macros': 0}
        self._stage("已解析报警宏", 32)
        self.log(f"解析到 {len(macros)} 个报警宏:")
        for m in macros:
            if m['is_param']:
                self.log(f"  [{m['name']}({m['param']})] "
                         f"L{m['level']} w={m['word']} bit=<轴号>"
                         f"{' +' + str(m.get('bit_offset', 0)) if m.get('bit_offset', 0) else ''}"
                         f"  // {m['desc']}")
            else:
                ca = m.get('comment_addr')
                hint = f"  (注释={ca[0]}.{ca[1]:02d})" if ca else ""
                self.log(f"  [{m['name']}] "
                         f"L{m['level']} w={m['word']} b={m['bit']}  // {m['desc']}{hint}")
        self.log()

        # ---- 轴信息 ----
        axes = []
        axis_count = cfg.axis_count
        if iodefine_h:
            axes = parse_axis_info(iodefine_h)
            axis_count = axis_count if axis_count is not None else len(axes)
            self.log(f"解析到 {len(axes)} 个轴")
        else:
            axis_count = axis_count if axis_count is not None else 16
        if any(m['is_param'] for m in macros) and axis_count <= 0:
            msg = ("存在参数化报警宏，但未识别到轴；"
                   "请检查 iodefine.h 或手动指定轴数")
            self.log(f"[错误] {msg}")
            return {'success': False, 'error': msg,
                    'macros': len(macros), 'axes': len(axes)}
        self.log(f"展开参数化宏的轴数: {axis_count}")
        self.log()
        self._stage("已解析轴信息", 45)

        # ---- 自动补充缺失的轴报警宏 ----
        macros, auto_notes, auto_keys = synthesize_axis_macros(
            macros, axes, axis_count, cfg.axis_count)
        for note in auto_notes:
            self.log(note)
        if auto_notes:
            self.log()

        # ---- 地址校验 ----
        addr_warnings = []
        addr_warning_details = []
        for m in macros:
            if self.is_cancelled():
                raise GenerationCancelled()
            ca = m.get('comment_addr')
            if ca and not m['is_param']:
                ea, eb, _ = calc_address(m['level'], m['word'], m['bit'])
                da, db = (ea + 1, eb - 16) if eb >= 16 else (ea, eb)
                if ca[0] != da or ca[1] != db:
                    if ca[0] != ea or ca[1] != eb:
                        msg = (f"{m['name']}: 宏→D{da}_{db}, 注释→D{ca[0]}_{ca[1]} "
                               f"— 以宏值为准，请确认 Alarm.h 是否正确")
                        self.log(f"[注意] {msg}")
                        addr_warnings.append(msg)
                        addr_warning_details.append({
                            'message': msg,
                            'source_file': m.get('source_file', alarm_h),
                            'source_line': m.get('source_line'),
                        })
        if axis_count > 31:
            self.log(f"[注意] 轴数({axis_count})>31，bit 会溢出，脚本自动进位")

        # word 边界校验: word ≥ 4 会越界到下一级地址空间
        for m in macros:
            w = m['word']
            if w >= 4:
                lv = m['level']
                idx = (lv - 1) * 4 + w
                actual_addr = 390 + idx * 2
                expected_max_idx = (lv - 1) * 4 + 3
                expected_max_addr = 390 + expected_max_idx * 2
                msg = (f"{m['name']}: word={w} → addr={actual_addr}, "
                       f"超出 Level {lv} 地址范围 (≤{expected_max_addr})，"
                       f"请确认是否应为 Level {lv + 1} 的报警")
                self.log(f"[注意] {msg}")
                addr_warnings.append(msg)
                addr_warning_details.append({
                    'message': msg,
                    'source_file': m.get('source_file', alarm_h),
                    'source_line': m.get('source_line'),
                })

        # ---- 展开报警条目 ----
        entries = []
        for m in macros:
            if self.is_cancelled():
                raise GenerationCancelled()
            lv, w = m['level'], m['word']
            if m['is_param']:
                bit_offset = m.get('bit_offset', 0)
                tag = '[自动]' if m.get('auto') else ''
                for ax in range(1, axis_count + 1):
                    addr, bit, aw = calc_address(lv, w, bit_offset + ax)
                    axis_cn = axes[ax - 1][1] if ax <= len(axes) else f"轴{ax}"
                    desc_text = axis_alarm_desc(m['desc'], axis_cn, ax)
                    entries.append(dict(
                        var_name=var_name_str(addr, bit),
                        level=lv,
                        desc=make_desc_line(lv, aw, bit, desc_text),
                        source=f"{m['name']}({ax}){tag}",
                        source_file=m.get('source_file', alarm_h),
                        source_line=m.get('source_line'),
                    ))
            else:
                addr, bit, aw = calc_address(lv, w, m['bit'])
                entries.append(dict(
                    var_name=var_name_str(addr, bit),
                    level=lv,
                    desc=make_desc_line(lv, aw, bit, m['desc']),
                    source=m['name'],
                    source_file=m.get('source_file', alarm_h),
                    source_line=m.get('source_line'),
                ))

        # 排序
        def _sort_key(e):
            m = re.match(r'D(\d+)_(\d+)', e['var_name'])
            if m:
                return (int(m.group(1)), int(m.group(2)))
            return (99999, 0)  # 格式异常的放末尾

        entries.sort(key=_sort_key)
        self._stage("已展开报警条目", 62)

        # ---- 冲突解决 ----
        conflict_decisions = []
        self._last_conflict_details = self._collect_conflicts(entries)
        if self.on_conflicts:
            entries, conflict_decisions = self._resolve_conflicts_batch(entries)
        elif self.on_conflict:
            entries, conflict_decisions = self._resolve_conflicts_callback(entries)
        else:
            entries, conflict_decisions = _resolve_conflicts(entries, not cfg.non_interactive)
        self._stage("已处理地址冲突", 72)

        entry_vars = [e['var_name'] for e in entries]
        duplicate_vars = sorted(vn for vn, count in Counter(entry_vars).items()
                                if count > 1)
        if duplicate_vars:
            msg = "冲突处理后仍有重复变量: " + ", ".join(duplicate_vars)
            self.log(f"[错误] {msg}")
            return {'success': False, 'error': msg,
                    'macros': len(macros), 'entries': len(entries)}

        # ---- 旧 XML ----
        output = cfg.output or os.path.join(root, 'baojin.xml')
        old_alarms = {}
        old_xml_diagnostics = {}
        if cfg.merge and os.path.exists(output):
            try:
                if not os.path.isfile(output):
                    raise ValueError(f"输出路径不是文件: {output}")
                with open(output, 'rb') as f:
                    old_alarms = _parse_old_alarms(
                        f.read(), old_xml_diagnostics)
            except (OSError, ValueError) as e:
                msg = f"无法读取已有 XML: {e}"
                self.log(f"[错误] {msg}")
                return {'success': False, 'error': msg,
                        'macros': len(macros), 'entries': len(entries)}
        blank_templates = old_xml_diagnostics.get(
            'blank_alarm_templates', 0)
        if blank_templates:
            self.log(
                f"[提示] 已自动忽略旧 XML 中 {blank_templates} 个空白预留报警项")
        self._stage("已读取已有 XML", 80)

        # ---- 孤儿处理 ----
        keep_orphans = {}
        orphans_deleted = 0
        if cfg.merge and old_alarms:
            if self.on_orphans:
                keep_orphans, orphans_deleted = self._resolve_orphans_callback(old_alarms, entries)
            else:
                keep_orphans = _resolve_orphans(old_alarms, entries, prune=cfg.prune_orphans)
                kept_vars = {e['var_name'] for e in entries} | set(keep_orphans.keys())
                orphans_deleted = sum(1 for vn in old_alarms if vn not in kept_vars)
        self._stage("已处理旧 XML 孤儿项", 87)

        # ---- 报告 ----
        self._log_report(entries, old_alarms, addr_warnings,
                         conflict_decisions, len(keep_orphans), orphans_deleted)
        changes, issues, word_bits = self._build_structured_result(
            entries, old_alarms, keep_orphans, addr_warnings,
            conflict_decisions, addr_warning_details)
        self._stage("已生成变更预览", 92)

        # ---- 输出 ----
        if cfg.dry_run:
            self.log(f"\n{'='*60}")
            self.log(f"预览 (共 {len(entries)} 条)")
            self.log(f"{'='*60}")
            for i, e in enumerate(entries):
                self.log(f"  [{i+1:3d}] {e['var_name']:10s} {e['desc']}")
        else:
            if cfg.expected_fingerprints:
                self._stage("正在复核预览文件...", 94)
                changed = []
                for path, expected in cfg.expected_fingerprints.items():
                    if file_fingerprint(path) != expected:
                        changed.append(path)
                if changed:
                    msg = ("输入文件在预览后发生变化，已停止写入: " +
                           ", ".join(changed))
                    self.log(f"[错误] {msg}")
                    return {
                        'success': False, 'error': msg, 'output': output,
                        'macros': len(macros), 'entries': len(entries),
                    }
            try:
                self._stage("正在校验并写入 XML...", 96)
                bak = None
                if os.path.isfile(output) and not cfg.no_backup:
                    bak = output + '.bak'
                    shutil.copy2(output, bak)
                    self.log(f"已备份旧文件 → {bak}")

                generate_xml(entries, output, cfg.ml_id_base,
                             merge=cfg.merge,
                             old_alarms=old_alarms if cfg.merge else None,
                             keep_orphans=keep_orphans if cfg.merge else None)
            except (OSError, ValueError) as e:
                msg = f"XML 写入失败，原文件未被替换: {e}"
                self.log(f"[错误] {msg}")
                return {'success': False, 'error': msg,
                        'output': output, 'macros': len(macros),
                        'entries': len(entries)}

        for lv, n in sorted(Counter(e['level'] for e in entries).items()):
            self.log(f"  Level {lv}: {n} 条")
        self._stage("处理完成", 100)

        return {
            'success': True,
            'output': output,
            'macros': len(macros),
            'entries': len(entries),
            'axes': len(axes),
            'axis_count': axis_count,
            'auto_axis_macros': auto_keys,
            'conflict_decisions': conflict_decisions,
            'addr_warnings': addr_warnings,
            'addr_warning_details': addr_warning_details,
            'orphans_kept': len(keep_orphans),
            'orphans_deleted': orphans_deleted,
            'blank_alarm_templates_ignored': blank_templates,
            'backup': bak if not cfg.dry_run else None,
            'changes': changes,
            'issues': issues,
            'word_bits': word_bits,
            'conflict_details': self._last_conflict_details,
        }

    # -- private helpers --

    @staticmethod
    def _collect_conflicts(entries):
        seen = {}
        conflicts = []
        for entry in entries:
            var_name = entry['var_name']
            if var_name in seen:
                conflicts.append((var_name, seen[var_name], entry))
            else:
                seen[var_name] = entry
        return conflicts

    def _resolve_conflicts_batch(self, entries):
        conflicts = self._collect_conflicts(entries)
        if not conflicts:
            return entries, []
        choices = self.on_conflicts(conflicts)
        if choices is None or choices == 'cancel':
            raise GenerationCancelled()
        if not isinstance(choices, (list, tuple)) or len(choices) != len(conflicts):
            raise ValueError("批量冲突处理结果数量不匹配")

        removed_sources = set()
        decisions = []
        for (var_name, first, second), choice in zip(conflicts, choices):
            if choice == 'cancel':
                raise GenerationCancelled()
            if choice == 'keep_2':
                removed_sources.add(first['source'])
                decisions.append((var_name, 'kept_2', second['desc']))
            elif choice == 'skip':
                removed_sources.add(first['source'])
                removed_sources.add(second['source'])
                decisions.append((var_name, 'skipped_both', ''))
            else:
                removed_sources.add(second['source'])
                decisions.append((var_name, 'kept_1', first['desc']))
        return ([entry for entry in entries
                 if entry['source'] not in removed_sources], decisions)

    def _build_structured_result(self, entries, old_alarms, keep_orphans,
                                 addr_warnings, conflict_decisions,
                                 addr_warning_details=None):
        updated, added, unchanged = _detect_changes(old_alarms, entries)
        changes = []
        for var_name, old_desc, new_desc in updated:
            changes.append({
                'type': '更新', 'var_name': var_name,
                'old_desc': old_desc, 'new_desc': new_desc,
            })
        for var_name, desc in added:
            changes.append({
                'type': '新增', 'var_name': var_name,
                'old_desc': '', 'new_desc': desc,
            })

        new_vars = {entry['var_name'] for entry in entries}
        orphan_vars = set(old_alarms) - new_vars
        for var_name in sorted(orphan_vars):
            old_desc = old_alarms[var_name][1]
            kept = var_name in keep_orphans
            changes.append({
                'type': '保留孤儿' if kept else '删除孤儿',
                'var_name': var_name,
                'old_desc': old_desc, 'new_desc': old_desc if kept else '',
            })

        issues = []
        warning_locations = {
            detail.get('message'): detail
            for detail in (addr_warning_details or [])
        }
        for warning in addr_warnings:
            location = warning_locations.get(warning, {})
            issues.append({
                'severity': '警告',
                'problem': warning,
                'impact': '宏参数与注释或等级边界可能不一致',
                'action': '核对 Alarm.h，生成时以宏参数为准',
                'source_file': location.get('source_file'),
                'source_line': location.get('source_line'),
            })
        for var_name, first, second in self._last_conflict_details:
            locations = [
                {'source_file': entry.get('source_file'),
                 'source_line': entry.get('source_line')}
                for entry in (first, second)
                if entry.get('source_file')
            ]
            issues.append({
                'severity': '错误',
                'problem': f'{var_name} 被多个报警占用',
                'impact': '必须舍弃其中一项，否则同一变量含义不唯一',
                'action': (f"已按批量选择处理；仍建议修正 "
                           f"{first.get('source', '?')} / {second.get('source', '?')}"),
                'source_locations': locations,
            })

        word_bits = defaultdict(set)
        for entry in entries:
            match = re.fullmatch(r'D(\d+)_(\d+)', entry['var_name'])
            if not match:
                continue
            address, bit = int(match.group(1)), int(match.group(2))
            level = int(entry.get('level', 0))
            if level <= 0:
                continue
            word = ((address - 390) // 2) - (level - 1) * 4
            word_bits[(level, word)].add(bit)
        serialized_bits = {
            f'{level},{word}': sorted(bits)
            for (level, word), bits in sorted(word_bits.items())
        }
        return changes, issues, serialized_bits

    def _run_check(self) -> dict:
        """纯诊断模式：复用正常流程的文件查找逻辑，只做校验不生成文件。"""
        cfg = self.cfg
        root = os.path.abspath(cfg.root)
        self._stage("正在定位诊断文件...", 10)

        # 查找文件（与正常流程完全一致）
        if cfg.alarm_h:
            alarm_h = cfg.alarm_h
        else:
            candidates = find_alarm_headers(root)
            if not candidates:
                self.log("[错误] 未找到报警头文件 (alarm*.h)")
                return {'success': False, 'error': 'Alarm.h not found', 'severity': 2}
            alarm_h = candidates[0]
            if len(candidates) > 1:
                self.log(f"[注意] 找到 {len(candidates)} 个报警头文件，使用第一个: "
                         f"{os.path.basename(alarm_h)}")
                for p in candidates:
                    self.log(f"  - {p}")

        iodefine_h = cfg.iodefine_h or find_file(root, 'iodefine.h')
        self._stage("已定位诊断文件", 22)

        self.log(f"检测文件: {alarm_h}")
        self.log(f"iodefine.h : {iodefine_h or '(未找到)'}")
        self.log()

        # ---- 解析宏 ----
        macros = parse_alarm_macros(alarm_h)
        if not macros:
            msg = "报警头文件中未解析到任何报警宏"
            self.log(f"[错误] {msg}")
            return {'success': False, 'error': msg, 'severity': 2,
                    'macros': 0, 'entries': 0}
        self.log(f"解析到 {len(macros)} 个报警宏")
        self._stage("已解析报警宏", 38)
        self.log(f"{'='*50}")

        from collections import Counter
        level_counts = Counter(m['level'] for m in macros)
        for lv in sorted(level_counts):
            param_n = sum(1 for m in macros if m['level'] == lv and m['is_param'])
            fixed_n = level_counts[lv] - param_n
            parts = [f"固定 {fixed_n}"] if fixed_n else []
            if param_n:
                parts.append(f"参数化 {param_n}")
            self.log(f"  Level {lv}: {level_counts[lv]} 个 ({', '.join(parts)})")

        # ---- 轴信息 ----
        axes = []
        axis_count = cfg.axis_count
        if iodefine_h and os.path.exists(iodefine_h):
            axes = parse_axis_info(iodefine_h)
            axis_count = axis_count if axis_count is not None else len(axes)
            self.log(f"\niodefine.h: {len(axes)} 个轴")
        else:
            axis_count = axis_count if axis_count is not None else 16
            self.log(f"\niodefine.h: 未找到，默认 {axis_count} 轴")

        if any(m['is_param'] for m in macros) and axis_count <= 0:
            msg = "存在参数化报警宏，但未识别到轴"
            self.log(f"[错误] {msg}")
            return {'success': False, 'error': msg, 'severity': 2,
                    'macros': len(macros), 'entries': 0}

        if axis_count > 31:
            self.log(f"[注意] 轴数({axis_count})>31，bit 会溢出")
        self._stage("已解析轴信息", 52)

        # ---- 自动补充缺失的轴报警宏 ----
        macros, auto_notes, auto_keys = synthesize_axis_macros(
            macros, axes, axis_count, cfg.axis_count)
        for note in auto_notes:
            self.log(note)
        if auto_notes:
            self.log()

        # ---- 校验 ----
        addr_warnings = []
        overflow_warnings = []
        addr_warning_details = []
        overflow_warning_details = []
        conflict_details = []
        seen_vars = {}

        for m in macros:
            if self.is_cancelled():
                raise GenerationCancelled()
            ca = m.get('comment_addr')
            if ca and not m['is_param']:
                ea, eb, _ = calc_address(m['level'], m['word'], m['bit'])
                da, db = (ea + 1, eb - 16) if eb >= 16 else (ea, eb)
                if ca[0] != da or ca[1] != db:
                    if ca[0] != ea or ca[1] != eb:
                        msg = (f"{m['name']}: 宏->D{da}_{db}, 注释->D{ca[0]}_{ca[1]}")
                        addr_warnings.append(msg)
                        addr_warning_details.append({
                            'message': msg,
                            'source_file': m.get('source_file', alarm_h),
                            'source_line': m.get('source_line'),
                        })

            if m['word'] >= 4:
                lv = m['level']
                idx = (lv - 1) * 4 + m['word']
                actual_addr = 390 + idx * 2
                expected_max = 390 + ((lv - 1) * 4 + 3) * 2
                msg = (f"{m['name']}: word={m['word']} -> addr={actual_addr}, "
                       f"越过 Level {lv} 边界 (<={expected_max})")
                overflow_warnings.append(msg)
                overflow_warning_details.append({
                    'message': msg,
                    'source_file': m.get('source_file', alarm_h),
                    'source_line': m.get('source_line'),
                })

        entries = []
        for m in macros:
            if self.is_cancelled():
                raise GenerationCancelled()
            lv, w = m['level'], m['word']
            if m['is_param']:
                bit_offset = m.get('bit_offset', 0)
                tag = '[自动]' if m.get('auto') else ''
                for ax in range(1, axis_count + 1):
                    addr, bit, aw = calc_address(lv, w, bit_offset + ax)
                    vn = var_name_str(addr, bit)
                    axis_cn = axes[ax - 1][1] if ax <= len(axes) else f"轴{ax}"
                    desc_text = axis_alarm_desc(m['desc'], axis_cn, ax)
                    source = f"{m['name']}({ax}){tag}"
                    entry = dict(
                        var_name=vn, desc=desc_text, source=source, level=lv,
                        source_file=m.get('source_file', alarm_h),
                        source_line=m.get('source_line'))
                    if vn in seen_vars:
                        conflict_details.append((vn, seen_vars[vn], entry))
                    else:
                        seen_vars[vn] = entry
                    entries.append(entry)
            else:
                addr, bit, aw = calc_address(lv, w, m['bit'])
                vn = var_name_str(addr, bit)
                source = m['name']
                entry = dict(
                    var_name=vn, desc=m['desc'], source=source, level=lv,
                    source_file=m.get('source_file', alarm_h),
                    source_line=m.get('source_line'))
                if vn in seen_vars:
                    conflict_details.append((vn, seen_vars[vn], entry))
                else:
                    seen_vars[vn] = entry
                entries.append(entry)

        self._stage("已完成地址冲突分析", 72)

        severity = 2 if conflict_details else (1 if (addr_warnings or overflow_warnings) else 0)

        # ---- 位占用分析 ----
        # 按 (level, word) 统计哪些 bit 被占用
        from collections import defaultdict
        word_bits = defaultdict(set)       # (lv, word) -> set of bit positions
        word_entries = defaultdict(list)   # (lv, word) -> list of entry source names
        for m in macros:
            lv, w = m['level'], m['word']
            if m['is_param']:
                bit_offset = m.get('bit_offset', 0)
                for ax in range(1, axis_count + 1):
                    _, bit, aw = calc_address(lv, w, bit_offset + ax)
                    word_bits[(lv, aw)].add(bit)
                    word_entries[(lv, aw)].append(f"{m['name']}({ax})")
            else:
                _, bit, aw = calc_address(lv, w, m['bit'])
                word_bits[(lv, aw)].add(bit)
                word_entries[(lv, aw)].append(m['name'])

        # 检测异常
        gap_warnings = []
        sparse_warnings = []
        for (lv, wrd), bits in sorted(word_bits.items()):
            occupied = len(bits)
            idx = (lv - 1) * 4 + wrd
            base_addr = 390 + idx * 2

            # 低利用率：< 3 个 bit 被使用且只有 1~2 个条目
            if occupied <= 2 and len(word_entries[(lv, wrd)]) <= 2 and occupied > 0:
                sparse_warnings.append(
                    f"L{lv} W{wrd} ({base_addr}-{base_addr+1}): "
                    f"仅 {occupied} 个 bit 被占用 ({len(word_entries[(lv, wrd)])} 个条目)")

            # 大间隙：最大和最小 bit 之间有大段空白（≥8 个连续未用 bit）
            if occupied >= 2:
                sorted_bits = sorted(bits)
                for i in range(len(sorted_bits) - 1):
                    gap = sorted_bits[i + 1] - sorted_bits[i] - 1
                    if gap >= 8:
                        gap_warnings.append(
                            f"L{lv} W{wrd} ({base_addr}-{base_addr+1}): "
                            f"bit {sorted_bits[i]} → {sorted_bits[i+1]} 之间有 {gap} 个空位，"
                            f"是否漏定义？")

        if sparse_warnings or gap_warnings:
            if severity < 1:
                severity = 1
        self._stage("已完成地址占用分析", 90)

        # ---- 报告 ----
        self.log(f"\n{'='*50}")
        self.log(f"  诊断报告")
        self.log(f"{'='*50}")
        self.log(f"  总条目:     {len(entries)}")
        self.log(f"  地址冲突:   {len(conflict_details)} 处"
                 + (" <- 严重" if conflict_details else " [OK]"))
        self.log(f"  地址不一致: {len(addr_warnings)} 处"
                 + ("" if addr_warnings else " [OK]"))
        self.log(f"  边界越界:   {len(overflow_warnings)} 处"
                 + ("" if overflow_warnings else " [OK]"))

        if severity == 0:
            self.log(f"\n  结论: [OK] 检测通过，未发现问题")
        elif severity == 1:
            self.log(f"\n  结论: [WARN] 有 "
                     f"{len(addr_warnings) + len(overflow_warnings)} 处警告，建议检查")
        else:
            self.log(f"\n  结论: [FAIL] 检测不通过，存在 {len(conflict_details)} 处地址冲突")

        if conflict_details:
            self.log(f"\n  --- 地址冲突 ({len(conflict_details)} 处) ---")
            for vn, a, b in conflict_details:
                self.log(f"  [CONFLICT] {vn}")
                self.log(f"      [1] {a['desc']}  ({a['source']})")
                self.log(f"      [2] {b['desc']}  ({b['source']})")

        if addr_warnings:
            self.log(f"\n  --- 地址不一致警告 ---")
            for w in addr_warnings:
                self.log(f"  [WARN] {w}")

        if overflow_warnings:
            self.log(f"\n  --- 边界越界警告 ---")
            for w in overflow_warnings:
                self.log(f"  [WARN] {w}")

        if sparse_warnings:
            self.log(f"\n  --- 低利用率提示 ---")
            for w in sparse_warnings:
                self.log(f"  [HINT] {w}")

        if gap_warnings:
            self.log(f"\n  --- 位间隙提示 ---")
            for w in gap_warnings:
                self.log(f"  [HINT] {w}")

        # 位占用总览
        self.log(f"\n  --- 位占用一览 ---")
        prev_lv = None
        for (lv, wrd), bits in sorted(word_bits.items()):
            if lv != prev_lv:
                self.log(f"  Level {lv}:")
                prev_lv = lv
            idx = (lv - 1) * 4 + wrd
            base_addr = 390 + idx * 2
            used = sorted(bits)
            used_str = ','.join(str(b) for b in used)
            self.log(f"    W{wrd} ({base_addr}-{base_addr+1}): "
                     f"{len(used)}/32 bits [{used_str}]")

        lv_counts = Counter(e['level'] for e in entries)
        self.log(f"\n  --- 各级条目 ---")
        for lv in sorted(lv_counts):
            self.log(f"  Level {lv}: {lv_counts[lv]} 条")

        result = {
            'success': True,
            'macros': len(macros),
            'entries': len(entries),
            'auto_axis_macros': auto_keys,
            'conflicts': len(conflict_details),
            'conflict_details': conflict_details,
            'addr_warnings': addr_warnings,
            'addr_warning_details': addr_warning_details,
            'overflow_warnings': overflow_warnings,
            'overflow_warning_details': overflow_warning_details,
            'gap_warnings': gap_warnings,
            'sparse_warnings': sparse_warnings,
            'word_bits': {f"{lv},{wrd}": sorted(bits) for (lv, wrd), bits in sorted(word_bits.items())},
            'severity': severity,
            'level_counts': dict(sorted(lv_counts.items())),
        }
        self._stage("诊断完成", 100)
        return result

    def _resolve_conflicts_callback(self, entries):
        seen = {}
        conflicts = []
        for e in entries:
            vn = e['var_name']
            if vn in seen:
                conflicts.append((vn, seen[vn], e))
            else:
                seen[vn] = e

        if not conflicts:
            return entries, []

        removed_sources = set()
        decisions = []

        for vn, a, b in conflicts:
            choice = self.on_conflict(vn, a, b)
            if choice == 'cancel':
                raise GenerationCancelled()
            if choice == 'keep_2':
                removed_sources.add(a['source'])
                decisions.append((vn, 'kept_2', b['desc']))
            elif choice == 'skip':
                removed_sources.add(a['source'])
                removed_sources.add(b['source'])
                decisions.append((vn, 'skipped_both', ''))
            else:
                removed_sources.add(b['source'])
                decisions.append((vn, 'kept_1', a['desc']))

        result = [e for e in entries if e['source'] not in removed_sources]
        return result, decisions

    def _resolve_orphans_callback(self, old_alarms, entries):
        new_vars = {e['var_name'] for e in entries}
        orphans = {vn: info for vn, info in old_alarms.items() if vn not in new_vars}
        if not orphans:
            return {}, 0

        self.log(f"\n  原始 XML 有 {len(orphans)} 条报警未匹配当前 Alarm.h:")
        for vn, (_, desc) in sorted(orphans.items()):
            self.log(f"    {vn} → {desc}")

        keep = self.on_orphans(orphans, self.cfg.prune_orphans)
        if keep is None or keep == 'cancel':
            raise GenerationCancelled()
        deleted = len(orphans) - len(keep)
        return keep, deleted

    def _log_report(self, entries, old_alarms, addr_warnings,
                    conflict_decisions, orphans_kept, orphans_deleted):
        updated, added, unchanged = _detect_changes(old_alarms, entries)
        total = len(entries) + orphans_kept

        self.log(f"\n{'='*60}")
        self.log(f"  变更报告")
        self.log(f"{'='*60}")
        self.log(f"  总条目: {total}")
        if added:
            self.log(f"  新增:    {len(added)} 条")
        if updated:
            self.log(f"  更新:    {len(updated)} 条（描述变化）")
        if unchanged:
            self.log(f"  未变:    {len(unchanged)} 条")
        if orphans_kept:
            self.log(f"  孤儿保留:{orphans_kept} 条（旧XML有，Alarm.h无）")
        if orphans_deleted:
            self.log(f"  孤儿删除:{orphans_deleted} 条")
        if conflict_decisions:
            self.log(f"  冲突解决:{len(conflict_decisions)} 处")
        if addr_warnings:
            self.log(f"\n  --- 地址不一致警告 ({len(addr_warnings)} 处) ---")
            for w in addr_warnings:
                self.log(f"  * {w}")

        show_n = 12
        if updated and len(updated) <= show_n:
            self.log(f"\n  --- 描述变更 ---")
            for vn, old_d, new_d in updated:
                self.log(f"  ~ {vn}: \"{old_d}\" → \"{new_d}\"")
        if added and len(added) <= show_n:
            self.log(f"\n  --- 新增条目 ---")
            for vn, desc in added:
                self.log(f"  + {vn} → {desc}")


# ============================================================
# 8. 检测模式
# ============================================================

def check_mode(alarm_h: str, iodefine_h: Optional[str] = None,
               axis_count: Optional[int] = None,
               on_log: Callable[[str], None] = lambda msg: print(msg)) -> dict:
    """
    纯诊断模式：解析报警头文件，运行全部校验，不生成任何文件。

    返回:
      { 'macros': int, 'entries': int, 'conflicts': int,
        'addr_warnings': list, 'overflow_warnings': list,
        'severity': 0|1|2 }
        severity: 0=干净, 1=有警告, 2=有严重冲突
    """
    log = on_log

    # ---- 解析宏 ----
    macros = parse_alarm_macros(alarm_h)
    if not macros:
        msg = "报警头文件中未解析到任何报警宏"
        log(f"[错误] {msg}")
        return {'success': False, 'error': msg, 'severity': 2,
                'macros': 0, 'entries': 0}
    log(f"\n解析到 {len(macros)} 个报警宏")
    log(f"{'='*50}")

    # 统计
    from collections import Counter
    level_counts = Counter(m['level'] for m in macros)
    for lv in sorted(level_counts):
        param_n = sum(1 for m in macros if m['level'] == lv and m['is_param'])
        fixed_n = level_counts[lv] - param_n
        parts = [f"固定 {fixed_n}"] if fixed_n else []
        if param_n:
            parts.append(f"参数化 {param_n}")
        log(f"  Level {lv}: {level_counts[lv]} 个 ({', '.join(parts)})")

    # ---- 轴信息 ----
    axes = []
    explicit_axis_count = axis_count
    if iodefine_h and os.path.exists(iodefine_h):
        axes = parse_axis_info(iodefine_h)
        axis_count = axis_count if axis_count is not None else len(axes)
        log(f"\niodefine.h: {len(axes)} 个轴")
    else:
        axis_count = axis_count if axis_count is not None else 16
        log(f"\niodefine.h: 未找到，默认 {axis_count} 轴")

    if any(m['is_param'] for m in macros) and axis_count <= 0:
        msg = "存在参数化报警宏，但未识别到轴"
        log(f"[错误] {msg}")
        return {'success': False, 'error': msg, 'severity': 2,
                'macros': len(macros), 'entries': 0}

    # ---- 自动补充缺失的轴报警宏 ----
    macros, auto_notes, auto_keys = synthesize_axis_macros(
        macros, axes, axis_count, explicit_axis_count)
    for note in auto_notes:
        log(note)
    if auto_notes:
        log()

    # ---- 地址校验 ----
    addr_warnings = []
    overflow_warnings = []
    conflicts = []
    seen_vars = {}

    for m in macros:
        ca = m.get('comment_addr')
        if ca and not m['is_param']:
            ea, eb, _ = calc_address(m['level'], m['word'], m['bit'])
            da, db = (ea + 1, eb - 16) if eb >= 16 else (ea, eb)
            if ca[0] != da or ca[1] != db:
                if ca[0] != ea or ca[1] != eb:
                    msg = (f"{m['name']}: 宏→D{da}_{db}, 注释→D{ca[0]}_{ca[1]}")
                    addr_warnings.append(msg)

        if m['word'] >= 4:
            lv = m['level']
            idx = (lv - 1) * 4 + m['word']
            actual_addr = 390 + idx * 2
            expected_max = 390 + ((lv - 1) * 4 + 3) * 2
            msg = (f"{m['name']}: word={m['word']} → addr={actual_addr}, "
                   f"越过 Level {lv} 边界 (≤{expected_max})")
            overflow_warnings.append(msg)

    # ---- 展开条目并检测冲突 ----
    entries = []
    for m in macros:
        lv, w = m['level'], m['word']
        if m['is_param']:
            bit_offset = m.get('bit_offset', 0)
            tag = '[自动]' if m.get('auto') else ''
            for ax in range(1, axis_count + 1):
                addr, bit, aw = calc_address(lv, w, bit_offset + ax)
                vn = var_name_str(addr, bit)
                axis_cn = axes[ax - 1][1] if ax <= len(axes) else f"轴{ax}"
                desc_text = axis_alarm_desc(m['desc'], axis_cn, ax)
                source = f"{m['name']}({ax}){tag}"
                entry = dict(var_name=vn, desc=desc_text, source=source, level=lv)
                if vn in seen_vars:
                    conflicts.append((vn, seen_vars[vn], entry))
                else:
                    seen_vars[vn] = entry
                entries.append(entry)
        else:
            addr, bit, aw = calc_address(lv, w, m['bit'])
            vn = var_name_str(addr, bit)
            source = m['name']
            entry = dict(var_name=vn, desc=m['desc'], source=source, level=lv)
            if vn in seen_vars:
                conflicts.append((vn, seen_vars[vn], entry))
            else:
                seen_vars[vn] = entry
            entries.append(entry)

    # ---- 输出报告 ----
    severity = 0
    if conflicts:
        severity = 2
    elif addr_warnings or overflow_warnings:
        severity = 1

    log(f"\n{'='*50}")
    log(f"  诊断报告")
    log(f"{'='*50}")
    log(f"  总条目:     {len(entries)}")
    log(f"  地址冲突:   {len(conflicts)} 处" + (" <- 严重" if conflicts else " [OK]"))
    log(f"  地址不一致: {len(addr_warnings)} 处" + ("" if addr_warnings else " [OK]"))
    log(f"  边界越界:   {len(overflow_warnings)} 处" + ("" if overflow_warnings else " [OK]"))

    if severity == 0:
        log(f"\n  结论: [OK] 检测通过，未发现问题")
    elif severity == 1:
        log(f"\n  结论: [WARN] 有 {len(addr_warnings) + len(overflow_warnings)} 处警告，建议检查")
    else:
        log(f"\n  结论: [FAIL] 检测不通过，存在 {len(conflicts)} 处地址冲突")

    if conflicts:
        log(f"\n  --- 地址冲突 ({len(conflicts)} 处) ---")
        for vn, a, b in conflicts:
            log(f"  [CONFLICT] {vn}")
            log(f"      [1] {a['desc']}  ({a['source']})")
            log(f"      [2] {b['desc']}  ({b['source']})")

    if addr_warnings:
        log(f"\n  --- 地址不一致警告 ---")
        for w in addr_warnings:
            log(f"  [WARN] {w}")

    if overflow_warnings:
        log(f"\n  --- 边界越界警告 ---")
        for w in overflow_warnings:
            log(f"  [WARN] {w}")

    # 各级统计
    lv_counts = Counter(e['level'] for e in entries)
    log(f"\n  --- 各级条目 ---")
    for lv in sorted(lv_counts):
        log(f"  Level {lv}: {lv_counts[lv]} 条")

    return {
        'macros': len(macros),
        'entries': len(entries),
        'auto_axis_macros': auto_keys,
        'conflicts': len(conflicts),
        'conflict_details': conflicts,
        'addr_warnings': addr_warnings,
        'overflow_warnings': overflow_warnings,
        'severity': severity,
        'level_counts': dict(sorted(lv_counts.items())),
    }


# ============================================================
# 9. 主流程 (CLI)
# ============================================================

def main():
    p = argparse.ArgumentParser(
        description='根据项目 Alarm.h 自动生成 baojin.xml 报警文件')
    p.add_argument('root', nargs='?', default='.',
                   help='项目根目录 (默认 .)')
    p.add_argument('-o', '--output', default=None,
                   help='输出路径 (默认 <root>/baojin.xml)')
    p.add_argument('--alarm-h', default=None, help='手动指定 Alarm.h')
    p.add_argument('--iodefine-h', default=None, help='手动指定 iodefine.h')
    p.add_argument('--axis-count', type=int, default=None,
                   help='手动指定轴数')
    p.add_argument('--ml-id-base', type=int, default=2608,
                   help='多语言ID 起始 (默认 2608)')
    p.add_argument('--merge', action='store_true',
                   help='合并模式：保留旧 XML 的非报警节点')
    p.add_argument('--prune-orphans', action='store_true',
                   help='清理孤儿：交互删除旧 XML 中 Alarm.h 未定义的报警')
    p.add_argument('-y', '--yes', action='store_true',
                   help='非交互模式：冲突自动保留第一条')
    p.add_argument('--no-backup', action='store_true',
                   help='覆盖前不备份旧文件')
    p.add_argument('--dry-run', action='store_true',
                   help='仅预览，不写文件')
    p.add_argument('--check', action='store_true',
                   help='检测模式：仅诊断 Alarm.h 不生成文件')
    args = p.parse_args()

    # 检测模式
    if args.check:
        root = os.path.abspath(args.root)

        if args.alarm_h:
            alarm_h = args.alarm_h
            if not os.path.isfile(alarm_h):
                print(f"[错误] 文件不存在: {alarm_h}")
                sys.exit(1)
        else:
            candidates = find_alarm_headers(root)
            if not candidates:
                print("[错误] 未找到任何报警头文件 (alarm*.h)")
                sys.exit(1)
            if len(candidates) == 1:
                alarm_h = candidates[0]
            elif sys.stdin.isatty() and not args.yes:
                print(f"找到 {len(candidates)} 个报警头文件:")
                for i, p in enumerate(candidates, 1):
                    print(f"  [{i}] {p}")
                choice = input(f"请选择 (1-{len(candidates)}, 默认=1): ").strip()
                try:
                    idx = int(choice) - 1 if choice else 0
                except ValueError:
                    idx = 0
                alarm_h = candidates[max(0, min(idx, len(candidates) - 1))]
            else:
                alarm_h = candidates[0]

        print(f"检测文件: {alarm_h}")
        cfg = GenerationConfig(
            root=root,
            alarm_h=alarm_h,
            iodefine_h=args.iodefine_h or find_file(root, 'iodefine.h'),
            axis_count=args.axis_count,
            check_only=True,
            non_interactive=True,
        )
        job = GenerationJob(cfg)
        job.on_log = lambda msg: print(msg)
        result = job.run()
        sys.exit(result['severity'])

    cfg = GenerationConfig(
        root=args.root,
        alarm_h=args.alarm_h,
        iodefine_h=args.iodefine_h,
        output=args.output,
        axis_count=args.axis_count,
        ml_id_base=args.ml_id_base,
        merge=args.merge,
        prune_orphans=args.prune_orphans,
        dry_run=args.dry_run,
        no_backup=args.no_backup,
        non_interactive=args.yes,
    )

    job = GenerationJob(cfg)
    job.on_log = lambda msg: print(msg)

    # CLI 冲突解决回调
    def cli_conflict(vn, a, b):
        print(f"\n  冲突: {vn}")
        print(f"    [1] {a['desc']}")
        print(f"        来源: {a.get('source', '?')}")
        print(f"    [2] {b['desc']}")
        print(f"        来源: {b.get('source', '?')}")
        if sys.stdin.isatty() and not args.yes:
            choice = input(
                f"  选择: [1]第1条  [2]第2条  [S]都跳过 (默认=1): "
            ).strip().lower()
            if choice == '2': return 'keep_2'
            if choice == 's': return 'skip'
            return 'keep_1'
        else:
            print(f"    → 自动保留第1条（非交互模式）")
            return 'keep_1'

    # CLI 孤儿处理回调
    def cli_orphans(orphans, prune):
        if not prune or not sys.stdin.isatty():
            return dict(orphans)
        choice = input(
            f"\n  [K] 保留全部  [D] 删除全部  [S] 逐个选择 (默认=K): "
        ).strip().lower()
        if choice == 'd':
            return {}
        if choice == 's':
            keep = {}
            for vn, (block, desc) in sorted(orphans.items()):
                c = input(f"    保留 {vn} → {desc}? [Y/n]: ").strip().lower()
                if c in ('', 'y'):
                    keep[vn] = (block, desc)
            return keep
        return dict(orphans)

    job.on_conflict = cli_conflict
    job.on_orphans = cli_orphans

    result = job.run()
    if not result['success']:
        sys.exit(1)


if __name__ == '__main__':
    main()
