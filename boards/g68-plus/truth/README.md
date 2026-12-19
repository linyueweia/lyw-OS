# truth/ —— 只读基线件

基线件 + `SHA256SUMS`，任何判据升格前先 `sha256sum -c SHA256SUMS`。
来源与证据边界见 `SOURCE.md`；板级实机修订记录见 `SOURCE.md` v5。CI `contract-gate` 会复核指纹，
防止基线被误替换。

| 文件 | 角色 | 说明 |
|---|---|---|
| `rk3568-nsy-g68-plus.dts.factory-spi` | **本板唯一硬件真值（`[truth].kind = "factory-dtb"`）** | `NSY-G68.img` 原厂 SPI NOR 备份偏移 `@0x300800` 的内核 dtb 反编译件；114007 B / 734 节点 / 5193 行；全 SPI 6 份 FDT 中唯一完整 SoC 树，且 `compatible` 含 `mt7916`、含 `rtlgsw@0`（RTL8367S） |
| `rk3568-roc-k40pro.dtsi.inextos-vendor-6.1` | 同内核树参照件 | 官方 `jjm2473/armbian-easepi@easepi-v26.02` 完整基线（IP 块骨架），仅供写法比对，**不作本板真值** |
| `rk3568-roc-k40pro.dts.inextos-vendor-6.1` | 同内核树参照件 | 官方同树板级子件写法参考，**不作本板真值** |

> `factory-spi` 是「flash 里那一份」，不是设计稿。判它属于 G68 而非 EVB1 的依据是
> 734 节点完整 SoC 树 + `compatible` 含 `mt7916` + 含 `rtlgsw@0`(RTL8367S)，
> **不是** `model` 字符串（沿用 Rockchip EVB1 命名是 SDK 习惯）。
> 本仓 DTS 只从它取**板级硬件事实**；SoC 通用部分由 6.1 `rk3568.dtsi` 提供，6.1 驱动契约
> （如交换芯片 `realtek,rtl8365mb`、PCIe `config` 段）按目标内核树裁定。详见 `SOURCE.md`。
