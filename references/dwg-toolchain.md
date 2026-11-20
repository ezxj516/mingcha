# DWG 图件读取工具链

地质报告附图常见 DWG（AutoCAD）格式。审查 DWG 附图前先按本节探测工具；缺项按「安装与下载」补齐后再开工，不得因此跳过 DWG 附图。

**两条通道，按机器选**：Windows 机器走 **A**（ODA File Converter 主通道 + LibreDWG 备用，ezdxf 解析）；macOS 机器走 **B**（libredwg 转 DXF + `scripts/dxf_audit.py` 解析）。两条通道最终都产出 DXF，**审查判据一致**，只是工具与坑不同。

## A. Windows 通道

### 工具探测（审查前跑一次）

```bash
ls "D:\tools\ODAFileConverter\ODAFileConverter.exe"   # 主通道:ODA File Converter(DWG→DXF)
ls "D:\tools\libredwg\dwg2dxf.exe"                     # 备用通道:LibreDWG
python -c "from ezdxf.addons import odafc; print('ok')"  # Python 解析层
```

三项全过 → 直接用；有缺项 → 按下节补齐。

### 使用

**主通道**（ezdxf 直读，需 ezdxf.ini 已配 win_exec_path）：

```python
from ezdxf.addons import odafc
doc = odafc.readfile("图件.dwg")   # 之后正常遍历 modelspace 实体/图层
```

**命令行批转**（整目录 DWG→DXF）：

```
ODAFileConverter.exe <in_dir> <out_dir> ACAD2018 DXF 0 1 "*.dwg"
```

**备用通道**（ODA 不可用时）：

```
D:\tools\libredwg\dwg2dxf.exe -o out.dxf in.dwg
```

转出 DXF 后用 ezdxf 解析实体与图层，抽取文字注记（钻孔编号、高程、坐标、图签字段）与 PDF 文字层相互印证；配合渲染图像做视觉审查。

### 安装与下载（电脑上没有时）

| 工具 | 来源 | 装法 |
|---|---|---|
| ODA File Converter | opendesign.com 官网下载 msi | 官方静默安装会卡 UAC；改用管理解压：`msiexec /a <安装包>.msi /qn TARGETDIR=D:\tools\ODAFileConverter`，得到免安装版 |
| LibreDWG | github.com/LibreDWG/libredwg releases 的 win64 zip | 解压到 `D:\tools\libredwg` 即可 |
| ezdxf | pypi | `pip install ezdxf`，并写入 ezdxf.ini（见下） |

ezdxf.ini（odafc 直读的关键；路径 `%USERPROFILE%\.config\ezdxf\ezdxf.ini`，节名必须是 `odafc-addon`）：

```ini
[odafc-addon]
win_exec_path = D:\tools\ODAFileConverter\ODAFileConverter.exe
```

### 已知坑（Windows 侧）

- **下载走浏览器**：opendesign.com（S3）与 GitHub release 用 curl 直拉极慢/易失败；改用 kimi-webbridge 浏览器下载（落在 Downloads），再复制到 `D:\tools`。
- 转换时 MATERIAL/MLEADERSTYLE 等 unstable-class 警告属正常，不影响出图。
- 实测基准：897KB 剖面图 DWG → 4164 实体（MTEXT 2719 / LWPOLYLINE 696 / LINE 588 / HATCH 93）、28 图层全解析。
- 大体积 DWG 先转 DXF 落盘再解析；不要直接读二进制。

## B. macOS 通道

macOS 没有 `D:\tools` 那套免安装包，走 Homebrew 的 libredwg，转换后用本技能自带的 `scripts/dxf_audit.py` 解析。

### 安装与探测

```bash
brew install libredwg          # 0.14 版，已验证
dwg2dxf --version              # 确认版本与 PATH
python3 -V                     # 系统自带 python3 即可，脚本无第三方依赖
```

### 转换与解析

```bash
dwg2dxf -y -o 图.dxf 图.dwg            # -y 覆盖已有文件
python3 scripts/dxf_audit.py 图.dxf    # 摘要（脚本相对技能根目录）
```

`scripts/dxf_audit.py` 四种模式：

```bash
dxf_audit.py 图.dxf                  # 摘要：版本/单位码/块定义/图层/实体/文字
                                     #      + EXTMIN/EXTMAX + 图幅 + 实体与块引用 TOP
dxf_audit.py --texts 图.dxf          # 全部文字注记（图签、图名、注记、高程标值）
dxf_audit.py --texts --layer 图签    # 只导某图层文字（层名以实际为准，先全导再认层）
dxf_audit.py --blocks 图.dxf         # 块引用计数（图上到底摆了几个什么符号）
dxf_audit.py --elev 图.dxf           # 高程点数值分布（默认只取层名含 GCD 的层，可 --layer 覆盖）
```

摘要里的 `EXTMAX` 要看图幅量级：脚本在图幅 > 10⁷ 时打 `⚠ 图幅异常`，说明图里有实体落在几十万公里外（飞点），会撑大图幅、坏出图与 GIS 导入，必须专门查是哪个实体飘了。

### 五个坑（DXF 解析，两平台通用）

1. **DXF 严格两行一组**（code / value），必须成对读。用逐行游标复用会错位，把 group code 当成实体名，统计出 `100×861`、`72×435` 这种脏数。`dxf_audit.py` 的 `pairs()` 已按两行一组实现，改脚本或另写解析器时别退回去。

2. **中文是 GBK/cp936**（`$DWGCODEPAGE=ANSI_936`），不是 UTF-8。按 UTF-8 读会得到一屏乱码图层名。脚本按 `utf-8 → gbk → big5` 逐级降级解码。

3. **MTEXT 正文 = code 3 分块 + code 1 末块**，要拼接。只取 code 1 会截断；两处都取会重复计数。脚本把 `1` 和 `3` 都收进缓冲区最后 join。

4. **别用 `dwggrep` 搜中文**。实测在 DWG 上搜"会议中心"返回 0 命中，而 DXF 里那条图名确实存在——GBK 中文它不可靠。**文字抽取一律走 DXF 解析**，也不要拿这类工具在 DWG 上的 0 命中当"图上没有"的证据。

5. **CASS 私有 SHX 码位**：个别串读出来是 `\U+0563\U+02A1…`，不可还原。**口径要说准**——图签人名**多数是可读中文**（实测编制/审核/负责几栏都读出了中文姓名），只有个别串是私有编码。遇到私有码位写"该栏为 CASS 私有字库编码，不可读"，**不要写成"人名全乱码"**。

### 边界：读得出什么、读不出什么

| | 内容 |
|---|---|
| **读得出** | 实体类型与数量、文字注记（图层/类型/内容）、图层清单、块定义与块引用计数、图形范围 EXTMIN/EXTMAX、高程点数值分布 |
| **读不出** | CASS 私有实体（`.WT` 那类聚点/坡向点）、CASS 私有 SHX 码位（`\U+0563` 一类）、图元间拓扑关系、线型与填充的视觉含义、图框内图元的遮挡关系 |

读不出的写"不可读"并说明是哪一种；不得猜，也不得用"看起来像"补。

## 实测基准（两平台通用）

| 文件 | 通道 | 版本 | 实体 | 文字 | 图层 | 耗时 |
|---|---|---|---|---:|---:|---:|---:|
| 897KB 剖面图 | A（Windows） | — | 4 164 | MTEXT 2 719 | 28 | — |
| 708 KB 地形地质暨实际材料图 | B（macOS） | AC1018 | 16 565 | 1 438 | 24 | 0.05 s |
| 42 MB 成果图 | B（macOS） | AC1024 | 239 325 | 49 561 | 362 | 2.4 s |
| 36 KB 小件（仅 1 条 LWPOLYLINE） | B（macOS） | AC1018 | 1 | 0 | 1 | 0.01 s |

量级参考：**42 MB 也能在 2.4 秒内转完**，不要因为文件大就跳过 DWG 附图。
