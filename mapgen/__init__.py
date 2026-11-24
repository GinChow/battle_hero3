"""修仙宗门争霸大地图随机生成器（第一版，标准库实现）。

    python3 -m mapgen --seed 42 [--size 97]
    python3 -m mapgen --seeds 1-300 --size 73 --no-preview

    from mapgen import generate
    m = generate(42, size=97)          # 与 map.json 相同的 dict，字段见 SCHEMA.md

流程参照英雄无敌3 RMG：模板 → 区域布局 → 地形 → 物件 → 守军 → 检查。
"""
from .generator import generate, generate_batch, load_config, parse_lineages, parse_seeds, write_outputs

__all__ = ["generate", "generate_batch", "load_config", "parse_lineages", "parse_seeds", "write_outputs"]
