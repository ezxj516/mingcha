# 嵌入公式读取工具链（MathType/OLE/WMF）

docx 嵌入公式是 OLE 对象（MathType `.bin`，`word/embeddings/oleObject*.bin`）+ WMF 预览图（`word/media/image*.wmf`），文本提取完全读不到。模拟类报告的控制方程、流变模型、经验公式都在公式里——**公式读不出＝方法学审查失明**。按以下路径逐级升级，每级结果留痕。

## 升级路径

| 级 | 手段 | 预期 |
|---|---|---|
| 1 | Pillow/PIL 直读 WMF | 仅 Windows 可行；非 Windows 平台不编译 WMF 解码，失败即升级 |
| 2 | WMF 记录级自写解析：读 `META_TEXTOUT(0x0521)`/`META_EXTTEXTOUT(0x0A32)`/`META_CREATEFONTINDIRECT`/`META_ESCAPE-MFCOMMENT(0x0626)` 记录；MFCOMMENT 内含 `MathType`/`DSMT5`/`DSMT7` 标识与 MTEF 字符流（`0x02` CHAR、`0x03` TMPL、`0x0A/0x0B/0x0C` 上下标） | 可解出字符码位（含 Symbol 字体希腊字母）与上下标结构；字形映射有不确定性（可能漏符号），只可标疑 |
| 3 | **PDF 路径（推荐终点）**：WPS/Word 导出整本 PDF → PyMuPDF 按 420~600 DPI 定位裁剪逐式成图 → AI 视觉读取转录 → 与第 2 级解码结果互核 | 双通道（证据双链）各自取得才可写"确认" |

## 已知坑（实测）

- 自研 WMF 渲染器按 run 连续排布文字必叠字：PDF 文本层证实 MathType **逐字符独立定位**，字符交错取自不同 run——按 run 连续绘制必然叠字乱码。
- OLE `.bin` 的呈现流里既无 placeable WMF 魔数也无 EMF 签名，别在里面找预览图。
- WPS 无命令行/AppleScript 导出接口时，请用户手工导出一次 PDF 即可，不必反复自动化。

## 留痕要求

逐式一条记录：序号 / 预览图号 / 正文位置 / 转录（LaTeX 或文字）/ 双通道互核结果 / 与正文叙述是否一致。整编为《嵌入公式 AI 视觉读取记录》存输出目录（md，定稿后可转 docx），正式稿以附录引用。失败的尝试如实登记（后续审查可跳过）。
