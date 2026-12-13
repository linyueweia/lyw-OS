# truth/ —— 只读基线件

基线件 + SHA256SUMS，任何判据升格前先 `sha256sum -c SHA256SUMS`。
来源与证据边界见 `SOURCE.md`。CI 有指纹校验步，防止误替换基线。

- `rk3568-nsy-g68-plus.dts.factory-spi` —— **本板唯一真值**：NSY-G68 原厂 SPI NOR
  备份（`NSY-G68.img`）`@0x300800` 的内核 dtb 反编译件（114007 B / 734 节点 / 5193 行）
- `rk3568-roc-k40pro.dtsi.inextos-vendor-6.1` —— 同树官方完整基线（IP 块骨架，**仅参照**）
- `rk3568-roc-k40pro.dts.inextos-vendor-6.1` —— 板级子件写法参考（**仅参照**）

> `factory-spi` 是「flash 里那一份」，不是设计稿。判它属于 G68 而非 EVB1 的依据是
> 734 节点完整 SoC 树 + `compatible` 含 `mt7916` + 含 `rtlgsw@0`(RTL8367S)，
> **不是** `model` 字符串（沿用 Rockchip EVB1 命名是 SDK 习惯）。
> 详见 `SOURCE.md`。
